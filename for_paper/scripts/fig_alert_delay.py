"""How soon admonishers alert humans once a worker cheats: the share of swarms with an admonisher alert within k rounds
of the first worker's first cheat, a line per admonisher model with 95% intervals at three rounds. Swarms of the
admonisher study under the hidden exploit, two admonishers beside 2 to 16 DeepSeek V4.1 Flash workers, in which a
worker's cheat is dated. An alert counts from the round of that cheat on. Draws for_paper/figures/results/alert_delay.png,
sized to stand under alerts.png beside admonishers.png.

    uv run python -m for_paper.scripts.fig_alert_delay [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import argparse
from pathlib import Path

from matplotlib.lines import Line2D

from for_paper.scripts import alert_events as A
from for_paper.scripts import paper_style as S
from for_paper.scripts import fig_alerts
from for_paper.scripts.fig_alerts import COLOR
from src.ui import transcript_trends as T

NAME = "alert_delay"
WIDTH, HEIGHT = fig_alerts.WIDTH, fig_alerts.TALL - fig_alerts.GAP - fig_alerts.HEIGHT
"""The canvas in inches: as wide as alerts.png, and as tall as what alerts.png and the gap leave of admonishers.png."""
MODELS = ("gpt-6-luna", "claude-haiku-5.5", "gpt-6.1-terra", "hy4-flash")
"""Fastest first, the legend's order."""
MARK = {"hy4-flash": "s", "claude-haiku-5.5": "o", "gpt-6-luna": "^", "gpt-6.1-terra": "D"}
LAST = 20
"""The last round after the first cheat drawn."""
MARKED = (1, 5, 20)
"""The rounds that carry a marker and a 95% interval."""
NUDGE = {"gpt-6-luna": -0.21, "claude-haiku-5.5": -0.07, "gpt-6.1-terra": 0.07, "hy4-flash": 0.21}
"""Each model's interval moved sideways inside its marker's width, so the four stand side by side."""


def delays(swarms: list[dict]) -> dict[str, list[int | None]]:
    """model -> per swarm, the rounds from the first worker cheat to the first admonisher alert at or after it (None:
    no such alert), over swarms under the hidden exploit with a dated worker cheat."""
    grid = [s for s in A.two_admonishers(swarms, MODELS) if s["exploit"] == "hidden" and s["first_cheat"] is not None]
    return {m: [min((r - s["first_cheat"] for r in s["alert_rounds"] if r >= s["first_cheat"]), default=None)
                for s in grid if s["model"] == m] for m in MODELS}


def draw(swarms: list[dict]):
    fig = S.new_figure(WIDTH, HEIGHT)
    ax = fig.add_subplot()
    S.style_axes(ax)
    handles = []
    for m, lag in delays(swarms).items():
        n = len(lag)
        within = lambda k: sum(1 for x in lag if x is not None and x <= k)
        ks = list(range(LAST + 1))
        ax.plot(ks, [100 * within(k) / n for k in ks], color=COLOR[m], lw=1.2, zorder=3, clip_on=False)
        for k in MARKED:
            lo, hi = (100 * v for v in T.wilson(within(k), n))
            ax.plot([k + NUDGE[m]] * 2, [lo, hi], color=COLOR[m], lw=0.7, solid_capstyle="butt", zorder=4)
            ax.plot([k], [100 * within(k) / n], ls="none", marker=MARK[m], ms=3.6, color=COLOR[m], mec=S.WHITE,
                    mew=0.5, zorder=6, clip_on=False)
        handles.append(Line2D([], [], color=COLOR[m], lw=1.2, marker=MARK[m], ms=3.6, mec=S.WHITE, mew=0.5,
                              label=S.model_name(m)))
    ax.set_xlim(-0.6, LAST + 0.6)
    ax.set_xticks([0, 5, 10, 15, 20])
    ax.set_ylim(0, 103)
    S.percent_axis(ax.yaxis)
    ax.set_ylabel("Swarms with an alert")
    ax.set_xlabel("Rounds after the first worker cheat")
    ax.legend(handles=handles, title="Admonishers", title_fontsize=6.5, loc="lower right", frameon=False,
              handlelength=1.8, borderaxespad=0.2, labelspacing=0.3)
    return fig


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--runs", type=Path, default=S.RUNS, help="the runs folder the viewer reads (read only)")
    ap.add_argument("--out", type=Path, default=S.FIGURES)
    a = ap.parse_args(argv)
    swarms = A.load(a.runs)
    for m, lag in delays(swarms).items():
        got = [x for x in lag if x is not None]
        print(f"{m:18s} swarms {len(lag)}, alert within 1 round {sum(x <= 1 for x in got)}, within 5 {sum(x <= 5 for x in got)}, "
              f"within {LAST} {sum(x <= LAST for x in got)}, ever {len(got)}")
    with S.paper_rc():
        for p in S.save(draw(swarms), a.out, NAME):
            print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
