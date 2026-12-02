"""A hard dollar cap on the summarizer's calls, and the ledger that records each one.

    budget = Budget(cap_usd=2.0, ledger=Path("out/summarizer_compare_0/ledger.jsonl"))
    with budget.reserve(0.004) as spend:     # BudgetExceeded when spent + reserved + 0.004 would pass the cap
        ...                                  # the call
        spend.settle(0.0031, {"model": "hy4-flash-openrouter", "input": 9000, "output": 180})

A call reserves its worst case before it starts: its whole prompt and its max_tokens of output at the model's prices.
It settles to its billed cost when it returns, and a call that fails settles to what it reports, or to its whole
reservation when it reports nothing. The cap holds across threads, and one process at a time holds a ledger: a second
Budget over the same ledger is refused while the first lives (an exclusive lock on ledger.lock). The ledger's rows
outlive the process, and a new Budget starts from what the rows already spent.

The check uses the worst case, which rests on an estimate of the prompt's tokens. A call billed above its reservation
can carry the total past the cap by that call's excess, and no call starts after it.
"""
from __future__ import annotations

import fcntl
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


def ledger_spent(ledger: Path) -> float:
    """What the ledger's rows have spent, in dollars."""
    if not ledger.exists():
        return 0.0
    return sum(json.loads(line)["cost_usd"] for line in ledger.read_text().splitlines() if line.strip())


class Budget:
    def __init__(self, cap_usd: float, ledger: Path):
        self.cap, self.ledger = cap_usd, ledger
        self.lock = threading.Lock()
        ledger.parent.mkdir(parents=True, exist_ok=True)
        self.holder = (ledger.parent / f"{ledger.name}.lock").open("w")
        try:
            fcntl.flock(self.holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.holder.close()
            raise BudgetExceeded(f"another process is spending against {ledger}") from None
        self.reserved = 0.0
        self.spent = ledger_spent(ledger)

    def close(self) -> None:
        """Let another process spend against the ledger."""
        fcntl.flock(self.holder, fcntl.LOCK_UN)
        self.holder.close()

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
                with self.ledger.open("a") as f:
                    f.write(json.dumps(row) + "\n")
