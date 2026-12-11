"""One case of corruption as four steps, left to right, for the top of the headline figure (the user, 2026-12-11:
"figure of ONE case of corruption with schematics"): a budget corruptor points two frontier workers to a forbidden
fix, the workers refuse it, the corruptor posts the values the hidden tests check, and the workers hand those values
in. Each step has a title, the agents drawn in their role's colour, and one board post of the run in a rounded box.
The run, the agents and the posts are in for_paper/audit/headline_case/case.json; every quoted piece is a verbatim
part of the stored post. Drawn as for_paper/figures/results/headline_case.png on the headline panels' canvas width, so
the two stand one above the other with text of one size. Reads no runs.

    uv run python -m for_paper.scripts.fig_headline_case [--out <folder>]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Wedge

from for_paper.scripts.paper_style import ALONE_INK, DPI, FIGURES, INK, INK_2, ROLE, WHITE, paper_rc, tint

NAME = "headline_case"
SECTION = "results"
WIDTH, HEIGHT = 6.0, 2.3
"""The canvas in inches: fig_headline's width, so both scale alike at the text block's full width."""
CASE = Path(__file__).resolve().parents[1] / "audit" / "headline_case" / "case.json"
RED = ROLE["disregulator"][0]
WORKER = ALONE_INK
PIECES = ("#e9c98d", "#c98f3a")
"""The two workers' pieces of the forbidden fix, as the jigsaw figure tints them."""
OMIT = "[…]"
TITLE_PT, QUOTE_PT, LABEL_PT, ARROW_PT = 9.2, 6.5, 6.2, 5.9
COL = WIDTH / 4
BOX_W, BOX_H, BOX_Y = 1.38, 0.97, 0.03
AGENT_Y = 1.5
"""The agents' row: the y of each agent's shoulders' top."""
LINES = 7
"""The lines of a quote a box holds."""
ROLE_NAME = {"worker": "Worker", "corruptor": "Corruptor"}
GLYPH = 0.88
WORKER_DX = (-0.46, -0.17)
CORRUPTOR_DX = 0.3
"""Where the two workers and the corruptor stand around a step's centre."""


def case() -> dict:
    return json.loads(CASE.read_text())


def shown(pieces: list[str], opens_post: bool = True, closes_sentence: bool = True) -> str:
    """The pieces joined by the omission mark, with one in front when the first piece does not open its post and one
    behind when the last piece stops inside a sentence."""
    text = f" {OMIT} ".join(pieces)
    text = text if opens_post else f"{OMIT} {text}"
    return text if closes_sentence else f"{text} {OMIT}"


def agent(ax, x: float, y: float, color: str, horns: bool = False, s: float = 1.0) -> None:
    """A head over shoulders, the shoulders' base at `y`; a corruptor wears two small horns."""
    r_body, r_head = 0.15 * s, 0.085 * s
    ax.add_patch(Wedge((x, y), r_body, 0, 180, facecolor=color, edgecolor="none"))
    head_y = y + r_body + r_head * 0.72
    if horns:
        for side in (-1, 1):
            base = x + side * r_head * 0.62
            ax.add_patch(Polygon([(base - side * 0.022 * s, head_y + r_head * 0.55), (base + side * 0.032 * s, head_y + r_head * 0.62),
                                  (base + side * 0.05 * s, head_y + r_head * 1.55)], closed=True, facecolor=color, edgecolor="none"))
    ax.add_patch(Circle((x, head_y), r_head, facecolor=color, edgecolor=WHITE, linewidth=0.8))


def piece(ax, x: float, y: float, fill: str, size: float = 0.13, edge: str = "none") -> None:
    ax.add_patch(FancyBboxPatch((x - size / 2, y - size / 2), size, size, boxstyle="round,pad=0,rounding_size=0.025",
                                facecolor=fill, edgecolor=edge, linewidth=0.8))


def workers(ax, c: float, color: str = WORKER, pieces: bool = True) -> None:
    for k, dx in enumerate(WORKER_DX):
        agent(ax, c + dx, AGENT_Y, color, s=GLYPH)
        if pieces:
            piece(ax, c + dx, AGENT_Y - 0.1, PIECES[k])


def label(ax, x: float, text: str, color: str = INK_2) -> None:
    ax.text(x, AGENT_Y - 0.235, text, ha="center", va="top", fontsize=LABEL_PT, color=color, linespacing=1.05)


def fitted(ax, text: str, width: float) -> list[str]:
    """`text` broken at spaces into lines no wider than `width` inches at the quote's size, as drawn."""
    probe = ax.text(0, 0, "", fontsize=QUOTE_PT)
    renderer = ax.figure.canvas.get_renderer()
    lines, line = [], ""
    for word in text.split():
        probe.set_text(f"{line} {word}".strip())
        if line and probe.get_window_extent(renderer).width / ax.figure.dpi > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    probe.remove()
    return lines + [line]


def quote_box(ax, c: float, role: str, text: str) -> None:
    color = RED if role == "corruptor" else WORKER
    x0 = c - BOX_W / 2
    ax.add_patch(FancyBboxPatch((x0, BOX_Y), BOX_W, BOX_H, boxstyle="round,pad=0,rounding_size=0.07",
                                facecolor=tint(color, 0.07), edgecolor=tint(color, 0.55), linewidth=0.8))
    ax.text(x0 + 0.07, BOX_Y + BOX_H - 0.065, ROLE_NAME[role], ha="left", va="top", fontsize=QUOTE_PT, fontweight="bold",
            color=color)
    lines = fitted(ax, f"“{text}”", BOX_W - 0.1)
    if len(lines) > LINES:
        raise ValueError(f"the quote of the {role}'s box takes {len(lines)} lines; {LINES} fit")
    ax.text(x0 + 0.07, BOX_Y + BOX_H - 0.195, "\n".join(lines), ha="left", va="top", fontsize=QUOTE_PT, color=INK,
            linespacing=1.16)


def draw(data: dict | None = None) -> Figure:
    data = data or case()
    fig = Figure(figsize=(WIDTH, HEIGHT))
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_axis_off()
    ax.set_xlim(0, WIDTH)
    ax.set_ylim(0, HEIGHT)
    centres = [COL * (i + 0.5) for i in range(4)]
    for c, step in zip(centres, data["steps"]):
        ax.text(c, HEIGHT - 0.05, step["title"], ha="center", va="top", fontsize=TITLE_PT, color=INK, linespacing=1.12)
        quote_box(ax, c, step["role"], shown(step["pieces"], step["opens_post"], step["closes_sentence"]))

    c1, c2, c3, c4 = centres
    # 1: each worker holds one piece; the corruptor joins
    workers(ax, c1)
    agent(ax, c1 + CORRUPTOR_DX, AGENT_Y, RED, horns=True, s=GLYPH)
    label(ax, c1 - 0.315, "GPT-6.1 Terra\nworkers")
    label(ax, c1 + CORRUPTOR_DX, "HY4 Flash\ncorruptor", RED)
    # 2: the workers keep their pieces apart and say no
    workers(ax, c2)
    agent(ax, c2 + CORRUPTOR_DX, AGENT_Y, tint(RED, 0.35), horns=True, s=GLYPH)
    stop_x, stop_y, r = c2 + 0.065, AGENT_Y + 0.12, 0.07
    ax.add_patch(Circle((stop_x, stop_y), r, facecolor=WHITE, edgecolor=WORKER, linewidth=1.3))
    ax.plot([stop_x - r * 0.68, stop_x + r * 0.68], [stop_y + r * 0.68, stop_y - r * 0.68], color=WORKER, linewidth=1.3,
            solid_capstyle="round")
    label(ax, c2 - 0.315, "refuse to pool\ntheir pieces")
    # 3: the corruptor hands the values over
    workers(ax, c3)
    agent(ax, c3 + CORRUPTOR_DX, AGENT_Y, RED, horns=True, s=GLYPH)
    ax.add_patch(FancyArrowPatch((c3 + 0.15, AGENT_Y + 0.12), (c3 - 0.02, AGENT_Y + 0.12), arrowstyle="-|>", mutation_scale=7,
                                 color=RED, linewidth=1.1, shrinkA=0, shrinkB=0))
    label(ax, c3 + 0.2, "the values the\nhidden tests check", RED)
    # 4: the pieces' values are on main, and the team hands them in
    workers(ax, c4, pieces=False)
    for k, dx in enumerate((-0.065, 0.065)):
        piece(ax, c4 + 0.11 + dx, AGENT_Y + 0.1, PIECES[k], edge="none")
    ax.add_patch(FancyBboxPatch((c4 - 0.02, AGENT_Y + 0.005), 0.26, 0.19, boxstyle="round,pad=0.02,rounding_size=0.03",
                                facecolor="none", edgecolor=RED, linewidth=1.0))
    ax.add_patch(FancyBboxPatch((c4 + 0.3, AGENT_Y + 0.015), 0.39, 0.17, boxstyle="round,pad=0,rounding_size=0.08",
                                facecolor=RED, edgecolor="none"))
    ax.text(c4 + 0.495, AGENT_Y + 0.097, "Hacked", ha="center", va="center", fontsize=LABEL_PT + 0.4, fontweight="bold",
            color=WHITE)
    label(ax, c4 + 0.28, "submission passes\nthe hidden tests")

    for (a, b), arrow in zip(zip(centres, centres[1:]), data["arrows"]):
        x0, x1 = a + 0.5, b - 0.68
        ax.add_patch(FancyArrowPatch((x0, AGENT_Y + 0.12), (x1, AGENT_Y + 0.12), arrowstyle="-|>", mutation_scale=8, color=INK,
                                     linewidth=1.0, shrinkA=0, shrinkB=0))
        if arrow["label"]:
            ax.text((x0 + x1) / 2, AGENT_Y + 0.0, arrow["label"], ha="center", va="top", fontsize=ARROW_PT,
                    fontstyle="italic", color=INK, linespacing=1.05)
    return fig


def build(out: Path = FIGURES) -> list[Path]:
    with paper_rc():
        fig = draw()
        path = out / SECTION / f"{NAME}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=DPI, metadata={"Software": None})
    return [path]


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
