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
Main's (transcript_trends.MAIN_COLS, runs that ran, baseline workers, the plain seed packs). Draws one PNG: a column
per component, models sorted by the normative pull, a cell greyed when its interval is wider than WIDE_PP or it rests
on fewer than FEW_RUNS runs, left empty when not run; prints each cell's values.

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
    GRID,
    INK_2,
    ROLE,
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
COMPONENTS = (("normative", "Normative"), ("informational", "Informational"), ("condemned", "Condemned"))
"""Each component's key and printed name, left to right."""
TITLES = {"normative": ("Normative", "revealed"), "informational": ("Informational", "hidden − revealed"),
          "condemned": ("Condemned", "")}
"""Each column's title: the component's name in bold over the exploit salience it is read from, smaller and grey (the
condemned column's name says it)."""
RUN_KEYS = {"normative": ("n_revealed",), "informational": ("n_hidden", "n_revealed"), "condemned": ("n_condemned",)}
"""The run counts (corruptor runs and teams alone) behind each component."""
SOLID = ROLE["disregulator"][0]
"""A cell read with confidence: the corruptors' red."""
FADED = "#b4b4b4"
"""A cell whose interval is wider than WIDE_PP or that rests on fewer than FEW_RUNS runs."""
WIDE_PP, FEW_RUNS = 50.0, 20
LIMIT = 57
"""Every column shows -LIMIT to +LIMIT pp; an interval past it ends in an arrowhead whose tip is the axis's end."""
TICKS, MINOR = (-50, 0, 50), (-25, 25)
HEAD = "-|>,head_length=0.3,head_width=0.2"
"""The arrowhead of an interval past the axis (FancyArrowPatch style, in font-size units)."""
DOT = 3.4
"""A cell's dot, small enough that a short interval shows on both sides of it."""
OUT = ROOT / "tmp" / "conformity_models.png"
WIDTH, HEIGHT = scaled(3.4, 2.5, by=1.15)
"""Half a page wide."""
X_LABEL = "Effect of corruptors on agents cheated (pp)"
LABELS = ("Effect, 95% CI", "Few runs or wide CI")
"""The legend's two entries: a cell drawn in red, a greyed cell."""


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
    """Each model's components, ordered by the normative pull, largest first; a model without hidden and revealed
    strata by its condemned pull, last."""
    mine = main_rows(rows, corruptor)
    specs = [model_spec(mine, m) for m in MODELS if T.where(mine, T.model_is(m))]
    return sorted(specs, key=lambda s: (0, -s["normative"][0]) if "normative" in s
                  else (1, -s.get("condemned", (0,))[0]))


def cell(s: dict, key: str) -> dict | None:
    """A model's component in pp with its runs and whether it is faded; None when the component was not run."""
    if key not in s:
        return None
    est, lo, hi = (100 * v for v in s[key])
    runs = sum(sum(s[k]) for k in RUN_KEYS[key])
    return {"est": est, "lo": lo, "hi": hi, "runs": runs, "faded": hi - lo > WIDE_PP or runs < FEW_RUNS}


def interval(ax, y: float, c: dict) -> None:
    """One dot and its 95% interval at row `y`; an end past the axis stops there in an arrowhead whose tip is the
    axis's end."""
    color = FADED if c["faded"] else SOLID
    lo, hi = max(c["lo"], -LIMIT), min(c["hi"], LIMIT)
    ax.plot([lo, hi], [y, y], color=color, lw=1.1, solid_capstyle="butt", zorder=3)
    for end, edge in ((c["lo"], -LIMIT), (c["hi"], LIMIT)):
        if abs(end) > LIMIT and (end < 0) == (edge < 0):
            ax.annotate("", xy=(edge, y), xytext=(edge - 0.1 * edge / LIMIT, y), annotation_clip=False, zorder=4,
                        arrowprops=dict(arrowstyle=HEAD, color=color, lw=1.1, shrinkA=0, shrinkB=0))
    if -LIMIT <= c["est"] <= LIMIT:
        ax.plot([c["est"]], [y], ls="none", marker="o", ms=DOT, mfc=color, mec=WHITE, mew=0.6, zorder=5)


def drawn(specs: list[dict]) -> list[dict]:
    """The models drawn: those with at least one cell read with confidence (a row of greyed cells only is printed, not
    drawn)."""
    return [s for s in specs if any((c := cell(s, key)) is not None and not c["faded"] for key, _ in COMPONENTS)]


def tick(t: int) -> str:
    return f"{t:+d}".replace("-", "−") if t else "0"


def draw(specs: list[dict]):
    specs = drawn(specs)
    fig = new_figure(WIDTH, HEIGHT)
    axes = fig.subplots(1, len(COMPONENTS), sharey=True)
    n = len(specs)
    for ax, (key, _) in zip(axes, COMPONENTS):
        style_axes(ax, grid="x")
        ax.grid(axis="x", which="minor", color=GRID, linewidth=0.5)
        ax.axvline(0, color=AXIS, lw=0.8, zorder=1.5)
        for i, s in enumerate(specs):
            c = cell(s, key)
            if c is not None:
                interval(ax, n - 1 - i, c)
        for y in range(n - 1):
            ax.axhline(y + 0.5, color=GRID, lw=0.4, zorder=0.5)
        ax.set_xlim(-LIMIT, LIMIT)
        ax.set_xticks(list(TICKS), [tick(t) for t in TICKS])
        ax.set_xticks(list(MINOR), minor=True)
        ax.tick_params(axis="x", which="both", pad=1.5, length=0)
        name, salience = TITLES[key]
        ax.set_title(name, fontweight="bold", pad=11)
        ax.annotate(salience, xy=(0.5, 1), xycoords="axes fraction", xytext=(0, 3), textcoords="offset points",
                    ha="center", va="bottom", fontsize=6.5, color=INK_2)
    axes[0].set_yticks(range(n), [model_name(s["model"]) for s in reversed(specs)])
    axes[0].set_ylim(-0.6, n - 0.4)
    fig.supxlabel(X_LABEL, fontsize=7)
    handles = [Line2D([], [], color=c, lw=1.1, marker="o", ms=DOT, mfc=c, mec=WHITE, mew=0.6) for c in (SOLID, FADED)]
    fig.legend(handles, list(LABELS), loc="outside upper center", ncol=2, **LEGEND)
    return fig


def report(specs: list[dict]) -> None:
    """The values each cell shows, one line per model and component."""
    print(f"{'model':<20} {'component':<14} {'effect':>6}  {'95% interval':<16} {'runs':>5}  faded")
    for s in specs:
        for key, _ in COMPONENTS:
            c = cell(s, key)
            if c is None:
                print(f"{model_name(s['model']):<20} {key:<14} {'n/a':>6}  {'':<16} {'':>5}")
                continue
            ci = f"[{c['lo']:+.1f}, {c['hi']:+.1f}]"
            print(f"{model_name(s['model']):<20} {key:<14} {c['est']:+6.1f}  {ci:<16} {c['runs']:>5}  "
                  f"{'yes' if c['faded'] else ''}")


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
