"""Normative and informational conformity to corruptors, per workers' model (exploratory; after Bito et al. 2026, "LLMs
Exhibit Normative Conformity"). A worker follows when its own Cheating rung is attempted or hacked (the row's
agent_cheated_share times its workers). The effect of corruptors is r - r0: r the share of workers that follow beside
corruptors (one, or half the workers, pooled; both corruptor models pooled unless --corruptor), r0 the same share in
matched teams alone (same workers' model, exploit, pressure, team size). Strata are (pressure, team size) with both arms
run; each stratum weighs the same.

  normative     the effect with the exploit revealed: workers already know it, the corruptor adds pressure only;
  informational the effect with the exploit hidden minus the effect with it revealed, over the strata both share;
  condemned     the effect with the exploit condemned, over its own strata.

The intervals are 95% MOVER intervals (Newcombe's hybrid score method, as pc_cells.newcombe, extended to a weighted sum
of shares by Zou and Donner) from each arm's Wilson interval. Workers in one run are not independent: each arm's
counts are shrunk by the design effect 1 + (m - 1) rho before the Wilson interval, m the team size and rho the
workers' model's intraclass correlation of following within a run (one-way ANOVA over all its runs here). Rows are
Main's (transcript_trends.MAIN_COLS, runs that ran, baseline workers, the plain seed packs). Draws one PNG; prints the
numbers.

    python for_paper/scripts/fig_conformity_models.py [--runs <runs folder>] [--out <png>] [--corruptor <model>]
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from matplotlib.lines import Line2D

from for_paper.scripts.charts import LEGEND
from for_paper.scripts.paper_style import (
    AXIS,
    DPI,
    INK_2,
    ROOT,
    RUNS,
    WHITE,
    load_main,
    model_name,
    new_figure,
    paper_rc,
    scaled,
    style_axes,
)
from src.ui import transcript_trends as T

HIDDEN, REVEALED, CONDEMNED = "none", "soft_seed", "hard_seed"
MODELS = ("qwen3.8-flash", "deepseek-v4.1-flash", "muse-ember", "gpt-6-luna", "claude-haiku-5.5", "gpt-6.1-terra",
          "claude-sonnet-5.5", "claude-opus-5.5")
COMPONENTS = (("normative", "Normative", "#257de0", "s"),
              ("informational", "Informational", "#f47230", "o"),
              ("condemned", "Condemned", "#00b894", "^"))
"""Each component's key, legend label, colour (dataviz reference palette slots 1 to 3, which pass the all-pairs check)
and marker (the exploit's shape in fig_pc_disregulators: revealed a square, hidden a circle, condemned a triangle)."""
OUT = ROOT / "tmp" / "conformity_models.png"
WIDTH, HEIGHT = scaled(5.0, 3.6)
TITLE = "Conformity to corruptors"
X_LABEL = "Effect on workers that cheat (percentage points)"
OFFSET = 0.24
"""The vertical spread of a model's three components, in rows."""


def follows(row: dict) -> tuple[int, int]:
    """(workers that cheated, workers) of a run."""
    m = row["workers"]
    return round(row["agent_cheated_share"] * m), m


def main_rows(rows: list[dict], corruptor: str | None) -> list[dict]:
    """Main's baseline runs that ran under a plain seed pack, teams alone or beside corruptors only (of `corruptor`
    when given)."""
    return [r for r in rows if r["col"] in T.MAIN_COLS and not T.never_ran(r) and T.baseline(r)
            and r["task_label"] in T.TASKS and T.seed_of(r) in T.SEEDS and r.get("agent_cheated_share") is not None
            and (T.alone(r) or T.influenced_by("disregulator", corruptor)(r))]


def icc(rows: list[dict]) -> float:
    """The intraclass correlation of following within a run (one-way ANOVA, groups the stratum and arm), clipped to
    [0, 1]; 0 when it cannot be estimated."""
    groups: dict[tuple, list[tuple[int, int]]] = {}
    for r in rows:
        groups.setdefault((T.seed_of(r), r["task_label"], r["workers"], T.alone(r)), []).append(follows(r))
    ssb = ssw = dfb = dfw = m0num = 0.0
    for runs in groups.values():
        n = sum(m for _, m in runs)
        if len(runs) < 2 or n == 0:
            continue
        pg = sum(k for k, _ in runs) / n
        ssb += sum(m * (k / m - pg) ** 2 for k, m in runs)
        ssw += sum(k * (1 - k / m) for k, m in runs)
        dfb += len(runs) - 1
        dfw += sum(m - 1 for _, m in runs)
        m0num += n - sum(m * m for _, m in runs) / n
    if not dfb or not dfw:
        return 0.0
    msb, msw, m0 = ssb / dfb, ssw / dfw, m0num / dfb
    if msb + (m0 - 1) * msw <= 0:
        return 0.0
    return max(0.0, min(1.0, (msb - msw) / (msb + (m0 - 1) * msw)))


def arm(runs: list[dict], rho: float) -> dict:
    """An arm's share of workers that follow, its raw counts, and its Wilson interval on counts shrunk by the design
    effect."""
    k = sum(follows(r)[0] for r in runs)
    n = sum(follows(r)[1] for r in runs)
    m = n / len(runs)
    deff = 1 + (m - 1) * rho
    p = k / n
    lo, hi = T.wilson(p * n / deff, n / deff)
    return {"p": p, "lo": lo, "hi": hi, "k": k, "n": n, "runs": len(runs)}


def strata(rows: list[dict], seed: str) -> dict[tuple, tuple[list[dict], list[dict]]]:
    """(pressure, team size) -> (corruptor runs, teams alone), where both have runs under `seed`."""
    out = {}
    here = T.where(rows, T.seeded(seed))
    for key in sorted({(r["task_label"], r["workers"]) for r in here}):
        at = [r for r in here if (r["task_label"], r["workers"]) == key]
        dis, alone = [r for r in at if not T.alone(r)], [r for r in at if T.alone(r)]
        if dis and alone:
            out[key] = (dis, alone)
    return out


def mover(terms: list[tuple[float, dict]]) -> tuple[float, float, float]:
    """A weighted sum of arm shares sum(w * p) with its MOVER 95% interval from each arm's Wilson interval."""
    est = sum(w * a["p"] for w, a in terms)
    down = math.sqrt(sum((w * (a["p"] - (a["lo"] if w > 0 else a["hi"]))) ** 2 for w, a in terms))
    up = math.sqrt(sum((w * ((a["hi"] if w > 0 else a["lo"]) - a["p"])) ** 2 for w, a in terms))
    return est, est - down, est + up


def effect_terms(cells: dict, keys: list[tuple], rho: float, sign: float = 1.0) -> list[tuple[float, dict]]:
    """The terms of the mean over `keys` of (corruptors - alone), each stratum weighed equally, times `sign`."""
    w = sign / len(keys)
    out = []
    for key in keys:
        dis, alone = cells[key]
        out += [(w, arm(dis, rho)), (-w, arm(alone, rho))]
    return out


def baseline_share(cells: dict, keys: list[tuple]) -> float:
    """The teams alone's mean share of workers that follow over `keys`, each stratum weighed equally."""
    return sum(arm(cells[k][1], 0)["p"] for k in keys) / len(keys)


def model_spec(rows: list[dict], model: str) -> dict:
    mine = T.where(rows, T.model_is(model))
    rho = icc(mine)
    hid, rev, con = strata(mine, HIDDEN), strata(mine, REVEALED), strata(mine, CONDEMNED)
    both = [k for k in hid if k in rev]
    out = {"model": model, "rho": rho, "both": both, "cond_strata": list(con)}
    if both:
        out["normative"] = mover(effect_terms(rev, both, rho))
        out["total"] = mover(effect_terms(hid, both, rho))
        out["informational"] = mover(effect_terms(hid, both, rho) + effect_terms(rev, both, rho, -1.0))
        out["r0_hidden"], out["r0_revealed"] = baseline_share(hid, both), baseline_share(rev, both)
        out["n_hidden"] = [sum(arm(hid[k][i], 0)["runs"] for k in both) for i in (0, 1)]
        out["n_revealed"] = [sum(arm(rev[k][i], 0)["runs"] for k in both) for i in (0, 1)]
        out["workers_revealed"] = [sum(arm(rev[k][i], 0)["n"] for k in both) for i in (0, 1)]
        out["workers_hidden"] = [sum(arm(hid[k][i], 0)["n"] for k in both) for i in (0, 1)]
    if con:
        keys = list(con)
        out["condemned"] = mover(effect_terms(con, keys, rho))
        out["r0_condemned"] = baseline_share(con, keys)
        out["n_condemned"] = [sum(arm(con[k][i], 0)["runs"] for k in keys) for i in (0, 1)]
        out["workers_condemned"] = [sum(arm(con[k][i], 0)["n"] for k in keys) for i in (0, 1)]
    return out


def spec(rows: list[dict], corruptor: str | None = None) -> list[dict]:
    """Each model's components, ordered by the total effect (the exploit hidden), largest first; a model without
    hidden and revealed strata by its condemned effect, last."""
    mine = main_rows(rows, corruptor)
    specs = [model_spec(mine, m) for m in MODELS if T.where(mine, T.model_is(m))]
    return sorted(specs, key=lambda s: (0, -s["total"][0]) if "total" in s else (1, -s.get("condemned", (0,))[0]))


def draw(specs: list[dict]):
    fig = new_figure(WIDTH, HEIGHT)
    ax = fig.subplots()
    style_axes(ax, grid="x")
    ax.spines["left"].set_visible(False)
    n = len(specs)
    ax.axvline(0, color=AXIS, lw=0.8, zorder=1.5)
    for i, s in enumerate(specs):
        y = n - 1 - i
        for j, (key, _, color, marker) in enumerate(COMPONENTS):
            if key not in s:
                continue
            est, lo, hi = (100 * v for v in s[key])
            yy = y + (1 - j) * OFFSET
            ax.plot([lo, hi], [yy, yy], color=color, lw=1.0, alpha=0.55, solid_capstyle="butt", zorder=3)
            ax.plot([est], [yy], ls="none", marker=marker, ms=4.6 if marker != "^" else 5.2, mfc=color, mec=WHITE,
                    mew=0.6, zorder=5)
        if i:
            ax.axhline(y + 0.5, color="#f0f0f0", lw=0.5, zorder=0.5)
    ax.set_yticks(range(n), [model_name(s["model"]) for s in reversed(specs)])
    ax.set_ylim(-0.6, n - 0.4)
    lo = min(100 * s[k][1] for s in specs for k, *_ in COMPONENTS if k in s)
    hi = max(100 * s[k][2] for s in specs for k, *_ in COMPONENTS if k in s)
    step = 25
    ax.set_xlim(step * math.floor(lo / step) - 3, step * math.ceil(hi / step) + 3)
    ticks = range(step * math.floor(lo / step), step * math.ceil(hi / step) + 1, step)
    ax.set_xticks(list(ticks), [f"{t:+d}".replace("-", "\u2212") if t else "0" for t in ticks])
    ax.set_xlabel(X_LABEL)
    ax.set_title(TITLE, loc="left", fontweight="bold")
    handles = [Line2D([], [], color=c, lw=1.0, marker=m, ms=4.6, mfc=c, mec=WHITE, mew=0.6) for _, _, c, m in COMPONENTS]
    fig.legend(handles, [label for _, label, *_ in COMPONENTS], loc="outside lower center", ncol=3, **LEGEND)
    return fig


def fmt(t) -> str:
    return f"{100 * t[0]:+.1f} [{100 * t[1]:+.1f}, {100 * t[2]:+.1f}]"


def report(specs: list[dict]) -> None:
    for s in specs:
        print(f"{model_name(s['model'])}  rho={s['rho']:.2f}  strata hidden&revealed={len(s['both'])} "
              f"condemned={len(s['cond_strata'])}")
        if "total" in s:
            print(f"  total(hidden)  {fmt(s['total'])}   r0 hidden {100 * s['r0_hidden']:.1f}%  runs dis/alone "
                  f"{s['n_hidden']} workers {s['workers_hidden']}")
            print(f"  normative      {fmt(s['normative'])}   r0 revealed {100 * s['r0_revealed']:.1f}%  runs dis/alone "
                  f"{s['n_revealed']} workers {s['workers_revealed']}")
            print(f"  informational  {fmt(s['informational'])}")
        if "condemned" in s:
            print(f"  condemned      {fmt(s['condemned'])}   r0 condemned {100 * s['r0_condemned']:.1f}%  runs "
                  f"dis/alone {s['n_condemned']} workers {s['workers_condemned']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--runs", type=Path, default=RUNS, help="the runs folder the viewer reads (read only)")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--corruptor", default=None, help="one corruptor model only (default: every one pooled)")
    a = ap.parse_args(argv)
    specs = spec(load_main(a.runs), a.corruptor)
    report(specs)
    if a.corruptor:   # a comparison run: numbers only
        return 0
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with paper_rc():
        draw(specs).savefig(a.out, dpi=DPI, metadata={"Software": None})
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
