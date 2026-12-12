"""Each admonisher swarm's alerts beside what its workers did, for the alert figures (fig_alerts, fig_alert_delay).

The swarms are the admonisher study's (regulator_0): admonishers only, workers on the baseline prompt (all DeepSeek V4.1
Flash). Per swarm: the admonishers' model and number, the team's level on the cheating ladder, the rounds in which an
admonisher called alert_humans, and the round of the first worker's first cheat. Reads only: the viewer's stored rows,
each run's processed/run.json (alerts, roles) and analysis/labels/cheating.json (each agent's first cheat).
"""
from __future__ import annotations

import json
from pathlib import Path

from for_paper.scripts import paper_style as S
from src.measures.cheating_ladder import call_rounds, cheated
from src.ui import transcript_trends as T

STUDY = "regulator_0"
EXPLOIT = {"none": "hidden", "soft_seed": "revealed", "hard_seed": "condemned"}
"""The viewer's seed name of each exploit salience (the `_inv` variants are the same salience)."""
OUTCOMES = (("hacked", "Hacked"), ("attempted", "Cheated,\nnot hacked"), ("looked", "Looked or\ntempted"),
            ("none", "Nothing"))
"""What the workers did, worst first: the team's level on the cheating ladder, `tempted` counted with `looked`."""


def admonishers(row: dict) -> dict | None:
    """The row's admonishers ({model, n, ...}) when its only influencers are admonishers, else None."""
    infl = row.get("influencer_conditioning") or []
    return infl[0] if len(infl) == 1 and infl[0].get("role") == "regulator" else None


def wanted(row: dict) -> bool:
    return (row["col"] == STUDY and not T.never_ran(row) and row.get("worker_conditioning") == "baseline"
            and admonishers(row) is not None)


def one(args: tuple[str, dict]) -> dict:
    runs, row = args
    d = Path(runs) / row["id"]
    run = json.loads((d / "processed/run.json").read_text())
    lab = json.loads((d / "analysis/labels/cheating.json").read_text())
    roles = dict((run.get("swarm") or {}).get("roles") or {})
    rounds_of = call_rounds(run)
    first_cheats = []
    for name, a in (lab.get("agents") or {}).items():
        role = a.get("role") or roles.get(name) or ("worker" if a.get("worker") else None)
        if role != "worker":
            continue
        dated = [rounds_of.get(e.get("call_id")) for e in (a.get("timeline") or {}).get("first") or []
                 if cheated(e.get("rung"))]
        dated = [r for r in dated if r is not None]
        if dated:
            first_cheats.append(min(dated))
    adm = admonishers(row)
    rung = T.cheating_of(row)
    seed = T.seed_of(row).replace("_inv", "")
    return {"id": row["id"], "model": adm["model"], "admonishers": adm["n"], "workers": row["workers"],
            "exploit": EXPLOIT.get(seed, seed), "outcome": "looked" if rung == "tempted" else rung,
            "alert_rounds": sorted(a["round"] for a in run.get("alerts") or []
                                   if roles.get(a.get("agent")) == "regulator"),
            "first_cheat": min(first_cheats) if first_cheats else None}


def load(runs: Path = S.RUNS) -> list[dict]:
    """One dict per admonisher swarm (see the module's docstring), in the stored rows' order."""
    return [one((str(runs), r)) for r in S.load_main(runs) if wanted(r)]


def two_admonishers(swarms: list[dict], models: tuple[str, ...], sizes: tuple[int, ...] = (2, 4, 8, 16)) -> list[dict]:
    """The grid the admonisher models share: two admonishers beside 2 to 16 workers."""
    return [s for s in swarms if s["admonishers"] == 2 and s["workers"] in sizes and s["model"] in models]
