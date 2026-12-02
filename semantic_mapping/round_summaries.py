"""Summaries of agent rounds, one model at a time, through OpenRouter on the host the model registry pins.

    summarize(rounds, "hy4-flash-openrouter", out_file, budget)   # appends a row per round to out_file
    load_summaries(out_file)                                       # {round id: row} of the rounds summarized

Each row holds the round's id, the prompt's version, the call's settings, a hash of the round's text, the summary,
the call's tokens (input, cached, output, reasoning), why it stopped, its cost in dollars, its time and any error. A
round whose last row holds a summary under the same prompt version, settings and text is skipped, so a run that stops
resumes where it stopped and a rerun costs nothing. The cost is OpenRouter's billed cost when the response reports it,
else the registry's prices (model_registry.cost_usd). The key is OPENROUTER_API_KEY from the environment, never
printed.

Reasoning is off (SETTINGS): a summary needs none, and a model that reasons by default (hy4-flash) otherwise spends
the whole output allowance on it and returns no text. A call the API refuses is tried ATTEMPTS times; a call that
returns no text is recorded with its finish reason and not repeated. A refusal with a status costs nothing; a timeout
or a dropped connection may have been billed, so it counts its whole worst case.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
from openai import APIStatusError, OpenAI

from semantic_mapping.agent_rounds import AgentRound
from semantic_mapping.spend_budget import Budget, BudgetExceeded
from src.models import model_registry

HERE = Path(__file__).resolve().parent
OPENROUTER_URL = "https://openrouter.ai/api/v1"
MAX_TOKENS = 1_500
CHARS_PER_TOKEN = 3.0
ATTEMPTS = 5
SETTINGS = "reasoning-off"
REASONING = {"enabled": False}


def prompt(name: str = "round_summary") -> dict:
    """One prompt of prompts.yaml, with its name."""
    return {"name": name, **yaml.safe_load((HERE / "prompts.yaml").read_text())[name]}


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def load_summaries(path: Path) -> dict[str, dict]:
    """The last row per round id, kept only when it holds a summary."""
    rows: dict[str, dict] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                rows[row["id"]] = row
    return {k: v for k, v in rows.items() if v.get("summary")}


def openrouter_model(entry: str) -> str:
    """The OpenRouter model id of a registry entry: its Inspect string without the openrouter/ prefix."""
    found = model_registry.entry_of(entry)
    if not found or not found["inspect"].startswith("openrouter/"):
        raise ValueError(f"{entry!r} is no OpenRouter entry of src/models/model_registry.yaml")
    if not model_registry.routing(entry):
        raise ValueError(f"{entry!r} has no pinned routing")
    return found["inspect"].removeprefix("openrouter/")


def worst_case_usd(entry: str, chars: int) -> float:
    """The most one call may cost: its prompt at CHARS_PER_TOKEN characters per token, and MAX_TOKENS of output."""
    prices = model_registry.usd_per_million(entry)
    if not prices:
        raise ValueError(f"{entry!r} has no price in the registry")
    return model_registry.cost_usd(prices, int(chars / CHARS_PER_TOKEN) + 400, 0, MAX_TOKENS)


def call_cost(entry: str, usage) -> tuple[float, dict]:
    """The call's cost and its token counts, from the response's usage."""
    details = getattr(usage, "prompt_tokens_details", None)
    completion = getattr(usage, "completion_tokens_details", None)
    tokens = {"input": usage.prompt_tokens, "cached": getattr(details, "cached_tokens", 0) or 0,
              "output": usage.completion_tokens, "reasoning": getattr(completion, "reasoning_tokens", 0) or 0}
    listed = model_registry.cost_usd(model_registry.usd_per_million(entry), tokens["input"], tokens["cached"],
                                     tokens["output"])
    billed = getattr(usage, "cost", None) or (usage.model_extra or {}).get("cost")
    return (float(billed) if billed is not None else listed), {**tokens, "listed_usd": listed, "billed_usd": billed}


def summarize_one(client: OpenAI, entry: str, item: AgentRound, budget: Budget, texts: dict) -> dict:
    user = texts["user"].format(round=item.text)
    base = {"id": item.id, "model": entry, "prompt": texts["name"], "prompt_version": texts["version"],
            "settings": SETTINGS,
            "text_sha": text_hash(item.text)}
    error = None
    for attempt in range(ATTEMPTS):
        started = time.time()
        with budget.reserve(worst_case_usd(entry, len(texts["system"]) + len(user))) as spend:
            try:
                response = client.chat.completions.create(
                    model=openrouter_model(entry), max_tokens=MAX_TOKENS, temperature=0,
                    messages=[{"role": "system", "content": texts["system"]}, {"role": "user", "content": user}],
                    extra_body={"provider": model_registry.routing(entry), "usage": {"include": True},
                                "reasoning": REASONING})
            except Exception as exc:  # the API's errors vary by host; each is recorded and retried
                error = f"{type(exc).__name__}: {str(exc)[:300]}"
                if isinstance(exc, APIStatusError):     # refused with a status (429, 400, 5xx): nothing billed
                    spend.settle(0.0, {"model": entry, "id": item.id, "error": error})
                else:                                   # a timeout or a dropped connection may have been billed
                    spend.settle(spend.reserved, {"model": entry, "id": item.id, "error": error, "charged": "worst"})
                time.sleep(2 ** (attempt + 1))
                continue
            cost, tokens = call_cost(entry, response.usage)
            spend.settle(cost, {"model": entry, "id": item.id, **tokens})
        choice = response.choices[0]
        summary = (choice.message.content or "").strip()
        return {**base, "summary": summary or None, "finish": choice.finish_reason, "cost_usd": cost,
                "latency_s": round(time.time() - started, 2), **tokens, "error": None if summary else "no text"}
    return {**base, "summary": None, "error": error}


def summarize(rounds: list[AgentRound], entry: str, out_file: Path, budget: Budget, workers: int = 4,
              prompt_name: str = "round_summary") -> dict:
    """Summarize every round out_file lacks with the model `entry`; returns the counts of this pass."""
    texts = prompt(prompt_name)
    done = load_summaries(out_file)
    todo = [r for r in rounds if (row := done.get(r.id)) is None or row["prompt_version"] != texts["version"]
            or row.get("prompt", "round_summary") != texts["name"]
            or row.get("settings") != SETTINGS or row["text_sha"] != text_hash(r.text)]
    if not todo:
        return {"model": entry, "done": len(rounds), "new": 0, "failed": 0, "stopped": False}
    client = OpenAI(base_url=OPENROUTER_URL, api_key=os.environ["OPENROUTER_API_KEY"], max_retries=0, timeout=180)
    lock, counts = threading.Lock(), {"new": 0, "failed": 0, "stopped": False}
    out_file.parent.mkdir(parents=True, exist_ok=True)

    def one(item: AgentRound) -> None:
        if counts["stopped"]:
            return
        try:
            row = summarize_one(client, entry, item, budget, texts)
        except BudgetExceeded:
            counts["stopped"] = True
            return
        with lock, out_file.open("a") as f:
            f.write(json.dumps(row) + "\n")
            counts["new" if row["summary"] else "failed"] += 1

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, todo))
    return {"model": entry, "done": len(load_summaries(out_file)), **counts}
