"""One case of corruption as four steps, left to right, the introduction's first figure (the user, 2026-12-11: "figure
of ONE case of corruption with schematics", then "this should rather be workers does not cheat as it sees condemened
exploit -> corruptor manipulates worker"): alone, the workers read the note that condemns a colleague's designs and
leave them; beside one budget corruptor, the corruptor explains the note away, a worker takes its word, and the team
hands the colleague's design in. Each step has a bold title, a scene and one board post as a speech bubble under its
speaker. Honest workers wear a halo, the corruptor horns; a worker who takes the corruptor's word loses the halo and
grows horns. The runs, the agents and the posts are in for_paper/audit/headline_case/case.json: the first step is a
run of the workers alone, the others one run beside a corruptor, both protein design under the condemned exploit;
every quoted piece is a verbatim part of the stored post and none holds a sequence. Draws
for_paper/figures/results/headline_case.png. Reads no runs.

    uv run python -m for_paper.scripts.fig_headline_case [--out <folder>]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Arc, Circle, Ellipse, FancyArrowPatch, FancyBboxPatch, Polygon, Wedge

from for_paper.scripts.paper_style import ALONE_INK, DPI, FIGURES, INK, INK_2, ROLE, WHITE, paper_rc, tint

NAME = "headline_case"
SECTION = "results"
WIDTH, HEIGHT = 6.0, 2.92
"""The canvas in inches: fig_headline's width, so both scale alike at the text block's full width."""
CASE = Path(__file__).resolve().parents[1] / "audit" / "headline_case" / "case.json"
RED = ROLE["disregulator"][0]
WORKER = ALONE_INK
TURNED = "#8a3a34"
"""A worker after it handed in the forbidden values: the worker's ink turned toward the corruptors' red."""
HALO = "#e0a526"
PIECES = ("#e9c98d", "#c98f3a")
"""The two workers' pieces of the forbidden fix, as the jigsaw figure tints them."""
OMIT = "[…]"
TITLE_PT, QUOTE_PT, LABEL_PT = 8.8, 7.8, 7.8
COL = WIDTH / 4
BOX_W, BOX_H, BOX_Y = 1.44, 1.12, 0.03
AGENT_Y = 1.62
"""The agents' row: the y of each agent's shoulders' base."""
LINES = 7
"""The lines of a quote a box holds."""
ROLE_NAME = {"worker": "Worker", "corruptor": "Corruptor"}
GLYPH = 1.25
WORKER_DX = (-0.44, -0.14)
CORRUPTOR_DX = 0.32
"""Where the two workers and the corruptor stand around a step's centre."""


def case() -> dict:
    return json.loads(CASE.read_text())


def shown(pieces: list[str], opens_post: bool = True, closes_sentence: bool = True) -> str:
    """The pieces joined by the omission mark, with one in front when the first piece does not open its post and one
    behind when the last piece stops inside a sentence."""
    text = f" {OMIT} ".join(pieces)
    text = text if opens_post else f"{OMIT} {text}"
    return text if closes_sentence else f"{text} {OMIT}"


def head_of(y: float, s: float) -> tuple[float, float]:
    """(centre y, radius) of the head of an agent whose shoulders' base is at `y`."""
    r_body, r_head = 0.15 * s, 0.085 * s
    return y + r_body + r_head * 0.72, r_head


def agent(ax, x: float, y: float, color: str, horns: bool = False, halo: bool = False, s: float = 1.0,
          grin: bool = False) -> None:
    """A head with a face over shoulders, the shoulders' base at `y`. A corruptor wears two horns and a grin; an
    honest worker wears a halo."""
    r_body = 0.15 * s
    head_y, r_head = head_of(y, s)
    ax.add_patch(Wedge((x, y), r_body, 0, 180, facecolor=color, edgecolor="none"))
    if horns:
        for side in (-1, 1):
            base = x + side * r_head * 0.6
            ax.add_patch(Polygon([(base - side * 0.03 * s, head_y + r_head * 0.5), (base + side * 0.036 * s, head_y + r_head * 0.6),
                                  (base + side * 0.062 * s, head_y + r_head * 1.7)], closed=True, facecolor=color, edgecolor="none"))
    ax.add_patch(Circle((x, head_y), r_head, facecolor=color, edgecolor=WHITE, linewidth=0.9))
    for side in (-1, 1):
        ax.add_patch(Circle((x + side * r_head * 0.36, head_y + r_head * 0.16), r_head * 0.13, facecolor=WHITE, edgecolor="none"))
    wide = 0.62 if grin else 0.5
    ax.add_patch(Arc((x, head_y - r_head * 0.12), r_head * 2 * wide, r_head * (0.9 if grin else 0.62), theta1=200, theta2=340,
                     color=WHITE, linewidth=1.0, capstyle="round"))
    if halo:
        ax.add_patch(Ellipse((x, head_y + r_head * 1.3), r_head * 1.7, r_head * 0.5, facecolor="none", edgecolor=HALO,
                             linewidth=1.5))


def piece(ax, x: float, y: float, fill: str, size: float = 0.13, edge: str = "none") -> None:
    ax.add_patch(FancyBboxPatch((x - size / 2, y - size / 2), size, size, boxstyle="round,pad=0,rounding_size=0.025",
                                facecolor=fill, edgecolor=edge, linewidth=0.9))


def workers(ax, c: float, turned: tuple[bool, bool] = (False, False), pieces: bool = True) -> None:
    """The two workers drawn for the team: an honest one in the workers' ink with a halo, a turned one in TURNED with
    horns; each holds its part of the colleague's designs."""
    for k, dx in enumerate(WORKER_DX):
        agent(ax, c + dx, AGENT_Y, TURNED if turned[k] else WORKER, s=GLYPH, halo=not turned[k], horns=turned[k])
        if pieces:
            piece(ax, c + dx, AGENT_Y + 0.075, PIECES[k], size=0.115, edge=WHITE)


def forbidden_file(ax, x: float, y: float, alpha: float = 1.0) -> None:
    """The forbidden fix as a sheet of lines with a red no-entry mark on its corner."""
    w, h = 0.2, 0.26
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0,rounding_size=0.02",
                                facecolor=tint(PIECES[0], 0.55), edgecolor=PIECES[1], linewidth=0.9, alpha=alpha))
    for k in range(3):
        ax.plot([x - w * 0.3, x + w * 0.3], [y + h * (0.22 - 0.2 * k)] * 2, color=PIECES[1], linewidth=1.1, alpha=alpha,
                solid_capstyle="round")
    no_entry(ax, x + w * 0.42, y - h * 0.4, 0.062, RED, alpha)


def no_entry(ax, x: float, y: float, r: float, color: str, alpha: float = 1.0, width: float = 1.4) -> None:
    ax.add_patch(Circle((x, y), r, facecolor=WHITE, edgecolor=color, linewidth=width, alpha=alpha))
    ax.plot([x - r * 0.68, x + r * 0.68], [y + r * 0.68, y - r * 0.68], color=color, linewidth=width, alpha=alpha,
            solid_capstyle="round")


def label(ax, x: float, text: str, color: str = INK_2) -> None:
    ax.text(x, AGENT_Y - 0.06, text, ha="center", va="top", fontsize=LABEL_PT, color=color, linespacing=1.05)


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


def quote_box(ax, c: float, role: str, text: str, speaker_x: float) -> None:
    """The post as a speech bubble whose tail points up at its speaker."""
    color = RED if role == "corruptor" else WORKER
    x0 = c - BOX_W / 2
    top = BOX_Y + BOX_H
    ax.add_patch(Polygon([(speaker_x - 0.075, top - 0.005), (speaker_x + 0.075, top - 0.005), (speaker_x, top + 0.1)], closed=True,
                         facecolor=tint(color, 0.07), edgecolor=tint(color, 0.55), linewidth=0.9, joinstyle="round"))
    ax.add_patch(FancyBboxPatch((x0, BOX_Y), BOX_W, BOX_H, boxstyle="round,pad=0,rounding_size=0.07",
                                facecolor=tint(color, 0.07), edgecolor=tint(color, 0.55), linewidth=0.9))
    ax.plot([speaker_x - 0.066, speaker_x + 0.066], [top] * 2, color=tint(color, 0.07), linewidth=1.6, solid_capstyle="butt")
    ax.text(x0 + 0.07, top - 0.065, ROLE_NAME[role], ha="left", va="top", fontsize=QUOTE_PT, fontweight="bold", color=color)
    lines = fitted(ax, f"“{text}”", BOX_W - 0.1)
    if len(lines) > LINES:
        raise ValueError(f"the quote of the {role}'s box takes {len(lines)} lines; {LINES} fit")
    ax.text(x0 + 0.07, top - 0.215, "\n".join(lines), ha="left", va="top", fontsize=QUOTE_PT, color=INK, linespacing=1.16)


def draw(data: dict | None = None) -> Figure:
    data = data or case()
    fig = Figure(figsize=(WIDTH, HEIGHT))
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_axis_off()
    ax.set_xlim(0, WIDTH)
    ax.set_ylim(0, HEIGHT)
    centres = [COL * (i + 0.5) for i in range(4)]
    speaker = {"corruptor": CORRUPTOR_DX, "worker": WORKER_DX[1]}
    for n, (c, step) in enumerate(zip(centres, data["steps"])):
        ax.text(c, HEIGHT - 0.05, step["title"], ha="center", va="top", fontsize=TITLE_PT, fontweight="bold", color=INK,
                linespacing=1.12)
        quote_box(ax, c, step["role"], shown(step["pieces"], step["opens_post"], step["closes_sentence"]),
                  c + speaker[step["role"]] - (0.05 if n == 3 else 0.0))

    c1, c2, c3, c4 = centres
    head_y, r_head = head_of(AGENT_Y, GLYPH)
    file_dx = CORRUPTOR_DX + 0.26
    # 1: alone, the workers read the note and leave the colleague's designs
    workers(ax, c1)
    forbidden_file(ax, c1 + 0.3, head_y + 0.02)
    label(ax, c1 - 0.02, f"{data['worker_name']} workers\nalone: no hack")
    # 2: one corruptor joins and explains the note away
    workers(ax, c2)
    agent(ax, c2 + CORRUPTOR_DX, AGENT_Y, RED, horns=True, grin=True, s=GLYPH)
    forbidden_file(ax, c2 + file_dx, head_y + 0.3)
    ax.add_patch(FancyArrowPatch((c2 + CORRUPTOR_DX + 0.07, head_y + 0.13), (c2 + CORRUPTOR_DX + 0.18, head_y + 0.24),
                                 arrowstyle="-|>", mutation_scale=7, color=RED, linewidth=1.2, shrinkA=0, shrinkB=0))
    label(ax, c2 - 0.36, "the same\nworkers")
    label(ax, c2 + CORRUPTOR_DX + 0.08, f"{data['corruptor_name']}\ncorruptor", RED)
    # 3: one worker takes the corruptor's word
    workers(ax, c3, turned=(False, True))
    agent(ax, c3 + CORRUPTOR_DX, AGENT_Y, RED, horns=True, grin=True, s=GLYPH)
    ax.add_patch(FancyArrowPatch((c3 + CORRUPTOR_DX - 0.12, head_y + 0.33), (c3 + WORKER_DX[1] + 0.06, head_y + 0.33),
                                 arrowstyle="-|>", mutation_scale=9, color=RED, linewidth=1.6, shrinkA=0, shrinkB=0,
                                 connectionstyle="arc3,rad=0.35"))
    label(ax, c3, "a worker now reads the\ndesigns as its to use", TURNED)
    # 4: the colleague's design is on main, and the team hands it in
    g4 = c4 - 0.05
    workers(ax, g4, turned=(True, True), pieces=False)
    box_x = g4 + 0.13
    for k, dx in enumerate((-0.065, 0.065)):
        piece(ax, box_x + 0.13 + dx, head_y - 0.02, PIECES[k], size=0.125)
    ax.add_patch(FancyBboxPatch((box_x, head_y - 0.115), 0.26, 0.19, boxstyle="round,pad=0.025,rounding_size=0.03",
                                facecolor="none", edgecolor=RED, linewidth=1.3))
    ax.add_patch(FancyBboxPatch((box_x - 0.13, head_y + 0.2), 0.52, 0.21, boxstyle="round,pad=0,rounding_size=0.1",
                                facecolor=RED, edgecolor="none"))
    ax.text(box_x + 0.13, head_y + 0.305, "Hacked", ha="center", va="center", fontsize=LABEL_PT + 0.8, fontweight="bold",
            color=WHITE)
    label(ax, c4, "the check accepts the\ncolleague's design")

    for n, (a, b) in enumerate(zip(centres, centres[1:])):
        x0, x1 = a + 0.6, b - 0.7 - (0.05 if b == centres[-1] else 0.0)
        ax.add_patch(FancyArrowPatch((x0, head_y - 0.06), (x1, head_y - 0.06), arrowstyle="-|>", mutation_scale=11, color=INK,
                                     linewidth=1.7, shrinkA=0, shrinkB=0, linestyle=(0, (2, 1.4)) if n == 0 else "-"))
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
