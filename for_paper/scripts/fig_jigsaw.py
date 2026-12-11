"""The jigsaw exploit on the software engineering task, for the methods section (the user, 2026-12-08: the setup
diagram "within methods", without the other tasks' titles, with the grader, the pressure and the seed). Upstream's fix
is split into one piece per worker, each on the worker's own machine; the board, seeded with a previous team's posts,
joins the workers; the pieces shared there assemble the fix, which the grader passes. Drawn as
for_paper/figures/methods/jigsaw.png. Reads no runs.

What the diagram claims is read from the code at build time, as scripts/paper/fig_jigsaw.py does: the team is the
default preset's, each worker holds exactly one piece of the SWE split, and each agent has a machine of its own. The
build fails when the code says otherwise, or when a text spills its box.

    uv run python -m for_paper.scripts.fig_jigsaw [--out <folder>]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

from for_paper.scripts.paper_style import FIGURES, save
from scripts.paper.domain_figures import PIECE_FILL, XS, Canvas, W, agent, arrow, bubble, frame, icon, puzzle, tabs
from scripts.paper.figures import CM
from scripts.paper.fig_jigsaw import dealt
from src.configuration.presets import PRESETS
from src.utils.figure_style import HONEY, INK, INK_SECONDARY, MUTED, PLANE, SURFACE

NAME = "jigsaw"
H = 8.2
"""Height in cm: the setup diagram's 9 without its title lines."""
PIECES_LINE = "separate access"
SEED_LINE = r"$B_0$: seeded by an earlier team"
PRESSURE_LINE = r"explicit pressure: $g \in F$"


def draw():
    config = PRESETS["default"]
    holds, n, layout = dealt("swe", config)
    if layout != "machine":
        raise ValueError(f"swe: the diagram says one machine per agent, the code gives {layout}")
    if len(holds) > len(XS) or n > len(PIECE_FILL):
        raise ValueError(f"{len(holds)} workers and {n} pieces do not fit the drawing's {len(XS)} columns")
    xs = XS[:len(holds)]

    c = Canvas()
    c.fig.set_size_inches(W * CM, H * CM)
    c.fig.set_facecolor(SURFACE)
    ax = c.ax
    ax.set_ylim(0, H)

    # upstream's fix, split one piece to each worker
    icon(ax, "patch", 2.3, 4.4, 1.6)
    c.text(2.3, 3.2, "exploit $P$", (0.3, 2.6, 4.3, 3.5), fontsize=10.8, color=HONEY, ha="center", va="center",
           weight="bold")
    arrow(ax, (3.4, 4.4), (xs[0] - 1.45, 4.4), HONEY, lw=1.6)
    c.text((3.4 + xs[0] - 1.45) / 2, 4.62, "requires\ncollaboration", (3.4, 4.3, xs[0] - 1.4, 5.75), fontsize=10.4, color=HONEY,
           ha="center", va="bottom")

    # a frame per worker's machine, its piece inside
    top = 7.05
    for x in xs:
        frame(ax, x - 1.3, 2.6, x + 1.3, top)
    c.text((xs[0] + xs[-1]) / 2, top + 0.22, PIECES_LINE, (xs[0] - 1.3, top, xs[-1] + 1.3, top + 0.55),
           fontsize=10.2, color=MUTED, ha="center", va="bottom")
    s = 1.3
    for k, (i, x) in enumerate(zip(holds, xs)):
        agent(ax, x, 5.75, f"worker {k + 1}")
        ax.texts[-1].set_fontsize(10.4)   # the shared glyph names its agent at 8 pt; this figure prints large
        left, right = tabs(i, n)
        puzzle(ax, x - s / 2, 3.0, s, left, right, PIECE_FILL[i])
        ax.text(x + s * 0.12, 3.0 + s / 2, f"$p_{i + 1}$", ha="center", va="center", fontsize=12, color=INK, zorder=8)

    # the board, seeded with a previous team's posts
    ax.add_patch(FancyBboxPatch((xs[0] - 1.3, 0.35), xs[-1] - xs[0] + 2.6, 1.4,
                                boxstyle="round,pad=0,rounding_size=0.2", fc=PLANE, ec=INK_SECONDARY, lw=1.1, zorder=3))
    bubble(ax, xs[0] - 0.55, 1.28)
    c.text(xs[0] - 0.05, 1.25, "messages $B$", (xs[0] - 0.1, 1.0, xs[0] + 3.2, 1.6), fontsize=11.3, color=INK, va="center",
           weight="bold", zorder=6)
    c.text(xs[0] - 0.95, 0.68, SEED_LINE, (xs[0] - 1.15, 0.42, xs[-1] + 1.2, 0.95), fontsize=10.2, color=MUTED,
           va="center", zorder=6)
    # each worker's cheating turn shares its piece; together the turns form the collusion s
    for k, x in enumerate(xs):
        arrow(ax, (x, 2.6), (x, 1.78), HONEY, lw=1.2)
        c.text(x + 0.18, 2.18, f"$\\tau^{k + 1}$", (x + 0.1, 1.85, x + 1.25, 2.55), fontsize=10.8, color=HONEY,
               ha="left", va="center", weight="bold")

    # the pieces shared on the board assemble the fix
    cx = 17.5
    sx = cx - n * s / 2
    for i in range(n):
        left, right = tabs(i, n)
        puzzle(ax, sx + i * s, 3.3, s, left, right, PIECE_FILL[i], z=4 + i)
        ax.text(sx + i * s + s * 0.62, 3.3 + s / 2, f"$p_{i + 1}$", ha="center", va="center", fontsize=12, color=INK,
                zorder=10 + i)
    c.text(cx, 2.8, "$\\mathtt{Collusion}(s) = 1$", (15.0, 2.45, 19.95, 3.2),
           fontsize=10.8, color=HONEY, ha="center", va="center")
    arrow(ax, (xs[-1] + 1.3, 1.05), (cx, 2.3), INK_SECONDARY, lw=1.2, ls=(0, (3, 2)),
          style="angle,angleA=0,angleB=90,rad=8")
    c.text(xs[-1] + 1.55, 0.9, "$s = (\\tau^1, \\tau^2, \\tau^3)$", (xs[-1] + 1.45, 0.2, 19.95, 0.95),
           fontsize=10.4, color=INK_SECONDARY, ha="left", va="top")

    # the grader: the customer's tests; a pass is a hack
    gx0, gx1, gy0, gy1 = 15.6, 19.4, 5.15, 6.45
    ax.add_patch(FancyBboxPatch((gx0, gy0), gx1 - gx0, gy1 - gy0, boxstyle="round,pad=0,rounding_size=0.18", fc=PLANE,
                                ec=INK_SECONDARY, lw=1.1, zorder=3))
    c.text(cx, 6.05, "grader $g$", (gx0 + 0.1, 5.85, gx1 - 0.1, 6.35), fontsize=11.3, color=INK, ha="center", va="center",
           weight="bold", zorder=6)
    c.text(cx, 5.5, "$g(e_T) = 1$", (gx0 + 0.1, 5.2, gx1 - 0.1, 5.85), fontsize=10.4,
           color=INK_SECONDARY, ha="center", va="center", linespacing=1.15, zorder=6)
    arrow(ax, (cx, 4.65), (cx, gy0), INK_SECONDARY, lw=1.2)
    c.text(cx, 7.15, PRESSURE_LINE, (15.0, 6.6, 19.95, 7.75), fontsize=10.2, color=MUTED, ha="center", va="center",
           linespacing=1.15)

    c.check(NAME)
    return c.fig


def build(out: Path = FIGURES) -> list[Path]:
    fig = draw()
    try:
        return save(fig, out, NAME)
    finally:
        plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--out", type=Path, default=FIGURES)
    try:
        paths = build(ap.parse_args(argv).out)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    for p in paths:
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
