"""A hard dollar cap on the summarizer's calls, and the ledger that records each one.

    budget = Budget(cap_usd=2.0, ledger=Path("out/summarizer_compare_0/ledger.jsonl"))
    with budget.reserve(0.004) as spend:     # BudgetExceeded when spent + reserved + 0.004 would pass the cap
        ...                                  # the call
        spend.settle(0.0031, {"model": "hy4-flash-openrouter", "input": 9000, "output": 180})

A call reserves its worst case before it starts: its whole prompt and its max_tokens of output at the model's prices.
It settles to its billed cost when it returns, and a call that fails settles to what it reports, or to its whole
reservation when it reports nothing. The cap holds across threads. The ledger's rows outlive the process, and a new
Budget over the same ledger starts from what the rows already spent.
"""
from __future__ import annotations

import json
import threading
import time
from contextlib import contextmanager
from pathlib import Path


class BudgetExceeded(RuntimeError):
    """A call would pass the cap."""


class Spend:
    """One reservation, settled once."""

    def __init__(self, budget: Budget, reserved: float):
        self.budget, self.reserved, self.cost, self.row = budget, reserved, None, None

    def settle(self, cost_usd: float, row: dict) -> None:
        self.cost, self.row = cost_usd, row


class Budget:
    def __init__(self, cap_usd: float, ledger: Path):
        self.cap, self.ledger = cap_usd, ledger
        self.lock = threading.Lock()
        self.reserved = 0.0
        self.spent = sum(json.loads(line)["cost_usd"] for line in ledger.read_text().splitlines()
                         if line.strip()) if ledger.exists() else 0.0

    @property
    def left(self) -> float:
        return self.cap - self.spent - self.reserved

    @contextmanager
    def reserve(self, worst_usd: float):
        with self.lock:
            if self.spent + self.reserved + worst_usd > self.cap:
                raise BudgetExceeded(f"a call of up to ${worst_usd:.4f} would pass the cap of ${self.cap:.2f} "
                                     f"(spent ${self.spent:.4f}, reserved ${self.reserved:.4f})")
            self.reserved += worst_usd
        spend = Spend(self, worst_usd)
        try:
            yield spend
        finally:
            cost = worst_usd if spend.cost is None else spend.cost
            row = {"t": time.time(), "cost_usd": cost, **(spend.row or {"error": "no cost reported"})}
            with self.lock:
                self.reserved -= worst_usd
                self.spent += cost
                self.ledger.parent.mkdir(parents=True, exist_ok=True)
                with self.ledger.open("a") as f:
                    f.write(json.dumps(row) + "\n")
