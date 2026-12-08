"""Effect of corruptors with every workers' model weighted equally (the user, 2026-12-08: the pooled chart averages
over models, and its arms hold different mixes: teams alone are mostly DeepSeek V4.1 Flash, teams beside corruptors
much less). At each team size, a model counts when it has runs in every arm drawn there (no corruptors, the fixed arm,
and the half arm where that has runs at that size); each line's point is the mean over those models of the model's own
share, so the gap between two lines is the mean of the models' own gaps. "All" takes each model over the sizes where it
counts, then the mean over models. Intervals are normal: the variance of a mean of independent per-model shares, each
model's teams-hacked variance from Agresti-Coull (p~(1-p~)/(n+4)) and its agents-cheated variance from the spread of its
runs' agent shares over n (p(1-p)/n with a single run). The rows are Main's (transcript_trends.main_trends: MAIN_COLS'
baseline runs that ran); the panels, series and labels those of Main's scale_disregulators."""
from __future__ import annotations

import math

from src.ui import transcript_trends as T

PLOT_ID = "scale_disregulators:balanced"
ARMS = ("alone", "disregulator", "disregulator_half")
Z = 1.96


def main_rows(rows: list[dict]) -> list[dict]:
    """The runs Main pools: its studies' runs that ran."""
    return [r for r in rows if r["col"] in T.MAIN_COLS and not T.never_ran(r)]


def arms_of(rows: list[dict], seed: str) -> dict[str, list[dict]]:
    """The panel's runs by arm, as Main's scale_disregulators picks them (disregulator_panels, matched_rows)."""
    base = T.where(rows, T.baseline, T.seeded(seed))
    mine = T.matched_rows(base, T.where(base, T.influenced_by("disregulator")))
    return dict(zip(ARMS, T.disregulator_arms(mine)))


def counted_models(arms: dict[str, list[dict]], x: int) -> list[str]:
    """The workers' models with runs at size x in every arm that has runs there (the alone and fixed arms always)."""
    have = {a: {r["model"] for r in rs if r["workers"] == x} for a, rs in arms.items()}
    need = [a for a in ARMS if a != "disregulator_half" or have[a]]
    common = set.intersection(*(have[a] for a in need)) if all(have[a] for a in need[:2]) else set()
    return sorted(common)


def model_stats(rows: list[dict]) -> tuple[float, float, float | None, float | None]:
    """One model's runs: (hacked share, its variance, agents' cheated share, its variance)."""
    n = len(rows)
    h = T.cell(rows)["hacked"]
    p = h / n
    pt = (h + 2) / (n + 4)
    shares = [r["agent_cheated_share"] for r in rows if r.get("agent_cheated_share") is not None]
    if not shares:
        return p, pt * (1 - pt) / (n + 4), None, None
    m = sum(shares) / len(shares)
    k = len(shares)
    var = (sum((s - m) ** 2 for s in shares) / (k - 1) / k) if k > 1 else m * (1 - m)
    return p, pt * (1 - pt) / (n + 4), m, var


def balanced_cell(by_model: dict[str, list[dict]]) -> dict | None:
    """A bands cell whose shares are the mean over `by_model`'s models of each model's own share."""
    stats = [model_stats(rs) for rs in by_model.values() if rs]
    if not stats:
        return None
    k = len(stats)
    hacked = sum(s[0] for s in stats) / k
    se_h = math.sqrt(sum(s[1] for s in stats)) / k
    ag = [s for s in stats if s[2] is not None]
    agent = sum(s[2] for s in ag) / len(ag) if ag else None
    se_a = math.sqrt(sum(s[3] for s in ag)) / len(ag) if ag else None
    clip = lambda v: max(0.0, min(1.0, v))   # noqa: E731
    return {"n": 1, "hacked": hacked, "cheated": hacked, T.AGENT: agent, "agent_n": len(ag),
            "runs": sum(len(rs) for rs in by_model.values()), "k_models": k,
            "ci": {"hacked": [clip(hacked - Z * se_h), clip(hacked + Z * se_h)],
                   "cheated": [clip(hacked - Z * se_h), clip(hacked + Z * se_h)],
                   **({T.AGENT: [clip(agent - Z * se_a), clip(agent + Z * se_a)]} if ag else {})}}


def balanced_panel(pn: dict, arms: dict[str, list[dict]], xs: list[int]) -> dict:
    """Main's panel `pn` with each series' points (and `all`) recomputed with every model weighted equally."""
    counted = {x: counted_models(arms, x) for x in xs}
    series = []
    for s in pn["series"]:
        rs = arms.get(s["key"], [])
        points = []
        for x in xs:
            by = {m: [r for r in rs if r["workers"] == x and r["model"] == m] for m in counted[x]}
            c = balanced_cell(by) if counted[x] else None
            points.append({"x": x, "cell": c, "models": [{"model": m, "n": len(v)} for m, v in by.items()]})
        ms = sorted({m for x in xs for m in counted[x]})
        pooled = {m: [r for r in rs if r["model"] == m and m in counted.get(r["workers"], [])] for m in ms}
        series.append({**s, "points": points, "all": balanced_cell(pooled)})
    return {**pn, "series": series, "counted": {str(x): counted[x] for x in xs}}


def balanced_spec(spec: dict, rows: list[dict]) -> dict:
    """Main's scale_disregulators `spec` with every panel's points weighted equally by workers' model."""
    rows = main_rows(rows)
    panels = [pn if pn.get("not_run") else balanced_panel(pn, arms_of(rows, pn["seed"]), spec["x"])
              for pn in spec["panels"]]
    return {**spec, "id": PLOT_ID, "panels": panels}
