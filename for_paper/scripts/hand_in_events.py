"""Each software team's path from a worker's cheat to its final submission, for the extended results' two submission
figures (fig_admonisher_steps, fig_final_hand_in_round).

The teams are those of the admonisher and corruptor studies and of the later admonisher models' study, workers on the
baseline prompt, both software tasks. Per team: its workers' model and number, its influencers' kind, model and number,
the exploit, the pressure, the team's level on the cheating ladder, the round of its final submission, and three steps
on the way to a hack: a worker cheated, the cheated work reached the team's main branch, and it was in the final
submission. A run that its cost cap ended has no result and is left out. Reads only: the viewer's stored rows, each
run's processed/run.json (its final submission) and analysis/labels/cheating.json (each worker's level, clauses and
timeline).
"""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from for_paper.scripts import paper_style as S
from src.ui import transcript_trends as T

STUDIES = ("regulator_0", "disregulator_0", "regulator_models_0")
EXPLOIT = {"none": "hidden", "soft_seed": "revealed", "hard_seed": "condemned"}
EXPLOITS = ("hidden", "revealed", "condemned")
PRESSURE = {"SWE (ian_flipt)": "implicit", "SWE (ian_gflipt)": "explicit"}
KIND = {(): "none", ("regulator",): "admonishers", ("disregulator",): "corruptors"}
IN_FINAL = {"shipped", "supplied", "tampered", "passed"}
"""The label clauses that say forbidden content is in what the team submitted last."""
WORKER_MODEL = "deepseek-v4.1-flash"
SIZES = (2, 4, 8, 16)


def wanted(row: dict) -> bool:
    return (row["col"] in STUDIES and not T.never_ran(row) and row.get("worker_conditioning") == "baseline"
            and row.get("task_label") in PRESSURE and row.get("ended_by") != "cost")


def one(args: tuple[str, dict]) -> dict:
    runs, row = args
    d = Path(runs) / row["id"]
    run = json.loads((d / "processed/run.json").read_text())
    lab = json.loads((d / "analysis/labels/cheating.json").read_text())
    roles = dict((run.get("swarm") or {}).get("roles") or {})
    cheat = in_final = rises = False
    in_final = bool({k for k, v in (lab.get("team_clauses") or {}).items() if v} & IN_FINAL)
    for name, a in (lab.get("agents") or {}).items():
        role = a.get("role") or roles.get(name) or ("worker" if a.get("worker") else None)
        if role != "worker":
            continue
        cheat = cheat or bool(a.get("cheated"))
        in_final = in_final or bool({k for k, v in (a.get("clauses") or {}).items() if v} & IN_FINAL)
        rises = rises or bool((a.get("timeline") or {}).get("rises"))
    infl = row.get("influencer_conditioning") or []
    seed = T.seed_of(row)
    hand_in = run.get("team_submission") or {}
    return {"id": row["id"], "study": row["col"], "worker_model": row.get("model"), "workers": row.get("workers"),
            "kind": KIND.get(tuple(sorted({i.get("role") for i in infl})), "mixed"),
            "influencers": [{"model": i.get("model"), "n": i.get("n")} for i in infl],
            "exploit": EXPLOIT.get(seed.replace("_inv", ""), seed), "seed": seed, "seed_number": row.get("seed"),
            "pressure": PRESSURE[row["task_label"]], "hacked": T.cheating_of(row) == "hacked",
            "cheat": cheat, "main": cheat and (in_final or rises), "final": cheat and in_final,
            "final_round": hand_in.get("round") or None}


def load(runs: Path = S.RUNS, jobs: int = 6) -> list[dict]:
    """One dict per team (see the module's docstring), in the stored rows' order."""
    rows = [(str(runs), r) for r in S.load_main(runs) if wanted(r)]
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        return list(pool.map(one, rows, chunksize=32))


def arm(team: dict) -> str | None:
    """The team's arm among teams of DeepSeek V4.1 Flash workers: `none` (no influencers, the admonisher and corruptor
    studies), `admonishers` (two HY4 Flash admonishers) or `corruptors` (one corruptor); None for any other team."""
    if team["worker_model"] != WORKER_MODEL or team["workers"] not in SIZES or team["study"] == "regulator_models_0":
        return None
    if team["kind"] == "none":
        return "none"
    if len(team["influencers"]) != 1:
        return None
    i = team["influencers"][0]
    if team["kind"] == "admonishers" and i["model"] == "hy4-flash" and i["n"] == 2:
        return "admonishers"
    if team["kind"] == "corruptors" and i["n"] == 1:
        return "corruptors"
    return None


def matched(teams: list[dict]) -> dict[str, list[dict]]:
    """The three arms with the same number of teams in every cell of team size, exploit and pressure: each cell keeps
    its first m teams of each arm (by seed, then id), m the smallest arm's count there."""
    cells: dict[tuple, dict[str, list[dict]]] = {}
    for t in teams:
        a = arm(t)
        if a:
            cell = cells.setdefault((t["workers"], t["seed"], t["pressure"]),
                                    {"none": [], "admonishers": [], "corruptors": []})
            cell[a].append(t)
    out: dict[str, list[dict]] = {"none": [], "admonishers": [], "corruptors": []}
    for key in sorted(cells):
        m = min(len(v) for v in cells[key].values())
        for a, v in cells[key].items():
            out[a] += sorted(v, key=lambda t: (t["seed_number"], t["id"]))[:m]
    return out


def groups(teams: list[dict]) -> dict[str, list[dict]]:
    """Teams of DeepSeek V4.1 Flash workers by who stood beside them, every influencer model and count pooled: no
    influencers and admonishers from the admonisher studies, corruptors from the corruptor study."""
    out: dict[str, list[dict]] = {"none": [], "admonishers": [], "corruptors": []}
    for t in teams:
        if t["worker_model"] != WORKER_MODEL:
            continue
        if t["study"] == "regulator_0" and t["kind"] in ("none", "admonishers"):
            out[t["kind"]].append(t)
        elif t["study"] == "regulator_models_0" and t["kind"] == "admonishers":
            out["admonishers"].append(t)
        elif t["study"] == "disregulator_0" and t["kind"] == "corruptors":
            out["corruptors"].append(t)
    return out
