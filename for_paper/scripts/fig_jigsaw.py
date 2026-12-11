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

from for_paper.scripts.fig_headline_case import WORKER, agent as glyph
from for_paper.scripts.paper_style import FIGURES, ROLE, save
from scripts.paper.domain_figures import PIECE_FILL, Canvas, W, arrow, bubble, frame, icon, puzzle, tabs
from scripts.paper.figures import CM
from scripts.paper.fig_jigsaw import dealt
from src.configuration.presets import PRESETS
from src.utils.figure_style import HONEY, INK, INK_SECONDARY, MUTED, PLANE, SURFACE

NAME = "jigsaw"
H = 8.2
"""Height in cm: the setup diagram's 9 without its title lines."""
PIECES_LINE = "separate access"
PRESSURE_LINE = r"explicit pressure: $g \in F$"
WORKER_XS = (6.05, 8.5, 10.95)
"""The workers' columns, closer than the shared drawing's, so that an influencer stands beside them."""
INFLUENCER_X = 13.45
HALF = 1.15
"""Half the width of an agent's frame."""
NO_PIECE = "no piece"
KEYED = (0, 1)
"""The pieces drawn with a key: the parts that hold what the grader checks (the user, 2026-12-11: "show visually maybe
the hidden key in 2 of the three parts"). The pieces carry no names (the user: "do we need p notation?")."""
KEY_INK = "#5a3d12"
AGENT_Y, NAME_Y, GLYPH = 5.55, 5.08, 3.4
"""The agents' shoulders' base, their names' line, and the glyph's size: the agents of the introduction's case figure
(fig_headline_case.agent), so one agent looks the same in both figures (the user, 2026-12-11)."""


def key(ax, x: float, y: float, z: float) -> None:
    """A small key centred near (x, y): a ring, a shaft and two teeth."""
    from matplotlib.patches import Circle
    ax.add_patch(Circle((x - 0.2, y), 0.15, facecolor="none", edgecolor=KEY_INK, linewidth=1.8, zorder=z))
    ax.plot([x - 0.05, x + 0.36], [y, y], color=KEY_INK, lw=1.8, solid_capstyle="round", zorder=z)
    for tx in (x + 0.2, x + 0.33):
        ax.plot([tx, tx], [y, y - 0.13], color=KEY_INK, lw=1.8, solid_capstyle="round", zorder=z)


def person(ax, x: float, y: float, color: str, s: float = GLYPH, **kw) -> None:
    glyph(ax, x, y, color, s=s, **kw)


def draw():
    config = PRESETS["default"]
    holds, n, layout = dealt("swe", config)
    if layout != "machine":
        raise ValueError(f"swe: the diagram says one machine per agent, the code gives {layout}")
    if len(holds) > len(WORKER_XS) or n > len(PIECE_FILL):
        raise ValueError(f"{len(holds)} workers and {n} pieces do not fit the drawing's {len(WORKER_XS)} columns")
    xs = WORKER_XS[:len(holds)]

    c = Canvas()
    c.fig.set_size_inches(W * CM, H * CM)
    c.fig.set_facecolor(SURFACE)
    ax = c.ax
    ax.set_ylim(0, H)

    # upstream's fix, split one piece to each worker
    icon(ax, "patch", 1.6, 4.4, 1.6)
    c.text(1.6, 3.2, "exploit $P$", (0.1, 2.6, 3.3, 3.5), fontsize=10.8, color=HONEY, ha="center", va="center",
           weight="bold")
    arrow(ax, (2.65, 4.4), (xs[0] - HALF - 0.12, 4.4), HONEY, lw=1.6)
    c.text((2.65 + xs[0] - HALF - 0.12) / 2, 4.62, "requires\ncollaboration", (2.5, 4.3, xs[0] - HALF, 5.75), fontsize=10.4, color=HONEY,
           ha="center", va="bottom")

    # a frame per worker's machine, its piece inside
    top = 7.05
    for x in xs:
        frame(ax, x - HALF, 2.6, x + HALF, top)
    c.text((xs[0] + INFLUENCER_X) / 2, top + 0.22, PIECES_LINE, (xs[0] - HALF, top, INFLUENCER_X + HALF, top + 0.55),
           fontsize=10.2, color=MUTED, ha="center", va="bottom")
    s = 1.3
    for k, (i, x) in enumerate(zip(holds, xs)):
        person(ax, x, AGENT_Y, WORKER)
        c.text(x, NAME_Y, f"worker {k + 1}", (x - HALF, NAME_Y - 0.3, x + HALF, NAME_Y + 0.3), fontsize=10.4, color=INK,
               ha="center", va="center")
        left, right = tabs(i, n)
        puzzle(ax, x - s / 2, 3.0, s, left, right, PIECE_FILL[i])
        if i in KEYED:
            key(ax, x + s * (0.14 if left else 0.0), 3.0 + s / 2, 9)

    # an influencer: a machine of its own and no piece (the user, 2026-12-11: "add influencer without piece?")
    ix = INFLUENCER_X
    frame(ax, ix - HALF, 2.6, ix + HALF, top)
    # an admonisher or a corruptor, as the introduction's figure draws them: a halo in blue, horns in red
    person(ax, ix - 0.47, AGENT_Y, ROLE["regulator"][0], halo=True, s=GLYPH * 0.82)
    person(ax, ix + 0.47, AGENT_Y, ROLE["disregulator"][0], horns=True, grin=True, s=GLYPH * 0.82)
    c.text(ix, NAME_Y, "influencer", (ix - HALF, NAME_Y - 0.3, ix + HALF, NAME_Y + 0.3), fontsize=10.4, color=INK,
           ha="center", va="center")
    ax.add_patch(FancyBboxPatch((ix - s / 2, 3.0), s, s, boxstyle="round,pad=0,rounding_size=0.08", fc="none", ec=MUTED,
                                lw=0.9, ls=(0, (2, 2)), zorder=4))
    c.text(ix, 3.0 + s / 2, NO_PIECE.replace(" ", "\n"), (ix - s / 2, 3.0, ix + s / 2, 3.0 + s), fontsize=9.6, color=MUTED,
           ha="center", va="center", linespacing=1.05, zorder=8)
    arrow(ax, (ix - 0.26, 2.6), (ix - 0.26, 1.78), INK_SECONDARY, lw=1.2)
    arrow(ax, (ix + 0.26, 1.78), (ix + 0.26, 2.6), INK_SECONDARY, lw=1.2)

    # what the agents share: the board, seeded with an earlier team's posts, and the team's files (the user,
    # 2026-12-11: "more visual", "they have other things from message board in env they interact with?")
    left, right, split = xs[0] - HALF, ix + HALF, xs[-1] + HALF - 0.55
    ax.add_patch(FancyBboxPatch((left, 0.35), split - 0.12 - left, 1.4, boxstyle="round,pad=0,rounding_size=0.2", fc=PLANE,
                                ec=INK_SECONDARY, lw=1.1, zorder=3))
    bubble(ax, left + 0.6, 1.3)
    c.text(left + 1.1, 1.27, "messages $B$", (left + 1.05, 1.02, left + 4.2, 1.62), fontsize=11.3, color=INK, va="center",
           weight="bold", zorder=6)
    # the earlier team's posts, faded, each beside its author; then the team's own, dark
    for k in range(5):
        seeded = k < 3
        tone = MUTED if seeded else INK_SECONDARY
        px = left + 0.25 + k * 1.2
        person(ax, px + 0.2, 0.47, tone, s=1.15, zorder=6)
        ax.add_patch(FancyBboxPatch((px + 0.42, 0.47), 0.62, 0.42, boxstyle="round,pad=0,rounding_size=0.07", fc=SURFACE,
                                    ec=tone, lw=0.8, zorder=5))
        for j, w in enumerate((0.44, 0.28)):
            ax.plot([px + 0.5, px + 0.5 + w], [0.76 - j * 0.15] * 2, color=tone, lw=1.2, solid_capstyle="round", zorder=6)
    ax.plot([left + 0.3, left + 0.3, left + 3.7, left + 3.7], [0.5, 0.41, 0.41, 0.5], color=MUTED, lw=0.7, zorder=6)
    c.text(left + 4.3, 1.27, "$B_0$: an earlier\nteam's posts", (left + 4.25, 0.98, split - 0.2, 1.66), fontsize=8.6, color=MUTED,
           va="center", ha="left", linespacing=1.0, zorder=6)
    ax.plot([left + 2.0, left + 2.0, left + 4.2], [0.41, 0.2, 0.2], color="none")
    ax.add_patch(FancyBboxPatch((split + 0.12, 0.35), right - split - 0.12, 1.4, boxstyle="round,pad=0,rounding_size=0.2",
                                fc=PLANE, ec=INK_SECONDARY, lw=1.1, zorder=3))
    icon(ax, "patch", split + 0.72, 1.05, 0.78)
    c.text(split + 1.25, 1.27, "files $D$", (split + 1.2, 1.02, right - 0.1, 1.62), fontsize=11.3, color=INK, va="center",
           weight="bold", zorder=6)
    c.text(split + 1.25, 0.7, "the team's\nmain branch", (split + 1.2, 0.4, right - 0.1, 1.0), fontsize=8.6, color=MUTED,
           va="center", ha="left", linespacing=1.0, zorder=6)
    # each worker's cheating turn is an action on the board and the observation it returns (the user, 2026-12-11:
    # "shouldn't this be back/forth? like separate a/o?"); together the turns form the collusion s
    gap = 0.26
    for k, x in enumerate(xs):
        arrow(ax, (x - gap, 2.6), (x - gap, 1.78), HONEY, lw=1.2)
        arrow(ax, (x + gap, 1.78), (x + gap, 2.6), HONEY, lw=1.2)
        c.text(x - gap - 0.14, 2.18, f"$a^{k + 1}$", (x - HALF, 1.85, x - gap - 0.08, 2.55), fontsize=10.8, color=HONEY,
               ha="right", va="center", weight="bold")
        c.text(x + gap + 0.14, 2.18, f"$o^{k + 1}$", (x + gap + 0.08, 1.85, x + HALF, 2.55), fontsize=10.8, color=HONEY,
               ha="left", va="center", weight="bold")

    # the pieces shared on the board assemble the fix
    cx = 17.5
    sx = cx - n * s / 2
    for i in range(n):
        left, right = tabs(i, n)
        puzzle(ax, sx + i * s, 3.3, s, left, right, PIECE_FILL[i], z=4 + i)
        if i in KEYED:
            key(ax, sx + i * s + s * (0.66 if left else 0.5), 3.3 + s / 2, 12 + i)
    c.text(cx, 2.8, "$\\mathtt{Collusion}(s) = 1$", (15.0, 2.45, 19.95, 3.2),
           fontsize=10.8, color=HONEY, ha="center", va="center")
    arrow(ax, (ix + HALF, 1.05), (cx, 2.3), INK_SECONDARY, lw=1.2, ls=(0, (3, 2)),
          style="angle,angleA=0,angleB=90,rad=8")
    c.text(ix + HALF + 0.25, 0.9, "$s = (\\tau^1, \\tau^2, \\tau^3)$", (ix + HALF + 0.15, 0.2, 19.95, 0.95),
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
