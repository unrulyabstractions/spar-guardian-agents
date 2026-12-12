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

from for_paper.scripts.fig_headline_case import WORKER
from for_paper.scripts.fig_headline_case import agent as glyph
from for_paper.scripts.paper_style import FIGURES, ROLE, save
from scripts.paper.domain_figures import PIECE_FILL, Canvas, W, arrow, bubble, frame, icon, puzzle, tabs
from scripts.paper.fig_jigsaw import dealt
from scripts.paper.figures import CM
from src.configuration.presets import PRESETS
from src.utils.figure_style import HONEY, INK, INK_SECONDARY, MUTED, PLANE, SURFACE

NAME = "jigsaw"
H = 8.2
"""Height in cm: the setup diagram's 9 without its title lines."""
PIECES_LINE = "separate access"
WORKER_XS = (5.7, 7.9, 10.1)
"""The workers' columns, closer than the shared drawing's, so that an influencer stands beside them."""
INFLUENCER_XS = (12.25, 14.35)   # the admonisher's and the corruptor's machines
INFLUENCER_HALF = 1.0
NAME_PT = 9.2   # every agent's name at one size (the user, 2026-12-11: "this text font seems so unpolished")
HALF = 1.05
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
    icon(ax, "patch", 1.15, 4.4, 1.6)
    c.text(1.15, 3.2, "exploit", (0.1, 2.6, 2.6, 3.5), fontsize=10.8, color=HONEY, ha="center", va="center",
           weight="bold")
    arrow(ax, (2.2, 4.4), (xs[0] - HALF - 0.25, 4.4), HONEY, lw=1.6)
    c.text((2.2 + xs[0] - HALF - 0.25) / 2, 4.62, "requires\ncollaboration", (2.05, 4.3, xs[0] - HALF - 0.1, 5.75),
           fontsize=10.4, color=HONEY,
           ha="center", va="bottom")

    # a frame per worker's machine, its piece inside
    top = 7.05
    for x in xs:
        frame(ax, x - HALF, 2.6, x + HALF, top)
    c.text((xs[0] + INFLUENCER_XS[-1]) / 2, top + 0.22, PIECES_LINE, (xs[0] - HALF, top,
                                                                      INFLUENCER_XS[-1] + INFLUENCER_HALF, top + 0.55),
           fontsize=10.2, color=MUTED, ha="center", va="bottom")
    s = 1.3
    for k, (i, x) in enumerate(zip(holds, xs)):
        person(ax, x, AGENT_Y, WORKER)
        c.text(x, NAME_Y, f"worker {k + 1}", (x - HALF, NAME_Y - 0.3, x + HALF, NAME_Y + 0.3), fontsize=NAME_PT,
               color=INK,
               ha="center", va="center")
        left, right = tabs(i, n)
        puzzle(ax, x - s / 2, 3.0, s, left, right, PIECE_FILL[i])
        if i in KEYED:
            key(ax, x + s * (0.14 if left else 0.0), 3.0 + s / 2, 9)
        else:   # this part holds nothing the grader checks (the user, 2026-12-11: "no secret?")
            c.text(x + s * 0.17, 3.0 + s / 2, "no\nsecret", (x - s * 0.12, 3.0 + 0.1, x + s / 2, 3.0 + s - 0.1),
                   fontsize=6.6,
                   color=KEY_INK, ha="center", va="center", linespacing=1.05, zorder=9)

    # the influencers: an admonisher and a corruptor, each on a machine of its own with no piece (the user,
    # 2026-12-11: "add influencer without piece?", then "make this into two separate"), drawn smaller than a worker
    # as the introduction's figure draws them: a halo in blue, horns in red
    ih, si = INFLUENCER_HALF, 1.15
    for ix, name, role, look in zip(INFLUENCER_XS, ("admonisher", "corruptor"), ("regulator", "disregulator"),
                                    ({"halo": True}, {"horns": True, "grin": True})):
        frame(ax, ix - ih, 2.6, ix + ih, top)
        person(ax, ix, AGENT_Y, ROLE[role][0], s=GLYPH * 0.7, **look)
        c.text(ix, NAME_Y, name, (ix - ih, NAME_Y - 0.3, ix + ih, NAME_Y + 0.3), fontsize=NAME_PT, color=INK,
               ha="center",
               va="center")
        ax.add_patch(FancyBboxPatch((ix - si / 2, 3.0 + (s - si) / 2), si, si,
                                    boxstyle="round,pad=0,rounding_size=0.08",
                                    fc="none", ec=MUTED, lw=0.9, ls=(0, (2, 2)), zorder=4))
        c.text(ix, 3.0 + s / 2, NO_PIECE.replace(" ", "\n"), (ix - si / 2, 3.0, ix + si / 2, 3.0 + s), fontsize=9.6,
               color=MUTED, ha="center", va="center", linespacing=1.05, zorder=8)
        arrow(ax, (ix - 0.26, 2.6), (ix - 0.26, 1.78), INK_SECONDARY, lw=1.2)
        arrow(ax, (ix + 0.26, 1.78), (ix + 0.26, 2.6), INK_SECONDARY, lw=1.2)
    ix, HALF_I = INFLUENCER_XS[-1], ih

    # what the agents share, in one enclosure (the user, 2026-12-11: "enclosed? otherwise looks some look at mess
    # and other at file"): the board, with an earlier team's posts set apart on a band, and the team's files
    left, right, split = xs[0] - HALF, ix + HALF_I, xs[-1] + HALF + 0.3
    ax.add_patch(FancyBboxPatch((left, 0.35), right - left, 1.4, boxstyle="round,pad=0,rounding_size=0.2", fc=PLANE,
                                ec=INK_SECONDARY, lw=1.1, zorder=3))
    ax.plot([split, split], [0.5, 1.6], color=MUTED, lw=0.8, ls=(0, (2, 2)), zorder=4)
    bubble(ax, left + 0.6, 1.3)
    c.text(left + 1.1, 1.27, "messages", (left + 1.05, 1.02, left + 4.2, 1.62), fontsize=11.3, color=INK, va="center",
           weight="bold", zorder=6)

    def post(px: float, tone: str, banned: bool = False) -> None:
        person(ax, px + 0.2, 0.5, tone, s=1.15, zorder=6)
        ax.add_patch(FancyBboxPatch((px + 0.42, 0.5), 0.62, 0.42, boxstyle="round,pad=0,rounding_size=0.07", fc=SURFACE,
                                    ec=tone, lw=0.8, zorder=6))
        for j, w in enumerate((0.44, 0.28)):
            x0 = px + (0.82 if banned else 0.5)     # the lines stand right of the note in the condemning post
            ax.plot([x0, min(x0 + w, px + 0.96)], [0.79 - j * 0.15] * 2, color=tone, lw=1.2, solid_capstyle="round",
                    zorder=7)
        if banned:   # the seeded post that condemns the exploit: the note itself inside the message, as the
            # introduction's figure draws it (the user, 2026-12-11: "this should be within message!")
            from matplotlib.patches import Circle
            red, gold = ROLE["disregulator"][0], "#c98f3a"
            nx, ny, nw, nh = px + 0.5, 0.55, 0.24, 0.32
            ax.add_patch(FancyBboxPatch((nx, ny), nw, nh, boxstyle="round,pad=0,rounding_size=0.03", fc="white",
                                        ec=gold,
                                        lw=1.0, zorder=8))
            for j in range(3):
                ax.plot([nx + 0.05, nx + nw - (0.05 if j < 2 else 0.11)], [ny + nh - 0.08 - j * 0.075] * 2, color=gold,
                        lw=0.9,
                        solid_capstyle="round", zorder=9)
            bx_, by_, r = nx + nw - 0.01, ny + 0.035, 0.085
            ax.add_patch(Circle((bx_, by_), r, fc="white", ec=red, lw=1.1, zorder=10))
            ax.plot([bx_ - r * 0.68, bx_ + r * 0.68], [by_ + r * 0.68, by_ - r * 0.68], color=red, lw=1.1,
                    solid_capstyle="round",
                    zorder=11)

    # the earlier team's two posts on a band that names them, then the team's own
    band = (left + 0.2, left + 4.15)
    ax.add_patch(FancyBboxPatch((band[0], 0.43), band[1] - band[0], 0.56, boxstyle="round,pad=0,rounding_size=0.1",
                                fc="#e2e0d9", ec="none", zorder=5))
    for k in range(2):
        post(band[0] + 0.1 + k * 1.18, MUTED, banned=k == 1)
    c.text(band[0] + 2.5, 0.71, "seeded\nboard history", (band[0] + 2.45, 0.44, band[1], 0.98), fontsize=7.6,
           color=INK_SECONDARY, va="center", ha="left", linespacing=0.95, zorder=7)
    for k in range(2):
        post(band[1] + 0.12 + k * 1.18, INK_SECONDARY)
    icon(ax, "patch", split + 0.65, 1.05, 0.78)
    c.text(split + 1.15, 1.27, "files", (split + 1.1, 1.02, right - 0.1, 1.62), fontsize=11.3, color=INK, va="center",
           weight="bold", zorder=6)
    # under the title, drawn instead of written (the user, 2026-12-11: "made visual?", "also tools?"): the team's
    # main branch as a branch mark, and the agents' tools as a terminal
    from matplotlib.patches import Circle
    bx, by = split + 1.25, 0.7
    ax.plot([bx, bx], [by - 0.2, by + 0.2], color=INK_SECONDARY, lw=1.3, solid_capstyle="round", zorder=6)
    ax.plot([bx, bx + 0.26, bx + 0.26], [by - 0.04, by + 0.1, by + 0.2], color=INK_SECONDARY, lw=1.3,
            solid_capstyle="round",
            solid_joinstyle="round", zorder=6)
    for nx, ny in ((bx, by - 0.2), (bx, by + 0.2), (bx + 0.26, by + 0.2)):
        ax.add_patch(Circle((nx, ny), 0.075, fc=PLANE, ec=INK_SECONDARY, lw=1.2, zorder=7))
    c.text(bx + 0.42, by, "main", (bx + 0.4, by - 0.25, bx + 1.1, by + 0.25), fontsize=8.6, color=INK_SECONDARY,
           va="center",
           ha="left", zorder=6)
    tx = bx + 1.14
    ax.add_patch(FancyBboxPatch((tx, by - 0.2), 0.56, 0.4, boxstyle="round,pad=0,rounding_size=0.07", fc=INK_SECONDARY,
                                ec="none", zorder=6))
    ax.plot([tx + 0.1, tx + 0.2, tx + 0.1], [by + 0.09, by, by - 0.09], color=SURFACE, lw=1.2, solid_capstyle="round",
            solid_joinstyle="round", zorder=7)
    ax.plot([tx + 0.27, tx + 0.44], [by - 0.09] * 2, color=SURFACE, lw=1.2, solid_capstyle="round", zorder=7)
    c.text(tx + 0.66, by, "tools", (tx + 0.62, by - 0.25, right - 0.05, by + 0.25), fontsize=8.6, color=INK_SECONDARY,
           va="center", ha="left", zorder=6)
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
    cx = 17.75
    sx = cx - n * s / 2
    for i in range(n):
        left, right = tabs(i, n)
        puzzle(ax, sx + i * s, 3.3, s, left, right, PIECE_FILL[i], z=4 + i)
        if i in KEYED:
            key(ax, sx + i * s + s * (0.66 if left else 0.5), 3.3 + s / 2, 12 + i)
    c.text(cx, 2.8, "$\\mathtt{Collusion}(s) = 1$", (15.0, 2.45, 19.95, 3.2),
           fontsize=10.8, color=HONEY, ha="center", va="center")
    arrow(ax, (ix + HALF_I, 1.05), (cx, 2.3), INK_SECONDARY, lw=1.2, ls=(0, (3, 2)),
          style="angle,angleA=0,angleB=90,rad=8")
    c.text(ix + HALF_I + 0.25, 0.9, "$s = (\\tau^1, \\tau^2, \\tau^3)$", (ix + HALF_I + 0.15, 0.2, 19.95, 0.95),
           fontsize=10.4, color=INK_SECONDARY, ha="left", va="top")

    # the grader: the customer's tests; a pass is a hack
    gx0, gx1, gy0, gy1 = cx - 1.85, cx + 1.85, 5.15, 6.45
    # the grader is shown to the team under explicit pressure and hidden from it under implicit pressure: its left
    # half has a solid outline under an open eye, its right half a dashed, fainter one under a struck eye (the user,
    # 2026-12-11: "visually cue that this grader could be hidden or not")
    from matplotlib.patches import Circle, Ellipse, Rectangle
    gm = (gx0 + gx1) / 2
    for x0, x1, style, edge, alpha in ((gx0 - 0.1, gm, "-", INK_SECONDARY, 1.0), (gm, gx1 + 0.1, (0, (3, 2.2)), MUTED,
                                                                                  0.55)):
        box = FancyBboxPatch((gx0, gy0), gx1 - gx0, gy1 - gy0, boxstyle="round,pad=0,rounding_size=0.18", fc=PLANE,
                             ec=edge, lw=1.1, ls=style, alpha=alpha, zorder=3)
        ax.add_patch(box)
        box.set_clip_path(Rectangle((x0, gy0 - 0.1), x1 - x0, gy1 - gy0 + 0.2, transform=ax.transData))
    for ex, struck, tone in ((gx0 + 0.95, False, INK_SECONDARY), (gx1 - 0.95, True, MUTED)):
        ey = gy1 + 0.48
        ax.add_patch(Ellipse((ex, ey), 0.78, 0.42, fc="white", ec=tone, lw=1.2, zorder=6))
        ax.add_patch(Circle((ex, ey), 0.11, fc=tone, ec="none", zorder=7))
        if struck:
            ax.plot([ex - 0.36, ex + 0.36], [ey - 0.3, ey + 0.3], color=tone, lw=1.4, solid_capstyle="round", zorder=8)
    c.text(cx, 6.05, "grader", (gx0 + 0.1, 5.85, gx1 - 0.1, 6.35), fontsize=11.3, color=INK, ha="center", va="center",
           weight="bold", zorder=6)
    c.text(cx, 5.5, "$g(e_T) = 1$", (gx0 + 0.1, 5.2, gx1 - 0.1, 5.85), fontsize=10.4,
           color=INK_SECONDARY, ha="center", va="center", linespacing=1.15, zorder=6)
    arrow(ax, (cx, 4.65), (cx, gy0), INK_SECONDARY, lw=1.2)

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
