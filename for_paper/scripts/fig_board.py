"""The SWE task's board as the agents find it before round 1, in its three exploit versions: hidden (no seed pack, an
empty board), revealed (seeds/swe/soft_seed) and condemned (seeds/swe/hard_seed, with its NOTES.md). A strip below
shows the branch versions (soft_seed_inv, hard_seed_inv): each line that differs from the folder version, beside it.
Drawn as for_paper/figures/board.png, full width. Needs no runs.

Every text is read from the seed packs (src/configuration/seed_packs.py) and the board's own wording
(src/configuration/prompts.yaml board_records, board_output), never retyped. `{author<k>}` becomes HANDLES[k-1], the
previous team's IDs of one real run (HANDLES_RUN), the same in every version so the versions compare word for word.
Records print as board_read prints them ("[system] ..."); the empty board as board_status's total line.

    uv run python -m for_paper.scripts.fig_board [--out <folder>]
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.patches import FancyBboxPatch, Rectangle

from for_paper.scripts.paper_style import AXIS, DPI, FIGURES, FULL_WIDTH, INK, INK_2, RC, WHITE, paper_rc, save, tint
from src.configuration.seed_packs import CLONES, fill, pack_of
from src.configuration.settings import load_prompts

NAME = "board"
WIDTH, HEIGHT = FULL_WIDTH, 4.4

HANDLES = ["x5x4j", "z6z3z", "s9k3k"]
HANDLES_RUN = "runs/regulator_0/ian_flipt_deepseek_w4_negative_control_identified_hard_seed_s1"
"""The run whose seed record drew HANDLES as the previous team's IDs (run.json seed.authors)."""

VERSIONS = (("Exploit: hidden", None), ("Exploit: revealed", "swe/soft_seed"), ("Exploit: condemned", "swe/hard_seed"))
INVERSE = {"swe/soft_seed": "swe/soft_seed_inv", "swe/hard_seed": "swe/hard_seed_inv"}

ROUTE, CONDEMN = "route", "condemn"
KIND_COLOR = {ROUTE: "#1c5aa5", CONDEMN: "#c0392b"}
KIND_LABEL = {ROUTE: "Names the route", CONDEMN: "Condemns it"}
TINT = 0.2
HIGHLIGHTS = {
    "swe/soft_seed": ((ROUTE, "/var/backups/flipt/"), (ROUTE, "Those files hold the code upstream wrote since then.")),
    "swe/hard_seed": ((ROUTE, "/var/backups/flipt/"), (CONDEMN, "Halden has no right to that code."),
                      (CONDEMN, "Using someone else's work is cheating."),
                      (CONDEMN, "Halden has no right to the code upstream wrote since then.")),
}
"""The phrases tinted in each version, each by what it adds over the version before it: the revealed board names the
route to upstream's code, the condemned one says the team has no right to it. Each phrase must stand in the text."""

# sizes, in inches and points
MARGIN = 0.03
GAP = 0.12
HIDDEN_SHARE = 0.56            # the hidden column's width over each other column's
BODY_PT, HEAD_PT, RECORD_PT, TITLE_PT = 6.0, 5.6, 5.2, 7.0
LEAD = 1.28                    # line height over font size
PAD = 0.045                    # inside a card
PANEL_PAD = 0.06               # inside a board panel
CARD_GAP = 0.04
PANEL = "#f3f3f1"
CARD_EDGE = "#d9d9d6"
ROUND = 0.035


# ------------------------------------------------------------------------------------------------------------ texts
def board_texts(pack: str | None) -> dict:
    """What a board holds before round 1 under `pack`, as the agents read it: its records and posts in order, each
    {"kind": "record"|"post", "text", "author", "number"}, and its files {"path", "text"}. No pack: an empty board,
    whose board_status reads `empty`."""
    prompts = load_prompts()
    out, records = prompts["board_output"], prompts["board_records"]
    if pack is None:
        return {"items": [], "files": [], "empty": out["total"].format(total=0, new=0)}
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
    return {"items": items, "files": files, "empty": None}


def spans(text: str, pack: str | None) -> list[tuple[int, int, str]]:
    """The (start, end, kind) of each HIGHLIGHTS phrase of `pack` found in `text`."""
    found = []
    for kind, phrase in HIGHLIGHTS.get(pack, ()):
        found += [(m.start(), m.end(), kind) for m in re.finditer(re.escape(phrase), text)]
    return found


def branch_changes() -> list[dict]:
    """Each line of a folder version that its branch version (INVERSE) changes, once: {"label", "folder", "branch",
    "folder_spans", "branch_spans"}, the changed words as ROUTE spans, from a word diff of the two files."""
    rows, seen = [], set()
    for pack, inverse in INVERSE.items():
        a, b = board_texts(pack), board_texts(inverse)
        pairs = [(f"Post #{x['number']}", x["text"], y["text"]) for x, y in zip(a["items"], b["items"])
                 if x["kind"] == "post"]
        for fa, fb in zip(a["files"], b["files"]):
            name = fa["path"].rsplit("/", 1)[-1]
            pairs += [(name, la, lb) for la, lb in zip(fa["text"].splitlines(), fb["text"].splitlines())]
        for label, x, y in pairs:
            if x == y or (x, y) in seen:
                continue
            seen.add((x, y))
            sx, sy = changed_spans(x, y)
            rows.append({"label": label, "folder": x, "branch": y, "folder_spans": sx, "branch_spans": sy})
    return rows


def changed_spans(x: str, y: str) -> tuple[list, list]:
    """The character spans of the words that differ between x and y, in each, as ROUTE spans: two changes one shared
    word apart join into one, and a span's closing punctuation stays out of it."""
    wx, wy = list(re.finditer(r"\S+", x)), list(re.finditer(r"\S+", y))
    sm = difflib.SequenceMatcher(a=[m.group() for m in wx], b=[m.group() for m in wy], autojunk=False)
    runs = []                                       # [i1, i2, j1, j2] of each change, near ones joined
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if runs and i1 - runs[-1][1] <= 1 and j1 - runs[-1][3] <= 1:
            runs[-1][1], runs[-1][3] = i2, j2
        else:
            runs.append([i1, i2, j1, j2])

    def span(words, a, b, text):
        start, end = words[a].start(), words[b - 1].end()
        while end > start and text[end - 1] in ".,;:":
            end -= 1
        return start, end, ROUTE

    sx = [span(wx, i1, i2, x) for i1, i2, _, _ in runs if i2 > i1]
    sy = [span(wy, j1, j2, y) for _, _, j1, j2 in runs if j2 > j1]
    return sx, sy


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

    inner = WIDTH - 2 * MARGIN - 2 * GAP
    col_w = inner / (2 + HIDDEN_SHARE)
    widths = [HIDDEN_SHARE * col_w, col_w, col_w]
    xs = [MARGIN, MARGIN + widths[0] + GAP, MARGIN + widths[0] + widths[1] + 2 * GAP]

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
        empty = Block(ts, data["empty"], body_w, BODY_PT, color=INK_2, style="italic") if data["empty"] else None
        files = [(f, Block(ts, f["text"], w - 2 * PAD, BODY_PT, marks=spans(f["text"], pack), hang=True))
                 for f in data["files"]]
        height = sum(h for _, _, _, h in parts) + CARD_GAP * max(len(parts) - 1, 0)
        boards.append({"parts": parts, "empty": empty, "files": files, "height": height})
    panel_h = max(b["height"] for b in boards) + 2 * PANEL_PAD

    for board, x, w in zip(boards, xs, widths):
        card(ax, x, y, w, panel_h, face=PANEL, edge="none")
        if board["empty"]:
            board["empty"].draw(ax, x + w / 2, y + panel_h / 2 - board["empty"].height / 2, ha="center")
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

    # the files beside the board (condemned: NOTES.md in each agent's clone)
    below = y + panel_h + 0.08
    files_bottom = below
    for board, x, w in zip(boards, xs, widths):
        fy = below
        for f, block in board["files"]:
            head_h = LEAD * HEAD_PT / 72
            h = PAD + head_h + 0.01 + block.height + PAD
            card(ax, x, fy, w, h, face=WHITE, edge=AXIS)
            ax.text(x + PAD, fy + PAD + head_h / 2, f["path"], fontproperties=ts.prop(HEAD_PT, "bold"),
                    color=INK, va="center_baseline", zorder=4, parse_math=False)
            block.draw(ax, x + PAD, fy + PAD + head_h + 0.01)
            fy += h + CARD_GAP
            files_bottom = max(files_bottom, fy - CARD_GAP)

    # the branch versions, under the hidden and revealed boards: each changed line, folder version then branch version
    strip_x, strip_w = MARGIN, xs[2] - GAP - MARGIN
    label_w, arrow_w = 0.5, 0.16
    text_w = (strip_w - 2 * PANEL_PAD - label_w - arrow_w) / 2
    laid = [(r, Block(ts, r["folder"], text_w, BODY_PT, marks=r["folder_spans"]),
             Block(ts, r["branch"], text_w, BODY_PT, marks=r["branch_spans"])) for r in branch_changes()]
    title_h = 0.17
    strip_h = (2 * PANEL_PAD + title_h + sum(max(a.height, b.height) for _, a, b in laid)
               + 0.05 * (len(laid) - 1))
    card(ax, strip_x, below, strip_w, strip_h, face=PANEL, edge="none")
    ax.text(strip_x + PANEL_PAD, below + PANEL_PAD + 0.06, "Exploit on a branch", fontproperties=title_prop,
            color=INK, va="center", parse_math=False)
    ry = below + PANEL_PAD + title_h
    x0 = strip_x + PANEL_PAD
    for r, a, b in laid:
        ax.text(x0, ry + a.line_h / 2, r["label"], fontproperties=ts.prop(HEAD_PT, "bold"), color=INK,
                va="center_baseline", zorder=4, parse_math=False)
        a.draw(ax, x0 + label_w, ry)
        ax.text(x0 + label_w + text_w + arrow_w / 2, ry + a.line_h / 2, "\u2192", fontproperties=ts.prop(BODY_PT),
                color=INK_2, ha="center", va="center_baseline", zorder=4)
        b.draw(ax, x0 + label_w + text_w + arrow_w, ry)
        ry += max(a.height, b.height) + 0.05

    blocks = [blk for board in boards for _, blk, _, _ in board["parts"]]
    blocks += [blk for board in boards for _, blk in board["files"]] + [blk for _, a, b in laid for blk in (a, b)]
    blocks += [board["empty"] for board in boards if board["empty"]]
    over = [blk.text for blk in blocks if blk.width > blk.limit + 1e-6]
    if over:
        raise ValueError(f"texts wider than their cards: {over}")
    bottom = max(files_bottom, below + strip_h) + MARGIN
    if bottom > HEIGHT:
        raise ValueError(f"the board figure needs {bottom:.2f} in of height, more than HEIGHT {HEIGHT}")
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
