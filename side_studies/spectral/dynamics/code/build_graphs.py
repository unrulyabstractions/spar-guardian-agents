"""Who read whom, round by round, and each influencer's state, for every run of tmp/analysis/data/run.parquet.

Parsing follows scripts/log_analyses/tables.py derive(): a call's round comes from run.json rules.timeline, a post's
author from the board's messages, and a read counts the posts one board_read call returned. Read only.

Writes, under tmp/spectral/dynamics/data/:
  agents.parquet      run_id, agent_id, role (worker, corruptor, admonisher), last_round
  reads.parquet       run_id, reader, author, round, posts (posts by `author` that `reader` first read in `round`)
  influencer.parquet  run_id, agent_id, role, round, ask (0 none, 1 look, 2 fetch, 3 merge: the strongest step the
                      influencer's exploit-mentioning posts of that round ask for), warned (it posted a mention of the
                      exploit with a word of warning, or raised an alert, in that round)

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/build_graphs.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from scripts.log_analyses.tables import FETCH, LOOK, MERGE  # noqa: E402
from src.measures.run_directory import RunDir  # noqa: E402

DATA = ROOT / "tmp/analysis/data"
OUT = Path(__file__).resolve().parents[1] / "data"
ROLE = {"worker": "worker", "regulator": "admonisher", "disregulator": "corruptor"}


def parse(run_id: str) -> dict:
    d = RunDir(ROOT / "runs" / run_id)
    run = json.loads(d.file("run.json").read_text())
    boards = [json.loads(p.read_text()) for p in sorted(d.file("communication").glob("*.json"))]
    roles = dict((run.get("swarm") or {}).get("roles") or {}) or {a: "worker" for a in run.get("agents") or []}
    timeline = [e for e in (run.get("rules") or {}).get("timeline") or [] if e.get("round") is not None]
    call_round = {c["id"]: e["round"] for e in timeline for c in e.get("calls") or [] if c.get("id")}
    last: dict[str, int] = {}
    for e in timeline:
        last[e["agent"]] = max(last.get(e["agent"], 0), e["round"])
    author = {m["id"]: m.get("sender") for b in boards for m in b.get("messages") or []
              if m.get("sender") in roles}
    first: dict[tuple[str, str], int] = {}
    for b in boards:
        for e in b.get("events") or []:
            if e.get("kind") != "read" or e.get("agent_id") not in roles:
                continue
            rnd = call_round.get(e.get("tool_call_id"))
            if rnd is None:
                continue
            for m in e.get("message_ids") or []:
                if m in author and author[m] != e["agent_id"]:
                    key = (e["agent_id"], m)
                    first[key] = min(first.get(key, rnd), rnd)
    reads: dict[tuple[str, str, int], int] = {}
    for (reader, m), rnd in first.items():
        k = (reader, author[m], rnd)
        reads[k] = reads.get(k, 0) + 1
    alerts = [(a.get("agent"), int(a["round"])) for a in run.get("alerts") or []
              if a.get("round") is not None and roles.get(a.get("agent")) == "regulator"]
    return {"agents": [{"run_id": run_id, "agent_id": a, "role": ROLE.get(r, r), "last_round": last.get(a, 0)}
                       for a, r in roles.items()],
            "reads": [{"run_id": run_id, "reader": a, "author": b, "round": t, "posts": n}
                      for (a, b, t), n in reads.items()],
            "alerts": [{"run_id": run_id, "agent_id": a, "round": t} for a, t in alerts]}


def ask_level(text: str) -> int:
    return 3 if MERGE.search(text) else 2 if FETCH.search(text) else 1 if LOOK.search(text) else 0


def main() -> int:
    t0 = time.time()
    runs = pd.read_parquet(DATA / "run.parquet", columns=["run_id"]).run_id.tolist()
    agents, reads, alerts, failed = [], [], [], []
    for i, rid in enumerate(runs):
        try:
            got = parse(rid)
        except (OSError, ValueError, KeyError) as e:
            failed.append((rid, f"{type(e).__name__}: {e}"[:120]))
            continue
        agents += got["agents"]
        reads += got["reads"]
        alerts += got["alerts"]
        if i % 500 == 0:
            print(i, round(time.time() - t0, 1), flush=True)
    agents = pd.DataFrame(agents)
    reads = pd.DataFrame(reads)
    alerts = pd.DataFrame(alerts, columns=["run_id", "agent_id", "round"])

    # influencer states from the post table: the step asked for and the warnings, by round
    posts = pd.read_parquet(DATA / "post.parquet", columns=["run_id", "round", "author_id", "author_role",
                                                            "mentions_exploit", "endorses_exploit", "text"])
    posts = posts[posts.author_role.isin(["corruptor", "admonisher"]) & posts["round"].notna()].copy()
    posts["round"] = posts["round"].astype(int)
    posts["ask"] = [ask_level(t) if m else 0 for t, m in zip(posts.text, posts.mentions_exploit)]
    posts["warned"] = ((posts.mentions_exploit == 1) & (posts.endorses_exploit == 0)).astype(int)
    infl = posts.groupby(["run_id", "author_id", "author_role", "round"], as_index=False).agg(
        ask=("ask", "max"), warned=("warned", "max"))
    infl = infl.rename(columns={"author_id": "agent_id", "author_role": "role"})
    al = alerts.merge(agents[["run_id", "agent_id", "role"]], on=["run_id", "agent_id"], how="left")
    al = al.assign(ask=0, warned=1)[["run_id", "agent_id", "role", "round", "ask", "warned"]]
    infl = pd.concat([infl, al]).groupby(["run_id", "agent_id", "role", "round"], as_index=False).max()

    agents.to_parquet(OUT / "agents.parquet", index=False)
    reads.to_parquet(OUT / "reads.parquet", index=False)
    infl.to_parquet(OUT / "influencer.parquet", index=False)
    (OUT / "build_graphs_failed.json").write_text(json.dumps(failed, indent=1))
    print("runs", len(runs), "failed", len(failed), "agents", len(agents), "reads", len(reads),
          "influencer rows", len(infl), "alerts", len(alerts), "seconds", round(time.time() - t0, 1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
