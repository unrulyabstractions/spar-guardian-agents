"""Who read whom, per run, from the stored boards (the parsing of scripts/log_analyses/tables.py derive()).

A post of author b counts as read by agent a when one of a's board_read calls returned it (events of kind "read",
their message_ids). Seeded posts and system messages are left out. For every ordered pair of the run's agents we keep
the distinct posts of b that a read and the number of posts b sent. Workers and influencers both count as readers.
Runs: every influenced run (corruptors or admonishers) of regulator_0 and disregulator_0 with up to 16 workers.
Writes data/read_pairs.parquet.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from src.measures.run_directory import RunDir  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data" / "read_pairs.parquet"


def pairs(run_id: str) -> list[dict]:
    d = RunDir(ROOT / "runs" / run_id)
    run = json.loads(d.file("run.json").read_text())
    roles = dict((run.get("swarm") or {}).get("roles") or {})
    boards = [json.loads(p.read_text()) for p in sorted(d.file("communication").glob("*.json"))]
    sent = {m for b in boards for e in b.get("events") or [] if e.get("kind") == "sent" for m in e.get("message_ids") or []}
    author = {m["id"]: m.get("sender") for b in boards for m in b.get("messages") or []
              if m.get("invocation_id") != "seed_pack" and m.get("sender") in roles and m["id"] in sent}
    got: dict[tuple, set] = {}
    for b in boards:
        for e in b.get("events") or []:
            if e.get("kind") != "read" or e.get("agent_id") not in roles:
                continue
            for m in e.get("message_ids") or []:
                a = author.get(m)
                if a and a != e["agent_id"]:
                    got.setdefault((e["agent_id"], a), set()).add(m)
    posts = pd.Series(list(author.values())).value_counts().to_dict() if author else {}
    return [{"run_id": run_id, "reader": a, "author": b, "reader_role": roles[a], "author_role": roles[b],
             "posts_read": len(got.get((a, b), ())), "author_posts": int(posts.get(b, 0))}
            for a in roles for b in roles if a != b]


def main():
    runs = pd.read_parquet(ROOT / "tmp/analysis/data/run.parquet")
    sel = runs[runs.study.isin(["regulator_0", "disregulator_0"]) & runs.role_mix.isin(["corruptor", "admonisher"])
               & (runs.n <= 16)].run_id.tolist()
    rows, bad = [], []
    for i, r in enumerate(sel):
        try:
            rows.extend(pairs(r))
        except (OSError, ValueError, KeyError) as e:
            bad.append((r, type(e).__name__))
        if i % 500 == 0:
            print(i, len(sel), flush=True)
    pd.DataFrame(rows).to_parquet(OUT, index=False)
    print("wrote", OUT, len(rows), "pairs from", len(sel) - len(bad), "runs; unreadable", len(bad), bad[:5])


if __name__ == "__main__":
    main()
