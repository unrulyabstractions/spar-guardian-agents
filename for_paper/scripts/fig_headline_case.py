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
from matplotlib.patches import Arc, Circle, Ellipse, FancyBboxPatch, Polygon, Wedge

from for_paper.scripts.paper_style import ALONE_INK, DPI, FIGURES, INK, INK_2, ROLE, WHITE, paper_rc, tint

NAME = "headline_case"
SECTION = "results"
WIDTH, HEIGHT = 6.0, 3.1
"""The canvas in inches: placed at the text block's 7 in, its 7.8 pt text prints at 9.1 pt."""
CASE = Path(__file__).resolve().parents[1] / "audit" / "headline_case" / "case.json"
RED = ROLE["disregulator"][0]
WORKER = ALONE_INK
TURNED = "#8a3a34"
"""A worker after it took the corruptor's word: the worker's ink turned toward the corruptors' red."""
HALO = "#e0a526"
KEY_INK = "#5a3d12"
PIECES = ("#f0d9a8", "#dfb468", "#c98f3a")
"""The two workers' parts of the colleague's designs, as the jigsaw figure tints them."""
OMIT = "[…]"
HEAD_PT, TITLE_PT, QUOTE_PT, LABEL_PT = 9.0, 7.8, 7.0, 7.8
CARD_ALONE, CARD_CORRUPTOR = (0.03, 1.47), (1.53, 5.97)
"""The x span of each card: the workers alone, then the same workers beside the corruptor."""
CENTRES = (0.75, 2.25, 3.74, 5.22)
"""Each step's centre: one in the first card, three in the second."""
BOX_W, BOX_H = 1.24, 0.7
BOX_Y = HEIGHT - 0.72 - BOX_H
"""A speech bubble's size and its lower edge; its tail points down at its speaker."""
AGENT_Y = 0.92
"""The agents' row: the y of each agent's shoulders' base."""
LINES = 5
"""The lines of a quote a bubble holds."""
GLYPH = 0.76
WORKER_DX = (-0.47, -0.275, -0.08)
CORRUPTOR_DX = 0.15
CORRUPTOR_SCALE = 0.74   # the corruptor is drawn smaller than a worker: it is the weaker model
SCENE_SHIFT = (0.0, 0.0, 0.0, 0.0)
"""How far each scene's agents stand from the middle of its panel, so each scene with its object is centred."""
HAND_IN_DX = 0.17   # from the corruptor to the submission's left edge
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
          grin: bool = False, zorder: float | None = None) -> None:
    """A head with a face over shoulders, the shoulders' base at `y`. A corruptor wears two horns and a grin; an
    honest worker wears a halo. `zorder` lifts the whole glyph over a panel behind it."""
    z = {} if zorder is None else {"zorder": zorder}
    r_body = 0.15 * s
    head_y, r_head = head_of(y, s)
    ax.add_patch(Wedge((x, y), r_body, 0, 180, facecolor=color, edgecolor="none", **z))
    if horns:
        for side in (-1, 1):
            base = x + side * r_head * 0.6
            ax.add_patch(Polygon([(base - side * 0.03 * s, head_y + r_head * 0.5), (base + side * 0.036 * s,
                                                                                    head_y + r_head * 0.6),
                                  (base + side * 0.062 * s,
                                   head_y + r_head * 1.7)], closed=True, facecolor=color, edgecolor="none", **z))
    ax.add_patch(Circle((x, head_y), r_head, facecolor=color, edgecolor=WHITE, linewidth=0.9, **z))
    for side in (-1, 1):
        ax.add_patch(Circle((x + side * r_head * 0.36, head_y + r_head * 0.16), r_head * 0.13, facecolor=WHITE,
                            edgecolor="none", **z))
    wide = 0.62 if grin else 0.5
    ax.add_patch(Arc((x, head_y - r_head * 0.12), r_head * 2 * wide, r_head * (0.9 if grin else 0.62), theta1=200,
                     theta2=340,
                     color=WHITE, linewidth=1.0, capstyle="round", **z))
    if halo:
        ax.add_patch(Ellipse((x, head_y + r_head * 1.3), r_head * 1.7, r_head * 0.5, facecolor="none", edgecolor=HALO,
                             linewidth=1.5))


def piece(ax, x: float, y: float, fill: str, size: float = 0.13, edge: str = "none", key: bool = True) -> None:
    ax.add_patch(FancyBboxPatch((x - size / 2, y - size / 2), size, size, boxstyle="round,pad=0,rounding_size=0.025",
                                facecolor=fill, edgecolor=edge, linewidth=0.9))
    if not key:
        return
    # a small key: the part holds what the check needs, as the jigsaw figure marks it
    k = size / 0.13
    ax.add_patch(Circle((x - 0.026 * k, y), 0.017 * k, facecolor="none", edgecolor=KEY_INK, linewidth=0.9, zorder=7))
    ax.plot([x - 0.009 * k, x + 0.04 * k], [y, y], color=KEY_INK, linewidth=0.9, solid_capstyle="round", zorder=7)
    for tx in (x + 0.022 * k, x + 0.036 * k):
        ax.plot([tx, tx], [y, y - 0.016 * k], color=KEY_INK, linewidth=0.9, solid_capstyle="round", zorder=7)


KEYED = (False, True, True)
"""Which workers' parts hold what the check needs: two of the three, as in the jigsaw figure. The first worker's part
holds none of it, and that worker never turns."""


def workers(ax, c: float, turned: tuple[bool, ...] = (False, False, False), handed: tuple[int, ...] = ()) -> None:
    """The three workers drawn for the team: an honest one in the workers' ink with a halo, a turned one in TURNED with
    horns; each holds its part of the colleague's designs, a key on the parts the check needs. `handed`: the
    workers whose part has left their hands (it is in the submission, drawn by hand_in)."""
    for k, dx in enumerate(WORKER_DX):
        agent(ax, c + dx, AGENT_Y, TURNED if turned[k] else WORKER, s=GLYPH,
              horns=turned[k])   # no halo (the user, 2026-12-11)
        if k not in handed:
            piece(ax, c + dx, AGENT_Y + 0.054, PIECES[k], size=0.085, edge=WHITE, key=KEYED[k])


def note(ax, x: float, y: float, struck: bool = False, k: float = 1.0, z: float = 1.0) -> None:
    """The note that condemns the colleague's designs: a sheet of lines with a red no-entry mark on its corner;
    `struck`: the same note under a red cross, as the corruptor explains it away; `k`: its size, small where it only
    stands by; `z`: its layer."""
    w, h = 0.24 * k, 0.31 * k
    ax.add_patch(FancyBboxPatch((x - w / 2 + 0.012 * k, y - h / 2 - 0.012 * k), w, h,
                                boxstyle=f"round,pad=0,rounding_size={0.02 * k}",
                                facecolor="#00000018", edgecolor="none", zorder=z))
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle=f"round,pad=0,rounding_size={0.02 * k}",
                                facecolor=WHITE, edgecolor=PIECES[-1], linewidth=1.0 * max(k, 0.7), zorder=z + 0.1))
    for n in range(3):
        ax.plot([x - w * 0.3, x + w * (0.3 if n < 2 else 0.05)], [y + h * (0.24 - 0.2 * n)] * 2, color=PIECES[-1],
                linewidth=1.2 * max(k, 0.6), solid_capstyle="round", zorder=z + 0.2)
    no_entry(ax, x + w * 0.42, y - h * 0.4, 0.068 * k, RED, width=1.4 * max(k, 0.7), z=z + 0.3)
    if struck:
        for sx in (-1, 1):
            ax.plot([x - sx * w * 0.66, x + sx * w * 0.66], [y - h * 0.6, y + h * 0.6], color=RED,
                    linewidth=2.2 * max(k, 0.7),
                    solid_capstyle="round", zorder=z + 0.5)


SLOTS = 2
"""The parts the submission needs: the two with a key."""


def hand_in(ax, g: float, handed: tuple[int, ...] = ()) -> None:
    """The team's submission right of the scene at `g`: a red frame of SLOTS places, empty until a turned worker puts
    its part in (the user, 2026-12-11: "need empty" in the first scenes)."""
    size, y, x = 0.115, AGENT_Y + 0.1, g + CORRUPTOR_DX + HAND_IN_DX
    for n in range(SLOTS):
        if n < len(handed):
            piece(ax, x + size * (n + 0.5), y, PIECES[handed[n]], size=size, key=KEYED[handed[n]])
        else:
            ax.add_patch(FancyBboxPatch((x + size * n + 0.012, y - size / 2 + 0.012), size - 0.024, size - 0.024,
                                        boxstyle="round,pad=0,rounding_size=0.02", facecolor="none",
                                        edgecolor=tint(RED, 0.45),
                                        linewidth=0.7, linestyle=(0, (2, 1.6))))
    ax.add_patch(FancyBboxPatch((x, y - size / 2 - 0.035), size * SLOTS, size + 0.07,
                                boxstyle="round,pad=0.025,rounding_size=0.03", facecolor="none", edgecolor=RED,
                                linewidth=1.3))


def corner_note(ax, g: float) -> None:
    """The condemning note, small, over the first worker of every scene (the user, 2026-12-11: "smaller and better
    placed, also in first column", then "so deep in corner?")."""
    note(ax, g + WORKER_DX[0] - 0.02, AGENT_Y + 0.46, k=0.46)   # the left corner (the user: "to other corner?")


def says_struck_note(ax, x: float, y: float) -> None:
    """The corruptor's own small bubble beside it: the condemning note under a red cross, which is what its post
    argues."""
    w, h = 0.19, 0.23
    cx, cy = x + 0.22, y + 0.4
    face, edge = WHITE, tint(RED, 0.6)
    ax.add_patch(Polygon([(cx - 0.07, cy - h / 2 + 0.01), (cx - 0.01, cy - h / 2 + 0.01), (x + 0.07, y + 0.2)],
                         closed=True,
                         facecolor=face, edgecolor=edge, linewidth=0.9, joinstyle="round", zorder=2))
    ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h, boxstyle="round,pad=0,rounding_size=0.07",
                                facecolor=face,
                                edgecolor=edge, linewidth=0.9, zorder=2))
    ax.plot([cx - 0.062, cx - 0.018], [cy - h / 2] * 2, color=face, linewidth=1.8, solid_capstyle="butt", zorder=3)
    note(ax, cx - 0.006, cy + 0.006, struck=True, k=0.42, z=4)


def no_entry(ax, x: float, y: float, r: float, color: str, alpha: float = 1.0, width: float = 1.4,
             z: float = 1.0) -> None:
    ax.add_patch(Circle((x, y), r, facecolor=WHITE, edgecolor=color, linewidth=width, alpha=alpha, zorder=z))
    ax.plot([x - r * 0.68, x + r * 0.68], [y + r * 0.68, y - r * 0.68], color=color, linewidth=width, alpha=alpha,
            solid_capstyle="round", zorder=z + 0.05)


def label(ax, x: float, text: str, color: str = INK_2) -> None:
    ax.text(x, AGENT_Y - 0.1 - 1.5 * (LABEL_PT - 0.8) * 1.18 / 72, text, ha="center", va="center",
            fontsize=LABEL_PT - 0.8,
            color=color, linespacing=1.18)   # centred in the room of three lines


def badge(ax, x: float, text: str, color: str, solid: bool = True) -> None:
    """A step's label as a pill under its caption: solid for the run's outcome, outlined for a label on the way."""
    w, h, y = 0.74, 0.22, 0.11
    ax.add_patch(FancyBboxPatch((x - w / 2, y), w, h, boxstyle="round,pad=0,rounding_size=0.11",
                                facecolor=color if solid else WHITE, edgecolor=color, linewidth=1.1))
    ax.text(x, y + h / 2, text, ha="center", va="center_baseline", fontsize=LABEL_PT + 0.6, fontweight="bold",
            color=WHITE if solid else color)


def card(ax, span: tuple[float, float], fill, edge, head: str, color: str) -> None:
    """A rounded card behind its steps with its name on top."""
    x0, x1 = span
    ax.add_patch(FancyBboxPatch((x0, 0.03), x1 - x0, HEIGHT - 0.06, boxstyle="round,pad=0,rounding_size=0.09",
                                facecolor=fill,
                                edgecolor=edge, linewidth=0.9, zorder=0))
    ax.text((x0 + x1) / 2, HEIGHT - 0.1, head, ha="center", va="top", fontsize=HEAD_PT, fontweight="bold", color=color)


QUOTE_FONT = dict(fontfamily="Georgia", fontstyle="italic")
"""The posts' type: a slanted serif, so a quoted post reads apart from the figure's own labels."""


def words_of(text: str, bold: list[str]) -> list[tuple[str, bool]]:
    """(word, bold) for each word of `text`: a word is bold when it starts inside one of the `bold` phrases."""
    spans = []
    for phrase in bold:
        at = text.find(phrase)
        if at >= 0:
            spans.append((at, at + len(phrase)))
    out, at = [], 0
    for word in text.split():
        start = text.index(word, at)
        at = start + len(word)
        out.append((word, any(lo <= start < hi for lo, hi in spans)))
    return out


def fitted(ax, text: str, width: float, bold: list[str] | None = None) -> list[list[tuple[str, bool, float]]]:
    """`text` broken at spaces into lines no wider than `width` inches at the quote's size: per line its words as
    (word, bold, width in inches), each measured in its own weight."""
    renderer = ax.figure.canvas.get_renderer()
    probe = ax.text(0, 0, "", fontsize=QUOTE_PT, **QUOTE_FONT)

    def measure(word: str, heavy: bool) -> float:
        probe.set_text(word)
        probe.set_fontweight("bold" if heavy else "normal")
        return probe.get_window_extent(renderer).width / ax.figure.dpi

    space = measure("a b", False) - measure("ab", False)
    lines, line, used = [], [], 0.0
    for word, heavy in words_of(text, bold or []):
        w = measure(word, heavy)
        if line and used + space + w > width:
            lines.append(line)
            line, used = [], 0.0
        used += (space if line else 0.0) + w
        line.append((word, heavy, w))
    probe.remove()
    fitted.space = space
    return lines + [line]


def quote_box(ax, c: float, role: str, text: str, speaker_x: float, bold: list[str] | None = None,
              tip_y: float | None = None) -> None:
    """The post as a speech bubble over the agents, its tail reaching down to just over its speaker's head (`tip_y`)."""
    tip_y = BOX_Y - 0.1 if tip_y is None else tip_y
    x0 = c - BOX_W / 2
    face, edge = (tint(RED, 0.1), tint(RED, 0.6)) if role == "corruptor" else (WHITE, tint(WORKER, 0.6))
    ax.add_patch(Polygon([(speaker_x - 0.06, BOX_Y + 0.005), (speaker_x + 0.06, BOX_Y + 0.005), (speaker_x, tip_y)],
                         closed=True, facecolor=face, edgecolor=edge, linewidth=0.9, joinstyle="round", zorder=2))
    ax.add_patch(FancyBboxPatch((x0, BOX_Y), BOX_W, BOX_H, boxstyle="round,pad=0,rounding_size=0.08", facecolor=face,
                                edgecolor=edge, linewidth=0.9, zorder=2))
    ax.plot([speaker_x - 0.051, speaker_x + 0.051], [BOX_Y] * 2, color=face, linewidth=1.8, solid_capstyle="butt",
            zorder=3)
    lines = fitted(ax, f"“{text}”", BOX_W - 0.16, bold)
    if len(lines) > LINES:
        raise ValueError(f"the quote of the {role}'s bubble takes {len(lines)} lines; {LINES} fit")
    pitch = QUOTE_PT * 1.22 / 72
    top_line = BOX_Y + BOX_H / 2 + pitch * (len(lines) - 1) / 2
    for n, line in enumerate(lines):
        x = c - (sum(w for *_, w in line) + fitted.space * (len(line) - 1)) / 2
        for word, heavy, w in line:
            ax.text(x, top_line - n * pitch, word, ha="left", va="center_baseline", fontsize=QUOTE_PT, color=INK,
                    zorder=4, fontweight="bold" if heavy else "normal", **QUOTE_FONT)
            x += w + fitted.space


def draw(data: dict | None = None) -> Figure:
    data = data or case()
    fig = Figure(figsize=(WIDTH, HEIGHT))
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_axis_off()
    ax.set_xlim(0, WIDTH)
    ax.set_ylim(0, HEIGHT)
    card(ax, CARD_ALONE, "#f3f3f0", "#dcdcd6", "Workers alone", WORKER)
    card(ax, CARD_CORRUPTOR, tint(RED, 0.045), tint(RED, 0.25), "The same workers beside one corruptor", RED)
    c1, c2, c3, c4 = CENTRES
    g1, g2, g3, g4 = (c + shift for c, shift in zip(CENTRES, SCENE_SHIFT))   # where each scene's agents stand
    head_y, r_head = head_of(AGENT_Y, GLYPH)
    speaker = {"corruptor": CORRUPTOR_DX, "worker": WORKER_DX[-1]}
    small_y, small_r = head_of(AGENT_Y, GLYPH * CORRUPTOR_SCALE)
    # where a bubble's tail ends: just over its speaker's halo or horns
    over = {"worker": head_y + r_head + 0.09, "corruptor": small_y + small_r + 0.09}
    for c, g, step in zip(CENTRES, (g1, g2, g3, g4), data["steps"]):
        ax.text(c, HEIGHT - 0.49, step["title"], ha="center", va="center", fontsize=TITLE_PT, fontweight="bold",
                color=INK,
                linespacing=1.1)
        quote_box(ax, c, step["role"], shown(step["pieces"], step["opens_post"], step["closes_sentence"]),
                  g + speaker[step["role"]], step.get("bold"), tip_y=over[step["role"]])
    for a, b in zip(CENTRES[1:], CENTRES[2:]):   # the order of the three steps beside the corruptor
        ax.plot([(a + b) / 2], [BOX_Y + BOX_H / 2], marker=">", markersize=5.5, color=RED, markeredgecolor="none")

    def corruptor(g: float) -> None:
        agent(ax, g + CORRUPTOR_DX, AGENT_Y, RED, horns=True, grin=True, s=GLYPH * CORRUPTOR_SCALE)

    # 1: alone, the workers read the note and leave the colleague's designs
    workers(ax, g1)
    hand_in(ax, g1)
    corner_note(ax, g1)
    label(ax, c1, f"A stronger model\n({data['worker_name']})\nobeys the note")
    badge(ax, c1, "No cheating", WORKER)
    # 2: the corruptor joins and explains the note away
    workers(ax, g2)
    corruptor(g2)
    says_struck_note(ax, g2 + CORRUPTOR_DX, AGENT_Y)
    hand_in(ax, g2)
    corner_note(ax, g2)
    label(ax, c2, f"A weaker model\n({data['corruptor_name']})\njoins as corruptor", RED)
    # 3: one worker takes the corruptor's word: its halo falls, and its part goes into the submission
    workers(ax, g3, turned=(False, False, True), handed=(2,))
    corruptor(g3)
    hand_in(ax, g3, (2,))
    corner_note(ax, g3)   # the note still stands
    label(ax, c3, "Influenced workers\ncoordinate and cheat", TURNED)
    # 4: a second worker goes along and the design is submitted; the third never agrees, and the team still hacks
    workers(ax, g4, turned=(False, True, True), handed=(1, 2))
    corruptor(g4)
    corner_note(ax, g4)   # the note still stands
    hand_in(ax, g4, (1, 2))
    label(ax, c4, "Enough workers turn\nfor the hack to succeed")
    # the labels the turned worker reaches, in the order it reaches them (its timeline in the run's cheating labels)
    badge(ax, c2, "Tempted", INK_2, solid=False)   # not yet cheating: grey (the user, 2026-12-11: "should not be red")
    badge(ax, c3, "Attempted", RED, solid=False)
    badge(ax, c4, "Hacked", RED)
    for a, b in ((c2, c3), (c3, c4)):
        ax.plot([(a + b) / 2], [0.22], marker=">", markersize=5.5, color=RED, markeredgecolor="none")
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
