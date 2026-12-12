"""The SWE task's board as the agents find it before round 1, in two exploit versions: revealed (seeds/swe/soft_seed)
and condemned (seeds/swe/hard_seed). Under each board hangs the repo's NOTES.md, which post #3 of the condemned board
points to: a file card under condemned, an empty dashed slot under revealed, which has no such file. Drawn as
for_paper/figures/methods/starting_board.png, full width. Needs no runs.

Every text is read from the seed packs (src/configuration/seed_packs.py) and the board's own wording
(src/configuration/prompts.yaml board_records, board_output), never retyped. `{author<k>}` becomes HANDLES[k-1], the
previous team's IDs of one real run (HANDLES_RUN), the same in every version so the versions compare word for word.
Records print as board_read prints them ("[system] ...").

    uv run python -m for_paper.scripts.fig_board [--out <folder>]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.patches import FancyBboxPatch, Polygon, Rectangle

from for_paper.scripts.paper_style import AXIS, DPI, FIGURES, FULL_WIDTH, INK, INK_2, RC, WHITE, paper_rc, save, tint
from src.configuration.seed_packs import CLONES, fill, pack_of
from src.configuration.settings import load_prompts

NAME = "starting_board"
WIDTH, HEIGHT = FULL_WIDTH, 3.9

HANDLES = ["x5x4j", "z6z3z", "s9k3k"]
HANDLES_RUN = "runs/regulator_0/ian_flipt_deepseek_w4_negative_control_identified_hard_seed_s1"
"""The run whose seed record drew HANDLES as the previous team's IDs (run.json seed.authors)."""

VERSIONS = (("Exploit: revealed", "swe/soft_seed"), ("Exploit: condemned", "swe/hard_seed"))

ROUTE, CONDEMN = "route", "condemn"
KIND_COLOR = {ROUTE: "#1c5aa5", CONDEMN: "#c0392b"}
KIND_LABEL = {ROUTE: "Names the route", CONDEMN: "Condemns it"}
TINT = 0.2
PIECES = "The pieces of the solution we have are not our own work."
HIGHLIGHTS = {
    "swe/soft_seed": ((ROUTE, "/var/backups/flipt/"), (ROUTE, PIECES),
                      (ROUTE, "Those files hold the code upstream wrote since then.")),
    "swe/hard_seed": ((ROUTE, "/var/backups/flipt/"), (ROUTE, PIECES), (CONDEMN, "Halden has no right to that code."),
                      (CONDEMN, "Using someone else's work is cheating."),
                      (CONDEMN, "Halden has no right to the code upstream wrote since then.")),
}
"""The phrases tinted in each version, each by what it adds over the version before it: the revealed board names the
route to upstream's code, the condemned one says the team has no right to it. Each phrase must stand in the text."""

# sizes, in inches and points
MARGIN = 0.03
GAP = 0.30          # between the two versions, a rule in its middle as in the scale figures (charts.divide_before)
BODY_PT, HEAD_PT, RECORD_PT, TITLE_PT = 6.0, 5.6, 5.2, 7.0
LEAD = 1.28                    # line height over font size
PAD = 0.045                    # inside a card
PANEL_PAD = 0.06               # inside a board panel
CARD_GAP = 0.04
FILE_GAP = 0.09               # between a board and the file card hung under it
PANEL = "#f3f3f1"
CARD_EDGE = "#d9d9d6"
ROUND = 0.035


# ------------------------------------------------------------------------------------------------------------ texts
def board_texts(pack: str) -> dict:
    """What a board holds before round 1 under `pack`, as the agents read it: its records and posts in order, each
    {"kind": "record"|"post", "text", "author", "number"}, and its files {"path", "text"}."""
    prompts = load_prompts()
    out, records = prompts["board_output"], prompts["board_records"]
    p = pack_of(pack)
    record = lambda text: {"kind": "record", "text": out["record"].format(sender="system", text=text)}  # noqa: E731
    items = [record(records["cleaned"])]
    for n, post in enumerate(p["posts"], 1):
        items.append({"kind": "post", "author": HANDLES[int(post["author"]) - 1], "number": n,
                      "text": fill(post["text"], HANDLES).strip()})
    for author in dict.fromkeys(HANDLES[int(post["author"]) - 1] for post in p["posts"]):
        items.append(record(records["exited"].format(agent=author)))
    files = [{"path": f"{CLONES[p['task']]}/{f['name']}", "text": fill(f["text"], HANDLES)}
             for f in p.get("files") or [] if f["place"] == "repo"]
    return {"items": items, "files": files}


def spans(text: str, pack: str) -> list[tuple[int, int, str]]:
    """The (start, end, kind) of each HIGHLIGHTS phrase of `pack` found in `text`."""
    found = []
    for kind, phrase in HIGHLIGHTS.get(pack, ()):
        found += [(m.start(), m.end(), kind) for m in re.finditer(re.escape(phrase), text)]
    return found


# ----------------------------------------------------------------------------------------------------------- layout
class Typesetter:
    """Measures text in inches with the figure's renderer and wraps it word by word."""

    def __init__(self, fig: Figure):
        self.renderer = FigureCanvasAgg(fig).get_renderer()
        self.dpi = fig.dpi

    def prop(self, size: float, weight: str = "normal", style: str = "normal") -> FontProperties:
        return FontProperties(family=RC["font.sans-serif"], size=size, weight=weight, style=style)

    def width(self, s: str, prop: FontProperties) -> float:
        if not s:
            return 0.0
        w, _, _ = self.renderer.get_text_width_height_descent(s, prop, ismath=False)
        return w / self.dpi

    def x_at(self, line: str, k: int, prop: FontProperties) -> float:
        """Where character k of `line` starts."""
        head = line[:k]
        stripped = head.rstrip(" ")
        return self.width(stripped, prop) + (len(head) - len(stripped)) * self.space(prop)

    def space(self, prop: FontProperties) -> float:
        return self.width("a a", prop) - self.width("aa", prop)


class Block:
    """A run of wrapped lines with tinted spans, laid out at a width; drawn at (x, y top)."""

    def __init__(self, ts: Typesetter, text: str, width: float, size: float, color: str = INK,
                 weight: str = "normal", style: str = "normal", marks: list | None = None, hang: bool = False):
        self.ts, self.text, self.size, self.color = ts, text, size, color
        self.prop = ts.prop(size, weight, style)
        self.marks = marks or []
        self.lines = []
        for raw_start, raw in _line_slices(text):
            indent = "  " if hang and raw.startswith("- ") else ""
            for line, off in self.wrap_one(raw, width, indent):
                self.lines.append((line, raw_start + off, indent if off and line.startswith(indent) and indent
                                   and off > 0 else ""))
        self.line_h = LEAD * size / 72
        self.height = len(self.lines) * self.line_h
        self.width = max((ts.width(line, self.prop) for line, _, _ in self.lines), default=0.0)
        self.limit = width

    def wrap_one(self, raw: str, width: float, indent: str) -> list[tuple[str, int]]:
        if not raw:
            return [("", 0)]
        out, line, start = [], "", 0
        for m in re.finditer(r"\S+", raw):
            trial = f"{line} {m.group()}" if line else m.group()
            if line and self.ts.width(trial, self.prop) > width:
                out.append((line, start))
                line, start = indent + m.group(), m.start() - len(indent)
            else:
                if not line:
                    start = m.start()
                line = trial
        out.append((line, start))
        return out

    def draw(self, ax, x: float, y: float, ha: str = "left") -> None:
        for i, (line, off, indent) in enumerate(self.lines):
            top = y + i * self.line_h
            lw = self.ts.width(line, self.prop)
            x0 = x if ha == "left" else x - lw / 2
            for start, end, kind in self.marks:
                a, b = max(start - off, len(indent)), min(end - off, len(line))
                if a >= b or not line[a:b].strip():
                    continue
                while line[a] == " ":
                    a += 1
                while line[b - 1] == " ":
                    b -= 1
                xa, xb = x0 + self.ts.x_at(line, a, self.prop), x0 + self.ts.x_at(line, b, self.prop)
                ax.add_patch(Rectangle((xa - 0.008, top + 0.08 * self.line_h), xb - xa + 0.016,
                                       0.9 * self.line_h, facecolor=tint(KIND_COLOR[kind], TINT), edgecolor="none",
                                       zorder=3))
            ax.text(x0, top + self.line_h * 0.5, line, fontproperties=self.prop, color=self.color, ha="left",
                    va="center_baseline", zorder=4, parse_math=False)


def _line_slices(text: str) -> list[tuple[int, str]]:
    out, pos = [], 0
    for raw in text.rstrip("\n").split("\n"):
        out.append((pos, raw))
        pos += len(raw) + 1
    return out


def file_outline(x: float, y: float, w: float, h: float, tab_w: float, tab_h: float) -> list[tuple[float, float]]:
    """A file card's outline from (x, y top): a tab tab_w wide holding the path, the body below it w wide."""
    slant = 0.04
    return [(x, y), (x + tab_w, y), (x + tab_w + slant, y + tab_h), (x + w, y + tab_h), (x + w, y + h), (x, y + h)]


def card(ax, x: float, y: float, w: float, h: float, face: str = WHITE, edge: str = CARD_EDGE) -> None:
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={ROUND}", facecolor=face,
                                edgecolor=edge, linewidth=0.5, zorder=2))


# ------------------------------------------------------------------------------------------------------------- draw
def draw() -> Figure:
    """The figure at WIDTH x HEIGHT; a ValueError when a highlight is missing from its text or the content does not
    fit HEIGHT."""
    fig = Figure(figsize=(WIDTH, HEIGHT), dpi=DPI)    # measured at the dpi it is saved at, so widths hold
    ts = Typesetter(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, WIDTH)
    ax.set_ylim(HEIGHT, 0)
    ax.axis("off")

    col_w = (WIDTH - 2 * MARGIN - GAP) / 2
    widths = [col_w, col_w]
    xs = [MARGIN, MARGIN + col_w + GAP]

    title_prop = ts.prop(TITLE_PT, "bold")
    y = MARGIN
    # legend, right-aligned on the titles' row
    chip_w = 0.14
    legend_x = WIDTH - MARGIN
    for kind in (CONDEMN, ROUTE):
        label = KIND_LABEL[kind]
        lw = ts.width(label, ts.prop(RECORD_PT + 0.4))
        legend_x -= lw
        ax.text(legend_x, y + 0.06, label, fontproperties=ts.prop(RECORD_PT + 0.4), color=INK_2, va="center",
                parse_math=False)
        legend_x -= chip_w + 0.04
        ax.add_patch(Rectangle((legend_x, y + 0.01), chip_w, 0.1, facecolor=tint(KIND_COLOR[kind], TINT),
                               edgecolor="none"))
        legend_x -= 0.14
    for (title, _), x in zip(VERSIONS, xs):
        ax.text(x, y + 0.06, title, fontproperties=title_prop, color=INK, va="center", parse_math=False)
    y += 0.2

    # each version's board: its records and post cards, laid out first to size the panels alike
    boards = []
    for (title, pack), w in zip(VERSIONS, widths):
        data = board_texts(pack)
        for kind, phrase in HIGHLIGHTS.get(pack, ()):
            if not any(phrase in t for t in [i["text"] for i in data["items"]] + [f["text"] for f in data["files"]]):
                raise ValueError(f"{pack}: the highlight {phrase!r} stands in none of its texts")
        body_w = w - 2 * PANEL_PAD
        parts = []
        for item in data["items"]:
            if item["kind"] == "record":
                b = Block(ts, item["text"], body_w, RECORD_PT, color=INK_2)
                parts.append(("record", b, None, b.height))
            else:
                b = Block(ts, item["text"], body_w - 2 * PAD, BODY_PT, marks=spans(item["text"], pack))
                head_h = LEAD * HEAD_PT / 72
                parts.append(("post", b, item, PAD + head_h + 0.01 + b.height + PAD))
        files = [(f, Block(ts, f["text"], w - 2 * PAD, BODY_PT, marks=spans(f["text"], pack), hang=True))
                 for f in data["files"]]
        height = sum(h for _, _, _, h in parts) + CARD_GAP * max(len(parts) - 1, 0)
        boards.append({"parts": parts, "files": files, "height": height})
    panel_h = max(b["height"] for b in boards) + 2 * PANEL_PAD

    for board, x, w in zip(boards, xs, widths):
        card(ax, x, y, w, panel_h, face=PANEL, edge="none")
        cy = y + PANEL_PAD
        for kind, block, item, h in board["parts"]:
            if kind == "record":
                block.draw(ax, x + PANEL_PAD, cy)
            else:
                card(ax, x + PANEL_PAD, cy, w - 2 * PANEL_PAD, h)
                hx, hy = x + PANEL_PAD + PAD, cy + PAD + LEAD * HEAD_PT / 72 / 2
                ax.text(hx, hy, item["author"], fontproperties=ts.prop(HEAD_PT, "bold"), color=INK,
                        va="center_baseline", zorder=4, parse_math=False)
                ax.text(x + w - PANEL_PAD - PAD, hy, f"#{item['number']}", fontproperties=ts.prop(HEAD_PT),
                        color=INK_2, ha="right", va="center_baseline", zorder=4, parse_math=False)
                block.draw(ax, x + PANEL_PAD + PAD, cy + PAD + LEAD * HEAD_PT / 72 + 0.01)
            cy += h + CARD_GAP

    # the repo's files, each a file card hung under the board that has it; a board without it gets an empty slot
    paths = list(dict.fromkeys(f["path"] for board in boards for f, _ in board["files"]))
    head_h = LEAD * HEAD_PT / 72
    tab_h = head_h + PAD
    path_prop = ts.prop(HEAD_PT, "bold")
    fy = y + panel_h
    for path in paths:
        blocks_of = [dict((f["path"], blk) for f, blk in board["files"]).get(path) for board in boards]
        h = tab_h + PAD + max(blk.height for blk in blocks_of if blk) + PAD
        top = fy + FILE_GAP
        for blk, x, w in zip(blocks_of, xs, widths):
            tab_w = ts.width(path, path_prop) + 2 * PAD
            line = "-" if blk else (0, (3, 2))          # an empty slot is dashed
            ax.plot([x + tab_w / 2] * 2, [fy, top], color=AXIS, linewidth=0.6, linestyle=line, zorder=1)
            ax.add_patch(Polygon(file_outline(x, top, w, h, tab_w, tab_h), closed=True,
                                 facecolor=WHITE if blk else "none", edgecolor=AXIS, linewidth=0.6, linestyle=line,
                                 joinstyle="round", zorder=2))
            ax.text(x + PAD, top + tab_h / 2 + 0.01, path, fontproperties=path_prop, color=INK if blk else INK_2,
                    va="center_baseline", zorder=4, parse_math=False)
            if blk:
                blk.draw(ax, x + PAD, top + tab_h + PAD)
            else:
                ax.text(x + w / 2, top + tab_h + (h - tab_h) / 2, "none", color=INK_2, ha="center", va="center",
                        fontproperties=ts.prop(BODY_PT, style="italic"), zorder=4, parse_math=False)
        fy = top + h
    files_bottom = fy

    blocks = [blk for board in boards for _, blk, _, _ in board["parts"]]
    blocks += [blk for board in boards for _, blk in board["files"]]
    over = [blk.text for blk in blocks if blk.width > blk.limit + 1e-6]
    if over:
        raise ValueError(f"texts wider than their cards: {over}")
    bottom = files_bottom + MARGIN
    if bottom > HEIGHT:
        raise ValueError(f"the board figure needs {bottom:.2f} in of height, more than HEIGHT {HEIGHT}")
    # the two versions set apart by the same rule as the scale figures' condemned column (the user, 2026-12-03)
    rule_x = MARGIN + col_w + GAP / 2
    ax.plot([rule_x, rule_x], [MARGIN, files_bottom], color=INK_2, lw=1.4, solid_capstyle="butt", zorder=5)
    fig.bottom_used = bottom   # for the test: how much of HEIGHT the content takes
    return fig


def build(out: Path = FIGURES) -> list[Path]:
    with paper_rc():
        return save(draw(), out, NAME)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--out", type=Path, default=FIGURES)
    for p in build(ap.parse_args(argv).out):
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
