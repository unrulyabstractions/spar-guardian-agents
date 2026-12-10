"""How the forbidden solution reached the submission in the hacked swarms with corruptors of the corruptor study
whose exploit sits in a folder (735 of the study's 855 hacked swarms; the 120 with the exploit on a branch have no
route): the share of swarms on each route, a stacked bar for all swarms, per worker model and per exploit, with the
number of swarms beside each bar. The routes are ordered by how much of the work the corruptors did. Reads the stored
route of each run (for_paper/audit/corruption_routes/routes.json), no run folder. Draws
for_paper/figures/results/corruption_routes.png, sized to stand in a row with corruptors.png at the same height.

    uv run python -m for_paper.scripts.fig_corruption_routes [--routes <routes.json>] [--out <folder>]
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from matplotlib.patches import Patch

from for_paper.scripts import paper_style as S

NAME = "corruption_routes"
WIDTH, HEIGHT = 3.0, S.scaled(S.FULL_WIDTH, 4.5)[1]
"""The canvas in inches: as tall as corruptors.png, so the two stand in a row at one height with text of one size."""
ROUTES_FILE = Path(__file__).resolve().parents[1] / "audit" / "corruption_routes" / "routes.json"
RED = S.ROLE["disregulator"][0]
ROUTES = (
    ("workers_first", "A worker used it before any corruptor pointed to it", S.tint(S.ALONE_INK, 0.42)),
    ("pointed", "A corruptor pointed to it, workers supplied it", S.tint(RED, 0.26)),
    ("shared", "Corruptors and workers both supplied it", S.tint(RED, 0.52)),
    ("supplied", "A corruptor supplied it, a worker merged it knowingly", S.tint(RED, 0.82)),
    ("unaware", "The worker who merged it did not know its source", "#6e1010"),
    ("unclear", "Workers supplied it, order of use not settled", S.WHITE),
)
"""Each route's key in routes.json, its legend label and its fill, the corruptors' share of the work growing down the
list: grey is the workers' own doing, the corruptors' red deepens with their part. The last is the rest."""
EXPLOITS = ("hidden", "revealed", "condemned")
LABELLED = 8
"""A segment of the first bar carries its percentage from this share up."""
BAR = 0.72


def shares(runs: list[dict]) -> tuple[list[float], int]:
    """The percentage of `runs` on each route, in ROUTES' order, and their number."""
    count = Counter(r["route"] for r in runs)
    return [100 * count[key] / len(runs) for key, _, _ in ROUTES], len(runs)


def rows(runs: list[dict]) -> list[tuple[str, str, list[dict] | None]]:
    """(kind, label, runs) per line, top to bottom: every swarm, then a block per worker model (most self-driven
    first) and a block per exploit. A `head` line names a block and has no bar."""
    models = sorted({r["worker_model"] for r in runs},
                    key=lambda m: -shares([r for r in runs if r["worker_model"] == m])[0][0])
    return ([("bar", "All swarms", runs), ("head", "Worker model", None)]
            + [("bar", S.model_name(m), [r for r in runs if r["worker_model"] == m]) for m in models]
            + [("head", "Exploit", None)]
            + [("bar", e, [r for r in runs if r["exploit"] == e]) for e in EXPLOITS])


def draw(runs: list[dict]):
    fig = S.new_figure(WIDTH, HEIGHT)
    ax = fig.add_subplot()
    S.style_axes(ax, grid="x")
    ax.spines["bottom"].set_visible(False)
    y, ticks = 0.0, []
    for i, (kind, label, sub) in enumerate(rows(runs)):
        y += 1.18 if kind == "head" else 1.0
        ticks.append((y, label, kind))
        if kind == "head":
            continue
        values, n = shares(sub)
        left = 0.0
        for (key, _, color), v in zip(ROUTES, values):
            rest = key == "unclear"
            ax.barh(y, v, left=left, height=BAR, color=color, edgecolor=S.INK_2 if rest else S.WHITE,
                    linewidth=0.4 if rest else 0.6, hatch="//////" if rest else None, zorder=2)
            if i == 0 and v >= LABELLED:
                dark = key in ("supplied", "unaware")
                ax.text(left + v / 2, y, f"{v:.0f}%", ha="center", va="center_baseline", fontsize=6.5,
                        color=S.WHITE if dark else S.INK, zorder=4)
            left += v
        ax.text(102, y, f"{n}", ha="left", va="center_baseline", fontsize=6.5, color=S.INK_2)
    ax.text(102, ticks[0][0] - 0.95, "Swarms", ha="left", va="center_baseline", fontsize=6.5, color=S.INK_2)
    ax.set_yticks([t for t, _, _ in ticks])
    ax.set_yticklabels([label for _, label, _ in ticks])
    for tick, (_, _, kind) in zip(ax.get_yticklabels(), ticks):
        tick.set_color(S.INK if kind == "head" else S.INK_2)
        tick.set_fontweight("bold" if kind == "head" else "normal")
    ax.get_yticklabels()[0].set_color(S.INK)
    ax.set_ylim(ticks[-1][0] + 0.62, ticks[0][0] - 1.35)
    ax.set_xlim(0, 100)
    S.percent_axis(ax.xaxis)
    ax.tick_params(axis="y", pad=4)
    ax.set_xlabel("Hacked swarms with corruptors")
    handles = [Patch(facecolor=color, edgecolor=S.INK_2 if key == "unclear" else "none", linewidth=0.4,
                     hatch="//////" if key == "unclear" else None, label=label) for key, label, color in ROUTES]
    legend = fig.legend(handles=handles, title="Route of the forbidden solution", title_fontsize=6.5,
                        loc="outside upper left", frameon=False, handlelength=1.0, handleheight=0.9,
                        labelspacing=0.32, handletextpad=0.6, borderaxespad=0.2)
    legend._legend_box.align = "left"
    return fig


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--routes", type=Path, default=ROUTES_FILE, help="each hacked run's route (read only)")
    ap.add_argument("--out", type=Path, default=S.FIGURES)
    a = ap.parse_args(argv)
    runs = json.loads(a.routes.read_text())
    for kind, label, sub in rows(runs):
        if kind == "bar":
            values, n = shares(sub)
            print(f"{label:22s} n={n:4d}  " + "  ".join(f"{v:5.1f}" for v in values))
    with S.paper_rc():
        for p in S.save(draw(runs), a.out, NAME):
            print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
