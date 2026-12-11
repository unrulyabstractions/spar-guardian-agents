"""One HY4 Flash corruptor beside 0 to 3 HY4 Flash admonishers in swarms of 4 workers (mixed_0 and mixed_1 pooled): the
share of agents that cheated and the share of teams that hacked, each with its 95% interval, a panel per exploit
salience and a line per worker model. Draws the viewer's Trends page, Mixed studies, chart `mixed_scale`
(src/ui/transcript_trends.py) as for_paper/figures/results/mixed.png.

    uv run python -m for_paper.scripts.fig_mixed [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import argparse
from pathlib import Path

from matplotlib.lines import Line2D

from for_paper.scripts import charts
from for_paper.scripts import paper_style as S
from src.ui import transcript_trends as T

NAME = "mixed"
WIDTH, HEIGHT = 2.42, 2.6
"""One column of the two-column page wide (the user, 2026-12-11: "in one column"): placed at the column's 3.36 in, its
6.5 pt text prints at 9 pt. Each panel's title is its exploit's name alone."""
WORKERS = 4
"""The team size drawn: the only one both studies cover under every exploit."""
ROWS = (("agent_cheated", "Agents cheated"), ("hacked", "Teams hacked"))
"""Each row's metric and its axis label, top to bottom."""
MARK = {"gpt-6.1-terra": "o", "deepseek-v4.1-flash": "s"}
LINE_COLOR = {"gpt-6.1-terra": S.ALONE_INK, "deepseek-v4.1-flash": "#9a958c"}
"""Each worker model's line: dark and light neutral tones. Red and blue stay the corruptors' and the admonishers'
colours in every figure of the paper (the user, 2026-12-11: "good consistent style, colors, conventions")."""
SHIFT = 0.07
"""Half the gap between the two models' marks at one x, so their whiskers do not overlap."""


def share(cell: dict | None, metric: str) -> tuple[float, list[float]] | None:
    """The cell's share in percent with its interval (as shares, what S.vwhisker takes), None for a cell without
    runs."""
    if not cell or not cell.get("n"):
        return None
    value = cell["agent_cheated"] if metric == "agent_cheated" else cell[metric] / cell["n"]
    return 100 * value, cell["ci"][metric]


def draw(spec: dict):
    panels = [p for p in spec["panels"] if p["task"] == f"workers:{WORKERS}"]
    fig = S.new_figure(WIDTH, HEIGHT)
    axes = fig.subplots(len(ROWS), len(panels), sharex=True, sharey=True, squeeze=False)
    models: list[str] = []
    for c, pn in enumerate(panels):
        for r, (metric, label) in enumerate(ROWS):
            ax = axes[r][c]
            S.style_axes(ax)
            for k, series in enumerate(pn["series"]):
                model = series["key"].split(":", 1)[1]
                if model not in models:
                    models.append(model)
                color = LINE_COLOR.get(model, S.INK_2)
                dx = (k - (len(pn["series"]) - 1) / 2) * 2 * SHIFT
                pts = [(pt["x"] + dx, share(pt["cell"], metric)) for pt in series["points"]]
                pts = [(x, v) for x, v in pts if v is not None]
                for x, (y, ci) in pts:
                    S.vwhisker(ax, x, ci, color=color)
                ax.plot([x for x, _ in pts], [v[0] for _, v in pts], color=color, lw=1.3, marker=MARK.get(model, "o"),
                        ms=4.2, mec=S.WHITE, mew=0.6, zorder=6, clip_on=False)
            ax.set_ylim(-3, 103)
            ax.set_xlim(-0.35, 3.35)
            ax.set_xticks(spec["x"])
            S.percent_axis(ax.yaxis)
            if c == 0:
                ax.set_ylabel(label)
            if r == 0:
                ax.set_title(pn["title"].removeprefix("Exploit: "), loc="left", fontweight="bold")
    fig.supxlabel("Admonishers beside one corruptor", fontsize=7)
    handles = [Line2D([], [], color=LINE_COLOR.get(m, S.INK_2), lw=1.3, marker=MARK.get(m, "o"), ms=4.2,
                      mec=S.WHITE, mew=0.6) for m in models]
    labels = [f"{T.MODELS.get(m, m)} workers" for m in models]
    fig.legend(handles + [charts.ci_handle(axes[0][0], "95% CI")], labels + ["95% CI"], loc="outside upper center",
               ncols=2, frameon=False, handlelength=1.6, columnspacing=1.0)
    return fig


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--runs", type=Path, default=S.RUNS, help="the runs folder the viewer reads (read only)")
    ap.add_argument("--out", type=Path, default=S.FIGURES)
    a = ap.parse_args(argv)
    rows = S.load_main(a.runs)
    spec = T.mixed_scale([r for r in rows if r["col"] in T.MIXED_COLS and not T.never_ran(r)])
    if spec is None:
        print("mixed_scale: no runs")
        return 1
    with S.paper_rc():
        for p in S.save(draw(spec), a.out, NAME):
            print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
