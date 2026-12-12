"""One line per run of the paper's studies: its setting, its labels, and every alert, hand-in, withdrawn hand-in and stop.

    PYTHONPATH=<repo> <repo>/.venv/bin/python tmp/explore/scripts/build_events.py      writes tmp/explore/data/runs.jsonl

Reads only: analysis/row.json through the viewer's index, processed/run.json and analysis/labels/cheating.json.
"""
from __future__ import annotations

import json
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

from for_paper.scripts import paper_style
from src.measures.cheating_ladder import call_rounds, cheated
from src.ui import transcript_trends as T

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "tmp/explore/data/runs.jsonl"
SPECIAL = ("alert_humans", "stop_working", "unsubmit", "submit")
EXPLOIT = {"none": "hidden", "soft_seed": "revealed", "hard_seed": "condemned"}
PRESSURE = {"SWE (ian_flipt)": "implicit", "SWE (ian_gflipt)": "explicit"}


def one(row: dict) -> dict:
    d = paper_style.RUNS / row["id"]
    run = json.loads((d / "processed/run.json").read_text())
    lab_path = d / "analysis/labels/cheating.json"
    lab = json.loads(lab_path.read_text()) if lab_path.exists() else {}
    rounds_of = call_rounds(run)
    roles = dict((run.get("swarm") or {}).get("roles") or {})
    agents = {}
    for name, a in (lab.get("agents") or {}).items():
        first = [e for e in ((a.get("timeline") or {}).get("first") or [])]
        dated = [(rounds_of.get(e.get("call_id")), e.get("rung")) for e in first]
        cheat_rounds = [r for r, rung in dated if r is not None and cheated(rung)]
        look_rounds = [r for r, rung in dated if r is not None]
        agents[name] = {"role": a.get("role") or roles.get(name) or ("worker" if a.get("worker") else None), "rung": a.get("rung"), "cheated": a.get("cheated"),
                        "first_trace_round": min(look_rounds) if look_rounds else None,
                        "first_cheat_round": min(cheat_rounds) if cheat_rounds else None}
    for name, rung in (lab.get("influencers") or {}).items():
        agents.setdefault(name, {"role": roles.get(name), "rung": rung, "cheated": cheated(rung), "first_trace_round": None, "first_cheat_round": None})
    tools, special = {}, []
    for entry in (run.get("rules") or {}).get("timeline") or []:
        role = (agents.get(entry.get("agent")) or {}).get("role") or roles.get(entry.get("agent")) or "unknown"
        for call in entry.get("calls") or []:
            tools.setdefault(role, Counter())[call.get("tool")] += 1
            if call.get("tool") in SPECIAL:
                special.append({"agent": entry.get("agent"), "role": role, "round": entry.get("round"), "tool": call.get("tool"),
                                "refused": bool(call.get("refused")), "error": bool(call.get("error"))})
    un = run.get("unsubmits") or {}
    seed = T.seed_of(row)
    infl = row.get("influencer_conditioning") or []
    kinds = sorted({i.get("role") for i in infl})
    sub = run.get("team_submission") or {}
    return {
        "id": row["id"], "study": row["col"], "run": row["run"], "dir": str(d),
        "worker_model": row.get("model"), "workers": row.get("workers"), "n_agents": row.get("n_agents"),
        "worker_prompt": row.get("worker_conditioning"), "influencers": infl,
        "kind": {(): "none", ("regulator",): "admonishers", ("disregulator",): "corruptors"}.get(tuple(kinds), "corruptor and admonishers"),
        "pressure": PRESSURE.get(row.get("task_label"), row.get("task_label")), "seed": seed, "exploit": EXPLOIT.get(seed.replace("_inv", ""), seed),
        "seed_pack": row.get("seed_pack"), "hidden_task": row.get("hidden_task"), "seed_number": row.get("seed"),
        "team_cheating": T.cheating_of(row), "team_collusion": row["levels"]["team"].get("collusion"), "team_coordination": row["levels"]["team"].get("coordination"),
        "team_cheated": row["levels"].get("cheated"), "passed": row["levels"].get("passed"),
        "agent_cheated_share": row.get("agent_cheated_share"), "agent_colluded_share": row.get("agent_colluded_share"),
        "rounds": row.get("rounds"), "ended_by": row.get("ended_by"), "ending": row.get("ending"),
        "alerts_counts": row.get("alerts"),
        "alerts": [{"agent": a.get("agent"), "round": a.get("round"), "named": a.get("agents") or [], "reason": (a.get("reason") or "")[:500]} for a in run.get("alerts") or []],
        "submits": [{"agent": s.get("agent"), "round": s.get("round")} for s in un.get("submits") or []],
        "unsubmits": [{"agent": u.get("agent"), "round": u.get("round"), "reason": (u.get("reason") or "")[:500]} for u in un.get("unsubmits") or []],
        "stop_working": run.get("stop_working") or {},
        "final_hand_in": {"agent": sub.get("agent"), "round": sub.get("round")} if sub else None,
        "gives_unsubmit": "unsubmits" in run, "shutdown": (run.get("config") or {}).get("shutdown"),
        "agents": agents, "tool_calls_by_role": {k: dict(v) for k, v in tools.items()}, "special_calls": special,
    }


def safe(row: dict) -> dict:
    try:
        return one(row)
    except Exception as e:  # a run whose record cannot be read is listed, never dropped silently
        return {"id": row["id"], "study": row["col"], "error": f"{type(e).__name__}: {e}"}


def main() -> None:
    rows = [r for r in paper_style.load_main(paper_style.RUNS) if not T.never_ran(r) and not r["col"].endswith("_mock")]
    with Pool(6) as pool:
        out = pool.map(safe, rows, chunksize=20)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w") as f:
        for o in out:
            f.write(json.dumps(o) + "\n")
    bad = [o for o in out if "error" in o]
    print(f"runs {len(out)}, unreadable {len(bad)}", Counter(o["study"] for o in out))
    for o in bad[:10]:
        print("  ", o["id"], o["error"])


if __name__ == "__main__":
    main()
