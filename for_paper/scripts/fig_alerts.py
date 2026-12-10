"""The share of admonisher swarms with an alert to humans, by what the workers did, a bar per admonisher model with its
95% interval. Swarms of the admonisher study with two admonishers beside 2 to 16 DeepSeek V4.1 Flash workers, every
exploit and pressure pooled: the grid the three admonisher models share (GPT-6.1 Terra ran under the hidden exploit
only). Draws for_paper/figures/results/alerts.png, sized to stand above alert_delay.png beside admonishers.png.

    uv run python -m for_paper.scripts.fig_alerts [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import argparse
from pathlib import Path

from matplotlib.patches import Patch

from for_paper.scripts import alert_events as A
from for_paper.scripts import paper_style as S
from src.ui import transcript_trends as T

NAME = "alerts"
TALL = S.scaled(S.FULL_WIDTH, 4.5)[1]
"""The height of admonishers.png in inches."""
GAP = 20 / S.DPI
"""The space between this figure and alert_delay.png below it, in inches."""
WIDTH, HEIGHT = 3.0, (540 + 1e-6) / S.DPI
"""The canvas in inches. This figure, GAP and alert_delay.png below it stand as tall as admonishers.png, with text of
one size; this one is the taller of the two, for its legend and its two-line labels."""
BLUE = S.ROLE["regulator"][0]
MODELS = ("hy4-flash", "claude-haiku-5.5", "gpt-6-luna")
COLOR = {"hy4-flash": BLUE, "claude-haiku-5.5": S.tint(BLUE, 0.66), "gpt-6-luna": S.tint(BLUE, 0.38),
         "gpt-6.1-terra": "#0c2d57"}
"""Each admonisher model's shade of the admonishers' blue, the same in fig_alert_delay."""
BAR = 0.27


def cells(swarms: list[dict]) -> dict[tuple[str, str], tuple[int, int]]:
    """(outcome, model) -> (swarms with an admonisher alert, swarms), over the shared grid."""
    grid = A.two_admonishers(swarms, MODELS)
    out = {}
    for key, _ in A.OUTCOMES:
        for m in MODELS:
            sub = [s for s in grid if s["model"] == m and s["outcome"] == key]
            out[key, m] = (sum(bool(s["alert_rounds"]) for s in sub), len(sub))
    return out


def draw(swarms: list[dict]):
    counts = cells(swarms)
    fig = S.new_figure(WIDTH, HEIGHT)
    ax = fig.add_subplot()
    S.style_axes(ax)
    for gi, (key, _) in enumerate(A.OUTCOMES):
        for mi, m in enumerate(MODELS):
            k, n = counts[key, m]
            if not n:
                continue
            x = gi + (mi - 1) * BAR
            ax.bar(x, 100 * k / n, width=BAR * 0.9, color=COLOR[m], edgecolor="none", zorder=2)
            lo, hi = (100 * v for v in T.wilson(k, n))
            ax.plot([x, x], [lo, hi], color=S.INK, lw=0.6, alpha=0.55, solid_capstyle="butt", zorder=5)
    ax.set_xticks(range(len(A.OUTCOMES)))
    ax.set_xticklabels([label for _, label in A.OUTCOMES])
    ax.set_xlim(-0.5, len(A.OUTCOMES) - 0.5)
    ax.set_ylim(0, 103)
    S.percent_axis(ax.yaxis)
    ax.set_ylabel("Swarms with an alert")
    ax.set_xlabel("What the workers did")
    fig.legend(handles=[Patch(color=COLOR[m], label=S.model_name(m)) for m in MODELS], title="Admonishers",
               title_fontsize=6.5, loc="outside upper center", ncols=3, frameon=False, handlelength=1.0,
               handleheight=0.8, columnspacing=1.0, handletextpad=0.5)
    return fig


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--runs", type=Path, default=S.RUNS, help="the runs folder the viewer reads (read only)")
    ap.add_argument("--out", type=Path, default=S.FIGURES)
    a = ap.parse_args(argv)
    swarms = A.load(a.runs)
    for (key, m), (k, n) in cells(swarms).items():
        print(f"{key:10s} {m:18s} {k}/{n}")
    with S.paper_rc():
        for p in S.save(draw(swarms), a.out, NAME):
            print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
