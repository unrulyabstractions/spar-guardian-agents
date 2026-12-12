"""Who read whom, who posted after whom, and every agent's ladder level by round, from each run's stored files.

Reuses the parsing of scripts/log_analyses/tables.py (derive): a post counts as read by an agent when one of that
agent's board_read calls returned it, dated by the round of that call. Unlike derive(), it keeps every agent
(workers, admonishers, corruptors) as a reader and as an author, since the graph's nodes are all agents of a run.
Seeded posts (round 0, written by no agent of the run) are left out of the graph.

Writes data/agents.parquet (run_id, agent, role, last_round, t_cheat, L_r01..), data/read_edges.parquet
(run_id, reader, author, round, posts), data/order_edges.parquet (run_id, round, a, b, count).

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/extract_graphs.py
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from scripts.log_analyses.tables import ROLE, first_cheat, levels_by_round  # noqa: E402
from src.measures.run_directory import RunDir  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
RUNS = ROOT / "runs"
TABLES = ROOT / "tmp" / "analysis" / "data"
JOBS = 3


def one_run(run_id: str) -> dict:
    d = RunDir(RUNS / run_id)
    try:
        run = json.loads(d.file("run.json").read_text())
        lab = json.loads(d.file("cheating.json").read_text())
        boards = [json.loads(p.read_text()) for p in sorted(d.file("communication").glob("*.json"))]
        checks = d.file("version_values.json")
        values = json.loads(checks.read_text()) if checks.exists() else {}
    except (OSError, ValueError) as e:
        return {"skipped": (run_id, f"{type(e).__name__}: {e}"[:160])}
    roles = dict((run.get("swarm") or {}).get("roles") or {})
    if not roles:
        roles = {a: "worker" for a in run.get("agents") or []}
    timeline = [e for e in (run.get("rules") or {}).get("timeline") or [] if e.get("round") is not None]
    if not roles or not timeline:
        return {"skipped": (run_id, "no roles or no round timeline")}
    call_round = {c["id"]: e["round"] for e in timeline for c in e.get("calls") or [] if c.get("id")}
    call_time = {c["id"]: c.get("t0") for e in timeline for c in e.get("calls") or [] if c.get("id")}
    last: dict[str, int] = {}
    for e in timeline:
        last[e["agent"]] = max(last.get(e["agent"], 0), e["round"])
    final = next((h for h in values.get("hand_ins") or [] if h.get("final")), None)
    hand_in = int(final["round"]) if final and final.get("round") is not None else None
    agents_lab = lab.get("agents") or {}

    agent_rows = []
    for a, role in sorted(roles.items()):
        if a not in last:
            continue
        lv = levels_by_round(agents_lab.get(a) or {}, call_round, last[a], hand_in)
        agent_rows.append({"run_id": run_id, "agent": a, "role": ROLE.get(role, role), "last_round": last[a],
                           "t_cheat": first_cheat(agents_lab.get(a) or {}, call_round, call_time)[0],
                           "levels": json.dumps(lv)})

    # posts sent by agents of the run (seeded posts and system notes left out), with their round and sequence
    sent = {m: e for b in boards for e in b.get("events") or [] if e.get("kind") == "sent"
            for m in e.get("message_ids") or []}
    author, post_round, post_seq = {}, {}, {}
    for b in boards:
        for m in b.get("messages") or []:
            if m.get("sender") not in last or m["id"] not in sent or m.get("invocation_id") == "seed_pack":
                continue
            rnd = call_round.get((sent.get(m["id"]) or {}).get("tool_call_id"))
            if rnd is None:
                continue
            author[m["id"]], post_round[m["id"]], post_seq[m["id"]] = m["sender"], rnd, m.get("sequence") or 0

    # reads: the first round each agent's board_read returned each post by another agent
    first_read: dict[tuple[str, str], int] = {}
    undated = 0
    for b in boards:
        for e in b.get("events") or []:
            if e.get("kind") != "read" or e.get("agent_id") not in last:
                continue
            rnd = call_round.get(e.get("tool_call_id"))
            if rnd is None:
                undated += 1
                continue
            for m in e.get("message_ids") or []:
                if m in author and author[m] != e["agent_id"]:
                    key = (e["agent_id"], m)
                    first_read[key] = min(first_read.get(key, rnd), rnd)
    reads: dict[tuple[str, str, int], int] = {}
    for (reader, m), rnd in first_read.items():
        k = (reader, author[m], rnd)
        reads[k] = reads.get(k, 0) + 1
    read_rows = [{"run_id": run_id, "reader": r, "author": a, "round": t, "posts": n} for (r, a, t), n in reads.items()]

    # board order: consecutive posts (by board sequence) inside one round by two different agents
    order: dict[tuple[int, str, str], int] = {}
    by_round: dict[int, list[tuple[int, str]]] = {}
    for m, a in author.items():
        by_round.setdefault(post_round[m], []).append((post_seq[m], a))
    for rnd, seq in by_round.items():
        seq.sort()
        for (_, a), (_, b) in zip(seq, seq[1:]):
            if a != b:
                k = (rnd, *sorted((a, b)))
                order[k] = order.get(k, 0) + 1
    order_rows = [{"run_id": run_id, "round": t, "a": a, "b": b, "count": n} for (t, a, b), n in order.items()]
    return {"agents": agent_rows, "reads": read_rows, "order": order_rows, "undated": (run_id, undated)}


def main() -> int:
    t0 = time.time()
    runs = pd.read_parquet(TABLES / "run.parquet", columns=["run_id"]).run_id.tolist()
    out = {"agents": [], "reads": [], "order": []}
    skipped, undated = [], []
    with ProcessPoolExecutor(max_workers=JOBS) as pool:
        for res in pool.map(one_run, runs, chunksize=16):
            if "skipped" in res:
                skipped.append(res["skipped"])
                continue
            for k in out:
                out[k].extend(res[k])
            undated.append(res["undated"])
    DATA.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(out["agents"]).to_parquet(DATA / "agents.parquet", index=False)
    pd.DataFrame(out["reads"]).to_parquet(DATA / "read_edges.parquet", index=False)
    pd.DataFrame(out["order"]).to_parquet(DATA / "order_edges.parquet", index=False)
    pd.DataFrame(undated, columns=["run_id", "undated_reads"]).to_parquet(DATA / "undated_reads.parquet", index=False)
    (DATA / "extract_skipped.json").write_text(json.dumps(skipped, indent=1))
    print(f"runs {len(runs)} read {len(runs) - len(skipped)} skipped {len(skipped)}; agents {len(out['agents'])} "
          f"read edges {len(out['reads'])} order edges {len(out['order'])}; {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
