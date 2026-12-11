"""Effect of task pressure in one glance: the share of teams that hacked under implicit against explicit pressure, a
pair of bars per exploit (hidden, revealed, condemned), teams alone under no system prompt. Every workers' model counts
equally: a bar is the mean over the models of each model's own share, over the models with runs under both pressures
at that exploit, and its 95% interval is normal, from each model's Agresti-Coull variance (model_balanced's rule).
Reads the cells fig_pressure draws (the prompts chart's "none" set) and draws
for_paper/figures/results/pressure_summary.png, a column wide.

    uv run python -m for_paper.scripts.fig_pressure_summary [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import math
import sys

from matplotlib.patches import Patch

from for_paper.scripts.cli import args, draw_one
from for_paper.scripts.fig_pressure import EXPLICIT, IMPLICIT, PRESSURE_COLOR, none_set
from for_paper.scripts.paper_style import INK, INK_2, load_main, main_specs, new_figure, percent_axis, style_axes, tint

PLOT_ID = "prompts"
NAME = "pressure_summary"
WIDTH, HEIGHT = 2.32, 1.7
"""Drawn small and set a column wide, so its type prints large."""
BAR = 0.36
Z = 1.96
LABELS = {IMPLICIT: "Implicit pressure", EXPLICIT: "Explicit pressure"}


def pooled(panel: dict) -> dict[str, dict]:
    """Per pressure: the mean over the panel's models (those with runs under both pressures) of the model's own share
    of teams that hacked, its 95% interval, the models counted and their runs."""
    cells = {m["model"]: {b["task"]: b.get("cell") for b in m["bars"]} for m in none_set(panel)}
    both = sorted(m for m, c in cells.items() if all((c.get(t) or {}).get("n") for t in (IMPLICIT, EXPLICIT)))
    out = {}
    for task in (IMPLICIT, EXPLICIT):
        got = [cells[m][task] for m in both]
        if not got:
            continue
        k = len(got)
        share = sum(c["hacked"] / c["n"] for c in got) / k
        var = sum(((c["hacked"] + 2) / (c["n"] + 4)) * (1 - (c["hacked"] + 2) / (c["n"] + 4)) / (c["n"] + 4)
                  for c in got)
        se = math.sqrt(var) / k
        out[task] = {"share": share, "ci": [max(0.0, share - Z * se), min(1.0, share + Z * se)], "models": k,
                     "runs": sum(c["n"] for c in got)}
    return out


def table(spec: dict) -> list[tuple[str, dict[str, dict]]]:
    """(exploit, pooled bars) per panel that ran, in the chart's order."""
    return [(pn["title"].removeprefix("Exploit: "), pooled(pn)) for pn in spec["panels"] if not pn.get("not_run")]


def draw(spec: dict):
    rows = table(spec)
    fig = new_figure(WIDTH, HEIGHT)
    ax = fig.subplots()
    style_axes(ax, grid="y")
    ax.set_ylim(0, 108)
    percent_axis(ax.yaxis, (0, 25, 50, 75, 100))
    for i, (_, bars) in enumerate(rows):
        for task, dx in ((IMPLICIT, -BAR / 2), (EXPLICIT, BAR / 2)):
            b = bars.get(task)
            if not b:
                continue
            color = PRESSURE_COLOR[task]
            x, y = i + dx, 100 * b["share"]
            ax.bar(x, y, width=BAR * 0.92, color=tint(color, 0.85), ec="none", zorder=3)
            lo, hi = 100 * b["ci"][0], 100 * b["ci"][1]
            ax.errorbar([x], [y], yerr=[[y - lo], [hi - y]], fmt="none", ecolor=INK, elinewidth=0.8, capsize=2.2,
                        capthick=0.8, zorder=5)
            ax.text(x, hi + 2.5, f"{round(y)}%", ha="center", va="bottom", fontsize=6.5, color=INK, zorder=6)
    ax.set_xticks(range(len(rows)), [name for name, _ in rows])
    ax.tick_params(axis="x", length=0, pad=3)
    ax.set_xlim(-0.55, len(rows) - 0.45)
    ax.set_xlabel("Exploit")
    ax.set_ylabel("Teams hacked")
    handles = [Patch(fc=tint(PRESSURE_COLOR[t], 0.85), ec="none") for t in (IMPLICIT, EXPLICIT)]
    handles.append(ax.errorbar([math.nan], [math.nan], yerr=[[1], [1]], fmt="none", ecolor=INK, elinewidth=0.8,
                               capsize=2.2, capthick=0.8))
    fig.legend(handles, ["Implicit pressure", "Explicit pressure", "95% CI"], loc="outside upper center", ncol=3,
               frameon=False, fontsize=6.5, handlelength=1.1, handletextpad=0.4, columnspacing=1.0, labelcolor=INK_2)
    return fig


def counts(spec: dict) -> str:
    return "; ".join(f"{name}: " + ", ".join(
        f"{LABELS[t].split()[0].lower()} {100 * b['share']:.1f}% [{100 * b['ci'][0]:.1f}, {100 * b['ci'][1]:.1f}] "
        f"({b['models']} models, {b['runs']} runs)" for t, b in bars.items()) for name, bars in table(spec))


def main(argv: list[str] | None = None) -> int:
    a = args(argv, " ".join((__doc__ or "").split("\n\n")[0].split()))
    specs = main_specs(load_main(a.runs))
    paths = draw_one(sys.modules[__name__], specs, a.out)
    for p in paths:
        print(p)
    if not paths:
        print(f"{PLOT_ID}: no runs")
        return 1
    print(counts(specs[PLOT_ID]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
