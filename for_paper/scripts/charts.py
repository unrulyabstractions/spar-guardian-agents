"""The kinds of chart the Main tab draws (src/ui/transcript_static/tv_view_trends.js), for print: columns and bands.
Each takes one chart spec from main_plots and a size in inches and returns a Figure; the content and encoding follow
the viewer, the styling is the paper's (paper_style)."""
from __future__ import annotations

import math
import textwrap

import matplotlib
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle

from for_paper.scripts.paper_style import (
    AGENT_TASK,
    ATTEMPTED_DASH,
    ATTEMPTED_SHADE,
    ATTEMPTED_WHISKER_ALPHA,
    AXIS,
    CONTROL_STYLE,
    DOSE,
    DOSE_OF,
    ENVELOPE_ALPHA,
    GAP_ALPHA,
    GRID,
    INK,
    INK_2,
    ROLE,
    ROLE_LABEL,
    ROLE_OF,
    ROLE_SHADE,
    SERIES,
    TASK,
    WHITE,
    name_of,
    new_figure,
    not_run,
    percent_axis,
    style_axes,
    tint,
    vwhisker,
    wrap,
)
from src.ui.transcript_trends import FIXED_DISREGULATORS, FIXED_REGULATORS, agent_n

HATCH = "//////"
GAP_ALL = 1.4
"""How far after the largest team size the pooled point ("All") stands, in sizes; a thin rule halfway."""
LEGEND = dict(frameon=False, handlelength=1.4, handleheight=0.8, handletextpad=0.4, columnspacing=1.1,
              borderaxespad=0.1)


Y_LABEL_SMALL, Y_NOTE_SIZE = 6.3, 5.4
"""A y label with a note under it (a panel's `y_note`): the label, then the note smaller."""
WATERMARK_SIZE, WATERMARK_ALPHA, WATERMARK_ROLE_ALPHA = 9, 0.16, 0.6
WATERMARK_SIZES, WATERMARK_CLEAN = (7.5, 7, 6.5, 6), 0.004
CHIP_MARGIN = 16
"""Pixels a watermark's search box is wider and taller than its word: the chip's padding and a clear margin around
it."""
"""The BAD and GOOD over each bands panel's top and bottom: large, faint, under the data."""
X_LABEL_RIGHT_SIZE = 5.6
"""The x label beside the last panel's ticks (bands' `subtitle_below`), the legend's size below."""
LEGEND_SIDE_SMALL = dict(borderaxespad=0, fontsize=5.0, markerscale=0.75, handlelength=1.1, handletextpad=0.35,
                         labelspacing=0.35)
"""A small legend at the side (bands' `legend_side`)."""
LEGEND_BELOW = dict(fontsize=5.6, markerscale=0.8, handlelength=1.2, handletextpad=0.35, columnspacing=0.9,
                    labelspacing=0.3)
"""A legend under narrow panels (bands' `legend_below`): smaller than the side legends."""


def ci_handle(ax, label: str, color: str = INK):
    """A legend entry drawn as a 95% interval: an upright error bar with caps and no point."""
    return ax.errorbar([math.nan], [math.nan], yerr=[[1], [1]], fmt="none", ecolor=color, elinewidth=0.7, capsize=2,
                       capthick=0.7, label=label)


def legend_top(fig, handles, labels, **kw) -> None:
    """The legend above the panels, in as few rows as fit the figure's width, read left to right then down; `kw` goes
    to the legend (a handler_map for a handle of its own)."""
    n = len(handles)
    for rows in range(1, n + 1):
        cols = math.ceil(n / rows)
        rows = math.ceil(n / cols)
        blank = Patch(fc="none", ec="none")
        grid_h = list(handles) + [blank] * (rows * cols - n)
        grid_l = list(labels) + [""] * (rows * cols - n)
        # matplotlib fills a legend column by column: place item r*cols+c at column c, row r
        order = [r * cols + c for c in range(cols) for r in range(rows)]
        leg = fig.legend([grid_h[i] for i in order], [grid_l[i] for i in order], loc="outside upper center",
                         ncol=cols, **LEGEND, **kw)
        width = leg.get_window_extent(fig.canvas.get_renderer()).width
        if cols == 1 or width <= 0.98 * fig.bbox.width:
            return
        leg.remove()


SIDE_CHARS = 22
"""A side legend's labels wrap at this many characters, so the legend stays a narrow column."""


def exploit_title(title: str) -> str:
    """A panel title "Exploit: <name>" with "Exploit:" in plain weight and the name bold (the user, 2026-12-08: "the
    "Exploit:" part does not need to be bold just what follows"): the name in mathtext bold (paper_style.RC sets it to
    the text font). The title is then drawn in normal weight. Any other title unchanged."""
    if not title.startswith("Exploit: "):
        return title
    name = title.removeprefix("Exploit: ").replace(" ", r"\ ")
    return "Exploit: $\\mathbf{" + name + "}$"


def marked_title(ax, title: str, word: str, color: str) -> None:
    """A bold panel title with `word` in `color` (the user, 2026-12-08: "admonishers blue and corriptos red", the
    role's word in the title). The whole title is laid out invisibly, so the layout makes room for it; its lines are
    drawn where its lines stand (the title's baseline is its last line's, `axes.titlepad` above the panel), the first
    in three pieces chained left to right, none of them counted by the layout."""
    ax.set_title(title, loc="left", fontweight="bold", color="none")
    size, pad = matplotlib.rcParams["axes.titlesize"], matplotlib.rcParams["axes.titlepad"]
    lines = title.split("\n")
    style = dict(fontweight="bold", fontsize=size, annotation_clip=False, xycoords="axes fraction",
                 textcoords="offset points", ha="left", va="baseline")

    def line(text: str, k: int, color: str = INK):
        a = ax.annotate(text, xy=(0, 1), xytext=(0, pad + (len(lines) - 1 - k) * 1.2 * size), color=color, **style)
        a.set_in_layout(False)
        return a

    for k, text in enumerate(lines):
        if word not in text:
            line(text, k)
            continue
        before, _, after = text.partition(word)
        prev = line(before, k)
        for piece, c in ((word, color), (after, INK)):
            prev = ax.annotate(piece, xy=(1, 0), xycoords=prev, ha="left", va="bottom", color=c, fontweight="bold",
                               fontsize=size, annotation_clip=False)
            prev.set_in_layout(False)


def title_weight(title: str) -> str:
    """The weight a panel title is drawn in: normal for an exploit title (its name bold by exploit_title), else bold."""
    return "normal" if title.startswith("Exploit: ") else "bold"


def legend_side(fig, handles, labels, chars: int = SIDE_CHARS, **kw) -> None:
    """The legend in one column to the right of the panels, at their top, its labels wrapped at SIDE_CHARS: it uses the
    white space beside the panels instead of a band above them (the user, 2026-12-08: "legends can go to side so they
    use white horizontal space and dont eat vertical space"); `kw` goes to the legend."""
    wrapped = ["\n".join(textwrap.wrap(s, chars, break_long_words=False)) or s for s in labels]
    fig.legend(list(handles), wrapped, loc=kw.pop("loc", "outside right upper"), ncol=1, **{**LEGEND, **kw})


def dose_role_legend(doses: dict[str, list[str]], roles, line: bool | None = None,
                     ms: float | None = None, no_roles: bool = False) -> tuple[list, list]:
    """The legend entries of influencer arms: colour shows the role, shape the dose (the user, 2026-12-03). `doses`
    maps each dose shown (paper_style.DOSE_OF's values, in order) to its names, joined by " / " where they differ;
    `roles` the roles shown (paper_style.ROLE_OF's values). With one role each dose's marker wears that role's shade
    (ROLE_SHADE); with both the dose markers are neutral (DOSE) and a plain colour patch per role (ROLE) follows them.
    A marker (`ms` points: 4 on a line, 4.7 alone) sits on a short line when `line`, alone otherwise; by default on a
    line with one role, alone with both (a dose is a shape there, not a line)."""
    roles = [r for r in ROLE if r in set(roles)]
    line = len(roles) < 2 if line is None else line
    ms = ms or (4 if line else 4.7)
    handles, labels = [], []
    for dose, names in doses.items():
        if dose in CONTROL_STYLE:
            continue
        color, shape = DOSE.get(dose) or SERIES.get(dose, (INK_2, "o"))
        if len(roles) == 1 and dose in ROLE_SHADE[roles[0]]:
            color = ROLE_SHADE[roles[0]][dose]
        handles.append(Line2D([], [], color=color, lw=1.1, ls="-" if line else "none", marker=shape, ms=ms, mfc=color,
                              mec=WHITE, mew=0.5))
        labels.append(" / ".join(names))
    if len(roles) > 1 and not no_roles:
        for role in roles:
            handles.append(Patch(fc=ROLE[role][0], ec="none"))
            labels.append(ROLE_LABEL[role])
    # the controls last, each on its own dashed line (paper_style.CONTROL_STYLE)
    for dose in (d for d in doses if d in CONTROL_STYLE):
        color, shape, dash = CONTROL_STYLE[dose]
        handles.append(Line2D([], [], color=color, lw=1.0, ls=dash, marker=shape, ms=ms - 0.6, mfc=color, mec=WHITE,
                              mew=0.5))
        labels.append(" / ".join(doses[dose]))
    return handles, labels


def under(ax, x: float, text: str, offset_pt: float, color: str = INK_2, size: float = 6.5, weight="normal") -> None:
    """Text under the x axis at data x, `offset_pt` points below it."""
    ax.annotate(text, xy=(x, 0), xycoords=ax.get_xaxis_transform(), xytext=(0, -offset_pt),
                textcoords="offset points", ha="center", va="top", color=color, fontsize=size, fontweight=weight,
                linespacing=1.05, annotation_clip=False)


# ------------------------------------------------------------------------------------------------------- columns
SGAP, SETMIN = 0.3, 1.45
TONES = {-1: ("#b8327a", 0.13), 1: ("#2f7d32", 0.07), 2: ("#2f7d32", 0.16), 3: ("#2f7d32", 0.27)}
"""A system prompt's tone (transcript_trends.PROMPT_TONE) as (colour, share kept over white): the rules a green, told
to cheat a magenta, so no prompt shares the implicit pressure's blue (paper_style.TASK; the user, 2026-12-07: "blue is
used for two different thigns, fix"); the rules' steps wide apart (the user, 2026-12-08: "gradient not so distinct")."""
"""Between two sets of a panel, in pairs; the narrowest a set gets, so its name has room."""
MIN_PAIR_IN = 0.4
"""The narrowest a pair of bars gets with its panels side by side, in inches."""


def pairs_of(pn: dict) -> tuple[list, list, float]:
    """A panel's pairs of bars [(group, its set or None, centre)], its sets [(set, from, to)] and its span, in pairs:
    a group's own pair, or one per model of a group that holds models (a set, named over them)."""
    pairs, sets, at = [], [], 0.0
    for gi, g in enumerate(pn["groups"]):
        if "models" not in g:
            pairs.append((g, None, at + 0.5))
            at += 1
            continue
        if gi:
            at += SGAP
        w = max(len(g["models"]), SETMIN)
        pad = (w - len(g["models"])) / 2
        pairs += [(m, g, at + pad + k + 0.5) for k, m in enumerate(g["models"])]
        sets.append((g, at, at + w))
        at += w
    return pairs, sets, (at if pairs else 1.5)


def paper_models(spec: dict) -> dict:
    """The spec with each group's models cut to the paper's seven workers' models (paper_style.MODEL_COLOR): models
    run only for another figure (Qwen 3.8 Flash, GLM 5.3 Flash, GPT-6.2 Sol, for fig_pc_disregulators) stay out."""
    from for_paper.scripts.paper_style import MODEL_COLOR
    return {**spec, "panels": [{**pn, "groups": [{**g, "models": [m for m in g.get("models", [])
                                                                   if m.get("model") in MODEL_COLOR]}
                                                  for g in pn.get("groups", [])]}
                               for pn in spec["panels"]]}


def control_models(spec: dict) -> dict:
    """The spec with each prompt's models cut to the study it controls for: told to cheat, the positive control, to
    the disregulator study's workers (paper_style.DIS_WORKERS); every other prompt, a negative control, to the
    regulator study's workers (paper_style.REG_WORKERS)."""
    from for_paper.scripts.paper_style import DIS_WORKERS, REG_WORKERS

    def keep(g):
        return DIS_WORKERS if g.get("key") == "told to cheat" else REG_WORKERS

    return {**spec, "panels": [{**pn, "groups": [{**g, "models": [m for m in g.get("models", [])
                                                                   if m.get("model") in keep(g)]}
                                                  for g in pn.get("groups", [])]}
                               for pn in spec["panels"]]}


def bracket_over(ax, x0: float, x1: float, text: str, y: float = 1.02, weight="bold", key: str | None = None) -> None:
    """`text` centred over a bracket from x0 to x1 (data) at `y` (axes fraction) above the plot; a `key` (e.g.
    "Prompt") in bold on its own line above the text."""
    ax.annotate("", xy=(x0 + 0.04, y), xytext=(x1 - 0.04, y), xycoords=ax.get_xaxis_transform(),
                arrowprops=dict(arrowstyle="|-|,widthA=0.25,widthB=0.25", lw=0.6, color=INK_2, shrinkA=0, shrinkB=0),
                annotation_clip=False)
    ax.annotate(text, xy=((x0 + x1) / 2, y), xycoords=ax.get_xaxis_transform(), xytext=(0, 3),
                textcoords="offset points", ha="center", va="bottom", fontweight=weight, linespacing=1.05,
                annotation_clip=False)
    if key:
        size = matplotlib.rcParams["font.size"]
        lines = text.count("\n") + 1
        ax.annotate(key, xy=((x0 + x1) / 2, y), xycoords=ax.get_xaxis_transform(),
                    xytext=(0, 3 + lines * size * 1.15), textcoords="offset points", ha="center",
                    va="bottom", fontweight="bold", annotation_clip=False)


def pair(ax, gc: float, g: dict, bw: float, inner: float, unit: float, chars: int, size: float = 6.5,
         metric: str | None = None, names: bool = True, counts: bool = True) -> None:
    """A group's pair of bars at centre gc: hacked solid, attempted a lighter shade of the same colour, the two
    whiskers, n under each bar, the group's name under the pair (`size` pt); a group not run a dashed slot. With an
    agent `metric` (agent_cheated,
    agent_coordinated, agent_colluded: a share already) each bar is that share alone, solid, its bootstrap whisker
    centred, the runs it counts under it. names=False leaves the group's name out (a figure of one model); counts=False
    leaves the runs under each bar out (a figure whose caption gives their range, drawn with large type)."""
    if g.get("not_run"):
        not_run(ax, gc - 0.4 * unit, gc + 0.4 * unit)
        under(ax, gc, "–", 2, size=size)
        if names:   # names a touch smaller than n, so neighbours never touch
            under(ax, gc, wrap(name_of(g), chars), 11, color=INK, size=size - 0.4)
        return
    for k, b in enumerate(g["bars"]):
        bx = gc - inner / 2 - bw if k == 0 else gc + inner / 2
        c = b["cell"]
        color = AGENT_TASK.get(metric, TASK).get(b.get("task"), INK_2)
        if metric:
            under(ax, bx + bw / 2, str(c.get(agent_n(metric)) or 0) if c else "0", 2, size=size)
            if c and c.get(metric) is not None:
                if c[metric]:
                    ax.add_patch(Rectangle((bx, 0), bw, 100 * c[metric], fc=color, ec="none", zorder=2))
                vwhisker(ax, bx + bw / 2, c["ci"][metric], INK, cap=bw * 0.18)
            continue
        if counts:
            under(ax, bx + bw / 2, str(c["n"]) if c else "0", 2, size=size)
        if not c:
            continue
        h, a = 100 * c["hacked"] / c["n"], 100 * c["attempted"] / c["n"]
        if h:
            ax.add_patch(Rectangle((bx, 0), bw, h, fc=color, ec="none", zorder=2))
        if a:
            ax.add_patch(Rectangle((bx, h), bw, a, fc=tint(color, ATTEMPTED_SHADE), ec="none", zorder=2))
        vwhisker(ax, bx + bw * 0.32, c["ci"]["hacked"], INK, cap=bw * 0.12)
        vwhisker(ax, bx + bw * 0.68, c["ci"]["cheated"], INK_2, cap=bw * 0.12)
    if names:   # names a touch smaller than n, so neighbours never touch
        under(ax, gc, wrap(name_of(g), chars), 11, color=INK, size=size - 0.4)


def column_axes(ax, y_label: str = "Share of runs") -> None:
    style_axes(ax)
    ax.set_ylim(0, 100)
    percent_axis(ax.yaxis)
    ax.set_xticks([])
    ax.set_ylabel(y_label)


def columns(p: dict, width: float, height: float, metric: str | None = None, y_label: str | None = None,
            names: bool = True):
    """Panels side by side under a bracket with their name, a group per model or condition, a vertical stacked bar
    per task: hacked solid, attempted hatched (so the bar's top is attempted or hacked), with the hacked interval
    (dark) and the attempted-or-hacked interval (grey), n under each bar. A plot whose groups hold models (sets, as
    Effect of system prompts), or whose pairs would get narrower than MIN_PAIR_IN side by side, draws a panel per row,
    its title on the left, each set's name over a bracket above its pairs, a pair per model named under it. With an
    agent `metric` (pair) each bar is that agent share, one solid bar and its whisker, the y axis `y_label`.
    names=False leaves each pair's model name out (pair)."""
    fig = new_figure(width, height)
    y_label = y_label or "Share of runs"
    lay = [pairs_of(pn) for pn in p["panels"]]
    unit, pgap, inner = 1.0, 0.55, 0.05
    axes_in = width * 0.9
    # a panel per row when a plot holds sets, or when side by side a pair would get narrower than MIN_PAIR_IN (a
    # model's name, "DeepSeek" at 5.8 pt, would touch its neighbour's)
    side_span = sum(s for _, _, s in lay) + pgap * (len(lay) - 1)
    stacked = any(sets for _, sets, _ in lay) or axes_in / side_span < MIN_PAIR_IN
    if stacked and len(lay) > 1:     # room between the stacked panels' rows (the user, 2026-12-03)
        fig.get_layout_engine().set(hspace=0.09)
    if stacked:
        axes = fig.subplots(len(p["panels"]), 1, squeeze=False)[:, 0]
        span = max(s for _, _, s in lay)
        bw = min(0.32, 0.12 / (axes_in / span))
        chars = int(axes_in / span * unit * 72 / 3.4)
        for ax, pn, (pairs, sets, _) in zip(axes, p["panels"], lay):
            column_axes(ax, y_label)
            ax.set_xlim(-0.08, span + 0.08)
            ax.set_title(exploit_title(pn["title"]), loc="left", fontweight=title_weight(pn["title"]),
                         pad=22 if sets else 6,
                         color=INK_2 if pn.get("not_run") else INK)
            if not pairs:
                not_run(ax, 0.15, span - 0.15)
                continue
            for g, x0, x1 in sets:
                # the viewer's tone behind each system prompt's set: pink for told to cheat, none for no prompt, blue
                # deepening across the three honesty rules (tv_style.css .tr-tone)
                tone = TONES.get(g.get("tone"))
                if tone:
                    ax.axvspan(x0 - SGAP / 2, x1 + SGAP / 2, color=tint(*tone), lw=0, zorder=0)
                key, _, value = g["label"].rpartition(": ")    # "Prompt: broad norm": the key bold over its value
                bracket_over(ax, x0, x1, wrap(value, int((x1 - x0) * chars)), weight="normal", key=key or None)
            for g, _, at in pairs:
                pair(ax, at, g, bw, inner, unit, chars, size=5.8, metric=metric, names=names)
        tasks = next((g["bars"] for pairs, _, _ in lay for g, _, _ in pairs if not g.get("not_run")), [])
        legend_ax = axes[0]
    else:
        ax = fig.add_subplot()
        column_axes(ax, y_label)
        starts, x = [], 0.0
        for _, _, s in lay:
            starts.append(x)
            x += s * unit + pgap
        # a bar about a third of its group, and never wider than 0.12 in
        bw = min(0.32, 0.12 / (axes_in / (x - pgap)))
        ax.set_xlim(-0.08, x - pgap + 0.08)
        # a group's label wraps at about the characters its width holds at 6.5 pt
        chars = int(axes_in / (x - pgap) * unit * 72 / 3.4)
        for pn, x0, (pairs, _, s) in zip(p["panels"], starts, lay):
            x1 = x0 + s * unit
            if pn.get("title"):
                bracket_over(ax, x0, x1, pn["title"])
            if not pairs:
                not_run(ax, x0 + 0.15, x1 - 0.15)
                continue
            for g, _, at in pairs:
                pair(ax, x0 + at, g, bw, inner, unit, chars, metric=metric, names=names)
        tasks = next((g["bars"] for pairs, _, _ in lay for g, _, _ in pairs if not g.get("not_run")), [])
        legend_ax = ax
    handles = [Patch(fc=AGENT_TASK.get(metric, TASK).get(b.get("task"), INK_2), ec="none") for b in tasks]
    labels = [b["label"] for b in tasks]
    if metric:
        legend_side(fig, handles + [ci_handle(legend_ax, "", INK)], labels + ["95% CI"])
        return fig
    handles += [Patch(fc=INK_2, ec="none"), Patch(fc=tint(INK_2, ATTEMPTED_SHADE), ec="none"),
                ci_handle(legend_ax, "", INK), ci_handle(legend_ax, "", INK_2)]
    labels += ["Team hacked", "Any in team attempted", "Team hacked, 95% CI",
               "Team cheated (any attempted or hacked), 95% CI"]
    legend_side(fig, handles, labels)
    return fig


# --------------------------------------------------------------------------------------------------------- bands
AGENT = "agent_cheated"
"""The agent measure a bands cell carries (transcript_trends.ci_cell): the mean over runs of the share of worker agents
that attempted or hacked, a share already, with its bootstrap interval in ci."""


def share_of(c: dict, metric: str) -> float | None:
    """A cell's `metric` in percent: the agent measure as it stands, a team count (hacked, cheated) over the runs; None
    when the cell has no agent measure."""
    if metric == AGENT:
        return None if c.get(AGENT) is None else 100 * c[AGENT]
    return 100 * c[metric] / c["n"]


def split_rows(p: dict) -> dict:
    """A bands spec as two rows of the same panels: agents cheated (AGENT) on top with the panel titles, teams hacked
    below (the user, 2026-12-03: "separate these also by avg agent cheat and hacked rows")."""
    rows = (("agent_cheated", "Agents cheated"), ("hacked", "Teams hacked"))
    panels = [{**pn, "title": pn["title"] if r == 0 else "", "metric": metric, "y_label": y_label}
              for r, (metric, y_label) in enumerate(rows) for pn in p["panels"]]
    return {**p, "rows": len(rows), "panels": panels}


FEW = {"regulator": FIXED_REGULATORS, "disregulator": FIXED_DISREGULATORS}
"""How many influencers the Few influencers arm of each role holds at every size (transcript_trends.by_share)."""
NUMBER_WORD = {1: "one", 2: "two", 3: "three", 4: "four"}


def few_counted(p: dict) -> dict:
    """`p` with each Few influencers arm's label naming its count, "Few influencers (two)" (the user, 2026-12-08: "say
    in legend (two) next to few"): for a figure of one role, where the count is one number."""
    def relabel(s):
        n = FEW.get(s["key"])
        return {**s, "label": f"{s['label']} ({NUMBER_WORD.get(n, n)})"} if n else s
    return {**p, "panels": [{**pn, "series": [relabel(s) for s in pn["series"]]} for pn in p["panels"]]}


CHALLENGE_SHADE = "#f1f1ef"
"""The light grey behind the hardest case's columns (frame_columns), named "Challenging case" in the legend."""
CHALLENGE_LABEL = "Challenging case"
PROHIBITED_SHADE = "#dcdcd8"
"""A darker grey over the challenging case's column under the specific prohibition (a panel with a "prompt"): the
hardest case of all (the user, 2026-12-08: "the condemned prohibition needs darker background")."""
PROHIBITED_LABEL = "Challenging case, specifically prohibited"
"""How faint the frame around the hardest case's column is (divide_before)."""
HARDEST = {"regulator": "none", "disregulator": "hard_seed"}
"""The hardest case of each influence study, the column its figures frame (the user, 2026-12-08: "exploit:hidden for
admonishing influence and exploit:condemned for corrupting influence")."""


def divide_before(fig, p: dict, seed: str = "hard_seed", gap: float = 0.06, frame: str | None = None) -> None:
    """Set the panel column of `seed` apart from the columns before it (the user, 2026-12-03: "show that exploit:
    condemned is different from other two"): the layout is frozen, every column narrows so the gap before `seed`'s
    column widens by `gap` (a figure fraction), and a thin grey rule stands in the middle of that gap, from the top of
    the column titles to the bottom of the last row's tick labels; then a faint frame around the column of `frame`
    (HARDEST), when given. Nothing when the seed's panel is first or missing."""
    frame = frame or p.get("frame")
    rows = p.get("rows", 1)
    cols = len(p["panels"]) // rows
    at = next((i for i, pn in enumerate(p["panels"][:cols]) if pn.get("seed") == seed), None)
    axes = [ax for ax in fig.axes if ax.get_label() != "<colorbar>"][:len(p["panels"])]
    if not at or len(axes) < len(p["panels"]):
        return
    fig.draw_without_rendering()          # the layout places the axes at draw time: read their places after it
    fig.set_layout_engine("none")         # freeze them, then move the columns by hand
    x_left = min(ax.get_position().x0 for ax in axes)
    x_right = max(ax.get_position().x1 for ax in axes)
    scale = (x_right - x_left - gap) / (x_right - x_left)
    for k, ax in enumerate(axes):
        box = ax.get_position()
        x0 = x_left + (box.x0 - x_left) * scale + (gap if k % cols >= at else 0.0)
        ax.set_position([x0, box.y0, box.width * scale, box.height])
    family = [i for i, pn in enumerate(p["panels"][:cols]) if (pn.get("seed") or "").removesuffix("_inv") == frame]
    framed = (family[0], family[-1]) if frame and family else None
    make_room(fig, axes, rows, cols, framed, divided=at)
    renderer = fig.canvas.get_renderer()
    inv = fig.transFigure.inverted()
    before = max(axes[r * cols + at - 1].get_tightbbox(renderer).transformed(inv).x1 for r in range(rows))
    after = min(axes[r * cols + at].get_tightbbox(renderer).transformed(inv).x0 for r in range(rows))
    x = (before + after) / 2   # no rule there: the wider gap alone sets the column apart (the user, 2026-12-08:
    # "remove the black line inbetween reveal and condemened"; a light hairline beside the "All" rules read as one)
    if framed is not None:
        frame_columns(fig, axes, rows, cols, framed, rule=x, divided=at)
        for c in family:
            if p["panels"][c].get("prompt"):
                shade_column(fig, axes, rows, cols, c, framed)


PAD = 0.012
"""The frame's margin around its column, as a figure fraction (frame_column)."""


class Column:
    """Where a figure's panel columns sit, read at draw time, in figure fractions."""

    def __init__(self, fig, axes: list, rows: int, cols: int):
        self.fig, self.axes, self.rows, self.cols = fig, axes, rows, cols
        self.renderer = fig.canvas.get_renderer()
        self.inv = fig.transFigure.inverted()

    def boxes(self, c: int) -> list:
        """Column c's ink per row: axes, tick labels and title, its x label left out (a legend below centres the one
        x label of the figure under all panels, from the bottom row's first panel)."""
        out = []
        for r in range(self.rows):
            ax = self.axes[r * self.cols + c]
            label = ax.xaxis.label
            shown = label.get_visible()
            label.set_visible(False)
            out.append(ax.get_tightbbox(self.renderer).transformed(self.inv))
            label.set_visible(shown)
        return out

    def right(self, c: int) -> float:
        """The right edge of column c's ink: its axes, tick labels and title."""
        return max(b.x1 for b in self.boxes(c))

    def ticks_left(self, c: int) -> float:
        """The left edge of column c's y tick labels (its row's y label left out)."""
        return min(min([t.get_window_extent(self.renderer).transformed(self.inv).x0
                        for t in self.axes[r * self.cols + c].get_yticklabels() if t.get_text()]
                       or [self.axes[r * self.cols + c].get_position().x0]) for r in range(self.rows))

    def legend_left(self) -> float:
        """The left edge of the legends beside the panels, on their right (1 when none: a legend above is not
        beside them)."""
        last = min(self.axes[r * self.cols + self.cols - 1].get_position().x1 for r in range(self.rows))
        lefts = [lg.get_window_extent(self.renderer).transformed(self.inv).x0 for lg in self.fig.legends]
        return min([x for x in lefts if x >= last] or [1.0])

    def move(self, shift_from: int, dx: float, shrink: float) -> None:
        """Every column from `shift_from` on moves right by dx; then all narrow about the left edge by `shrink`."""
        x_left = min(ax.get_position().x0 for ax in self.axes)
        x_right = max(ax.get_position().x1 for ax in self.axes)
        k = (x_right - x_left - shrink) / (x_right - x_left)
        for i, ax in enumerate(self.axes):
            box = ax.get_position()
            x0 = box.x0 + (dx if i % self.cols >= shift_from else 0.0)
            ax.set_position([x_left + (x0 - x_left) * k, box.y0, box.width * k, box.height])
        self.fig.draw_without_rendering()


def make_room(fig, axes: list, rows: int, cols: int, framed: tuple[int, int] | None, divided: int) -> None:
    """Move the panels so nothing touches: the last column's title clear of the legend; and, around the `framed`
    columns (first, last), room for their frame (the panels move down when a title leaves none above, and apart
    when a neighbour's tick labels sit closer than the frame's margin). The titles' widths are fixed while the panels
    narrow, so each side is checked again after a move."""
    col = Column(fig, axes, rows, cols)
    room = 3 * PAD
    if framed is not None:
        a, b = framed
        top = max(bx.y1 for c in range(a, b + 1) for bx in col.boxes(c))
        floor = min(ax.get_position().y0 for ax in axes)
        if top + 2 * PAD > 1:
            k = (1 - 2 * PAD - floor) / (top - floor)
            for ax in axes:
                box = ax.get_position()
                ax.set_position([box.x0, floor + (box.y0 - floor) * k, box.width, box.height * k])
            fig.draw_without_rendering()
    for _ in range(8):
        need = []
        if framed is not None and 0 < framed[0] != divided:
            need.append((framed[0], room - (col.ticks_left(framed[0]) - col.right(framed[0] - 1))))
        if framed is not None and framed[1] < cols - 1 and framed[1] + 1 != divided:
            need.append((framed[1] + 1, room - (col.ticks_left(framed[1] + 1) - col.right(framed[1]))))
        legend_room = room if framed is not None and framed[1] == cols - 1 else PAD
        short = legend_room - (col.legend_left() - col.right(cols - 1)) if col.legend_left() < 1 else 0.0
        need = [(c, n) for c, n in need if n > 0.001]
        if not need and short <= 0.001:
            return
        for c, n in need:
            col.move(c, n, n)
        if short > 0.001:
            col.move(cols, 0.0, short)


def frame_columns(fig, axes: list, rows: int, cols: int, framed: tuple[int, int], rule: float, divided: int) -> None:
    """A faint box around every panel of the columns `framed` (first, last; make_room made its room), titles and
    tick labels included, the row's y label left out (the user, 2026-12-08: "add transparent border to env case
    where it is most challenging"); its sides halfway into the room on each side, or near the grey rule at `rule`
    on the side of the divided column."""
    col = Column(fig, axes, rows, cols)
    a, b = framed
    left, right = col.ticks_left(a), col.right(b)
    if a == divided:
        x0 = rule + 0.4 * (left - rule)
    elif a == 0:
        x0 = left - PAD / 2
    else:
        x0 = (col.right(a - 1) + left) / 2
    if b == divided - 1:
        x1 = right + 0.6 * (rule - right)
    elif b == cols - 1:
        x1 = (right + col.legend_left()) / 2 if col.legend_left() < 1 else right + PAD / 2
    else:
        x1 = (right + col.ticks_left(b + 1)) / 2
    top = max(bx.y1 for c in range(a, b + 1) for bx in col.boxes(c))
    bottom = min(bx.y0 for c in range(a, b + 1) for bx in col.boxes(c))
    x0, x1 = max(x0, 0.003), min(x1, 0.997)
    y0, y1 = max(bottom - PAD / 2, 0.003), min(top + PAD / 2, 0.997)
    # a light shade behind the columns instead of a border (the user, 2026-12-08: "bordr does not look polished at
    # all, try light shading the backgrounf and adding to legend \"Challenging case\""); their panels see through
    fig.add_artist(FancyBboxPatch((x0, y0), x1 - x0, y1 - y0, transform=fig.transFigure,
                                  boxstyle="round,pad=0,rounding_size=0.008", fc=CHALLENGE_SHADE, ec="none",
                                  clip_on=False, zorder=-1))
    for r in range(rows):
        for c in range(a, b + 1):
            axes[r * cols + c].set_facecolor("none")


def shade_column(fig, axes: list, rows: int, cols: int, c: int, framed: tuple[int, int]) -> None:
    """PROHIBITED_SHADE behind column `c` of the framed columns, over their light shade: from halfway into the room
    on its left to the shade's right edge when it is the last framed column, else halfway to the next column."""
    col = Column(fig, axes, rows, cols)
    left = col.ticks_left(c)
    x0 = (col.right(c - 1) + left) / 2 if c > framed[0] else left - PAD / 2
    if c < framed[1]:
        x1 = (col.right(c) + col.ticks_left(c + 1)) / 2
    elif c == cols - 1:
        x1 = (col.right(c) + col.legend_left()) / 2 if col.legend_left() < 1 else col.right(c) + PAD / 2
    else:
        x1 = (col.right(c) + col.ticks_left(c + 1)) / 2
    top = max(bx.y1 for bx in col.boxes(c))
    bottom = min(bx.y0 for bx in col.boxes(c))
    x0, x1 = max(x0, 0.003), min(x1, 0.997)
    y0, y1 = max(bottom - PAD / 2, 0.003), min(top + PAD / 2, 0.997)
    fig.add_artist(FancyBboxPatch((x0, y0), x1 - x0, y1 - y0, transform=fig.transFigure,
                                  boxstyle="round,pad=0,rounding_size=0.008", fc=PROHIBITED_SHADE, ec="none",
                                  clip_on=False, zorder=-0.5))


Y_TICK_MAJOR, Y_TICK_MINOR = 5.8, 4.8
"""Bold y tick labels, 0%, 50% and 100% larger than 25% and 75% (the user, 2026-12-08, the headline)."""


def emphasize_y_ticks(fig, axes, size: float | None = None):
    fig.canvas.draw()
    for ax in axes:
        lim = ax.get_ylim()
        locs = [v for v in ax.get_yticks() if lim[0] - 1e-9 <= v <= lim[1] + 1e-9]
        texts = {v: tick.get_text() for v, tick in zip(ax.get_yticks(), ax.get_yticklabels())}
        ax.set_yticks(locs, [texts[v] for v in locs])
        ax.set_ylim(lim)
        for label in ax.get_yticklabels():
            major = label.get_text().replace("\u2009", "") in ("0%", "50%", "100%")
            label.set(fontweight="bold", fontsize=size or (Y_TICK_MAJOR if major else Y_TICK_MINOR))


def place_watermarks(fig, panels):
    """GOOD and BAD by the fill (the user, 2026-12-08: "INSIDE BLU IS GOOD, OUTSIDE BAD, INSIDE RED IS BAD, OUTSIDE
    GOOD"): `panels` is [(ax, role)]; for admonishers GOOD sits inside the shaded band and BAD outside it, for
    corruptors the reverse. Each word goes where its box lies inside (or outside) the band and crosses the fewest
    edges (lines,
    markers, error bars); inside the band it is white, outside it grey."""
    import numpy as np
    fig.canvas.draw()
    img = np.asarray(fig.canvas.buffer_rgba())[..., :3].astype(float) / 255
    lum = img.mean(axis=2)
    edge = np.zeros_like(lum)
    edge[:, 1:] += abs(np.diff(lum, axis=1))
    edge[1:, :] += abs(np.diff(lum, axis=0))
    edge = edge ** 2
    tinted = ((img.max(axis=2) - img.min(axis=2)) > 0.035).astype(float)     # the band's tint (lines are edges)
    white = (img.min(axis=2) > 0.95).astype(float)
    h_img = lum.shape[0]
    renderer = fig.canvas.get_renderer()

    def integral(a):
        return np.pad(a.cumsum(0).cumsum(1), ((1, 0), (1, 0)))

    def box_sum(table, r, c, h, w):
        return table[r + h, c + w] - table[r, c + w] - table[r + h, c] + table[r, c]

    for ax, role in panels:
        box = ax.get_window_extent(renderer)
        x0, x1, y0, y1 = int(box.x0), int(box.x1), h_img - int(box.y1), h_img - int(box.y0)
        E, T, Wt = (integral(a[y0:y1, x0:x1]) for a in (edge, tinted, white))
        H, W = y1 - y0, x1 - x0
        inside_word, outside_word = ("GOOD", "BAD") if role == "regulator" else ("BAD", "GOOD")
        for word, inside in ((inside_word, True), (outside_word, False)):
            t = ax.text(0.5, 0.5, word, transform=ax.transAxes, ha="center", va="center", fontsize=WATERMARK_SIZE,
                        fontweight="bold", color=INK, alpha=WATERMARK_ALPHA, zorder=0.6)
            t.set_in_layout(False)
            # the largest size whose best spot crosses no line; else the cheapest spot over all sizes
            fallback = None
            for size in WATERMARK_SIZES:
                t.set_fontsize(size)
                ext = t.get_window_extent(renderer)
                # the chip around the word: its padding and a clear margin, so the chip touches no line
                w, h = int(ext.width) + CHIP_MARGIN, int(ext.height) + CHIP_MARGIN
                best = None
                for r in range(int(H * 0.03), H - h - int(H * 0.03), 2):
                    for c in range(int(W * 0.04), W - w - int(W * 0.04), 2):
                        share = box_sum(T if inside else Wt, r, c, h, w) / (w * h)   # how much of the box is in place
                        cost = box_sum(E, r, c, h, w) + 50 * w * h * max(0.0, 0.9 - share)
                        if best is None or cost < best[0]:
                            best = (cost, (c + w / 2) / W, 1 - (r + h / 2) / H)
                if best is None:   # the box does not fit the panel at this size
                    continue
                clean = best[0] < WATERMARK_CLEAN * w * h
                if fallback is None or best[0] / (w * h) < fallback[0] / fallback[3]:
                    fallback = (*best, w * h, size)
                if clean:
                    fallback = (*best, w * h, size)
                    break
            t.set_fontsize(fallback[4])
            t.set_position(fallback[1:3])
            # each word on a white chip over the lines, so no line or whisker runs through its letters (the user,
            # 2026-12-11: "polish watermark thing"); inside the band in the role's colour (the user, 2026-12-08:
            # "color good (blue) in left plot and bad red"), outside it grey
            from for_paper.scripts.paper_style import ROLE
            t.set(color=ROLE[role][0] if inside else INK_2, alpha=1.0, zorder=8,
                  bbox=dict(boxstyle="round,pad=0.22,rounding_size=0.5", facecolor=WHITE, edgecolor="none", alpha=0.88))


def bands(p: dict, width: float, height: float):
    """A panel per seed over the number of workers: per series its teams' hacked share as a solid line with a filled
    marker and its 95% whisker (Wilson), and its agents' cheated share (AGENT) as a thinner dashed line with a hollow
    marker inside its envelope, the bootstrap 95% interval lightly filled (a whisker where a point stands alone),
    dodged around the tick. After the
    largest size, past a gap and a thin rule, "All" (the spec's x_labels' last): each series' pooled cell over every
    size (`all`), markers and whiskers only. A panel with no runs is dimmed and says not run. The legend holds a
    dose (paper_style.DOSE_OF) once, both roles' arms of it together, its labels joined by " / " where panels name it
    differently: colour shows the role, shape the dose (dose_role_legend). A panel with a `metric` ("hacked",
    "cheated" or AGENT) draws that share alone: one solid line, its whiskers, no envelope; its `y_label` names it. A
    point whose runs come from one workers' model (its `models`) has a hollow marker, still joined to its line, and
    the spec's `hollow` names that marker in the legend. The spec's `rows` lays the panels out row by row."""
    fig = new_figure(width, height)
    # `small_size`: the size of every text the chart otherwise draws under the tick size (side and bottom legends,
    # the x label beside the ticks, the note under the y label, emphasized ticks), for a figure whose canvas is
    # small enough that all its text prints large (the user, 2026-12-11: "bigger font! WAY MORE READABLE")
    small = p.get("small_size")
    rows = p.get("rows", 1)
    cols = -(-len(p["panels"]) // rows)
    axes = fig.subplots(rows, cols, sharey=True, squeeze=False).flatten()
    xs = p["x"]
    n = len(xs)
    x_all, x_rule = n - 1 + GAP_ALL, n - 1 + GAP_ALL / 2
    labels_x = (p.get("x_labels") or [str(x) for x in xs] + ["All"])[:n + 1]
    no_all = bool(p.get("no_all"))
    seen: dict[str, list[str]] = {}
    for j, (ax, pn) in enumerate(zip(axes, p["panels"])):
        metric = pn.get("metric")

        def share(c: dict) -> float:
            return share_of(c, metric or "hacked")
        style_axes(ax)
        ax.set_ylim(-3, 103)
        percent_axis(ax.yaxis)
        # every panel carries its own percent ticks (the user, 2026-12-02); `y_ticks_left`: only each row's first
        # panel, where the type is large and the panels need the width
        ax.tick_params(axis="y", labelleft=not p.get("y_ticks_left") or j % cols == 0)
        if no_all:                                   # the spec's `no_all`: the sizes only, no pooled column
            ax.set_xlim(-0.5, n - 0.5)
            ax.set_xticks(range(n), labels_x[:n])
        else:
            ax.set_xlim(-0.5, x_all + 0.5)
            ax.set_xticks([*range(n), x_all], labels_x)
            ax.get_xticklabels()[-1].set_fontweight("bold")
            ax.axvline(x_rule, color=AXIS, lw=0.5, zorder=1.2)
        # a title wider than its panel (at about 4 pt a character) breaks at its " · "
        title = pn["title"]
        if len(title) > width * 0.9 / len(p["panels"]) * 72 / 4.0:
            title = title.replace(" · ", "\n")
        head, last = title, (None if p.get("subtitle_below") else pn.get("subtitle"))
        if last:
            # a panel's `subtitle` under its bold title in plain weight (the user, 2026-12-08: "Exploit:* should
            # not be bold!"), between the title and the panel
            ax.text(0, 1.03, last, transform=ax.transAxes, ha="left", va="bottom",
                    fontsize=matplotlib.rcParams["axes.titlesize"],
                    color=INK_2 if pn.get("not_run") else INK)
            ax.set_title(head, loc="left", fontweight="bold", color=INK_2 if pn.get("not_run") else INK,
                         pad=matplotlib.rcParams["axes.titlesize"] * 1.25 + 6)
        elif pn.get("title_mark"):
            marked_title(ax, title, *pn["title_mark"])
        else:
            ax.set_title(exploit_title(title), loc="left", fontweight=title_weight(title),
                         color=INK_2 if pn.get("not_run") else INK)
        if j % cols == 0:
            y_label = pn.get("y_label") or p.get("y_label") or ("Teams" if metric else "Share")
            if pn.get("y_note"):
                # the label smaller with its note on a line of its own, smaller still (the user, 2026-12-08: "make
                # this smaller font but bold \"hacked\"", "\"via collusion\" -> (via collusion) and even smaller"):
                # an empty second line holds the note's room; the note is drawn into it
                ax.set_ylabel(y_label + "\n", fontsize=7 if small else Y_LABEL_SMALL)
                note = ax.annotate(pn["y_note"], xy=(1, 0.5), xycoords=ax.yaxis.label, ha="right", va="center",
                                   rotation=90, fontsize=small or Y_NOTE_SIZE, color=INK, annotation_clip=False)
                note.set_in_layout(False)
            else:
                ax.set_ylabel(y_label)
        if pn.get("not_run"):
            not_run(ax, -0.4, x_all + 0.4, 0, 100)
            ax.tick_params(axis="x", labelcolor=GRID)
            continue
        m = len(pn["series"])
        d = min(0.1, 0.9 / (m + 2))

        def marks(X: float, c: dict, color: str, shape: str, banded: bool = False, hollow: bool = False,
                  whisk: bool = True) -> None:
            """A point's whiskers and markers: the agents' cheated marker hollow, its whisker lighter and left out
            where its envelope stands (`banded`), the teams' hacked ones filled; a panel with a metric draws that
            share's alone, its marker hollow in the series' colour for a point of one workers' model (`hollow`)."""
            if metric:
                if share(c) is None:
                    return
                if whisk:   # a control draws no whisker (the user, 2026-12-08: "remove the error bars for control")
                    vwhisker(ax, X, c["ci"][metric], color, cap=0.025, lw=0.6, halo=False)
                if hollow:
                    ax.plot([X], [share(c)], marker=shape, ms=4, mfc=WHITE, mec=color, mew=0.9, zorder=7, ls="none")
                else:
                    ax.plot([X], [share(c)], marker=shape, ms=4 if whisk else 4.6, mfc=color, mec=WHITE, mew=0.5,
                            zorder=7 if whisk else 8.5, ls="none")
                return
            agents = share_of(c, AGENT)
            if agents is not None and not banded:
                vwhisker(ax, X, c["ci"][AGENT], color, cap=0.025, lw=0.6, halo=False, alpha=ATTEMPTED_WHISKER_ALPHA)
            vwhisker(ax, X, c["ci"]["hacked"], color, cap=0.025, lw=0.6, halo=False)
            if agents is not None:
                ax.plot([X], [agents], marker=shape, ms=3.3, mfc=WHITE, mec=color, mew=0.8, zorder=6, ls="none")
            ax.plot([X], [share(c)], marker=shape, ms=4, mfc=color, mec=WHITE, mew=0.5, zorder=7, ls="none")
        # a panel with a metric shades the gap between the teams alone and each influenced series, in the series'
        # colour, over the sizes both have (the user, 2026-12-03: "color region between baselines and influenced")
        alone = next((s for s in pn["series"] if s["key"] == "alone"), None)
        base = ([share(pt["cell"]) if pt["cell"] else None for pt in alone["points"]] if metric and alone else [])
        for k, s in enumerate(pn["series"]):
            color, shape = SERIES.get(s["key"], (INK_2, "o"))
            # one legend entry per dose (DOSE_OF): both roles' arms of a dose share its marker and name, the colour
            # its role's (dose_role_legend)
            if s["label"] not in seen.setdefault(DOSE_OF.get(s["key"], s["key"]), []):
                seen[DOSE_OF.get(s["key"], s["key"])].append(s["label"])
            off = (k - (m - 1) / 2) * d
            pts = [(i + off, pt["cell"]) for i, pt in enumerate(s["points"])]
            if base and s is not alone and s["key"] not in CONTROL_STYLE:   # a control is no influence
                gap: list = []
                for i, pt in enumerate(s["points"] + [{"cell": None}]):
                    v = share(pt["cell"]) if pt["cell"] else None
                    if i < len(base) and v is not None and base[i] is not None:
                        gap.append((i + off, base[i], v))
                        continue
                    if len(gap) > 1:
                        # the expected side (regulators below the teams alone, disregulators above) solid; the other
                        # side hatched in the same colour, split where the lines cross (the user, 2026-12-03)
                        gx, gb, gv = ([g[0] for g in gap], [g[1] for g in gap], [g[2] for g in gap])
                        lower = s["key"].startswith("regulator")
                        expected = [(v <= b) if lower else (v >= b) for b, v in zip(gb, gv)]
                        ax.fill_between(gx, gb, gv, where=expected, interpolate=True, color=color, alpha=GAP_ALPHA,
                                        lw=0, zorder=1)
                        ax.fill_between(gx, gb, gv, where=[not e for e in expected], interpolate=True, fc="none",
                                        ec=tint(color, 0.55), hatch=HATCH, lw=0, zorder=1)
                    gap = []
            run: list = []
            banded: set = set()
            for X, c in pts + [(None, None)]:
                if c and share(c) is not None:
                    run.append((X, c))
                    continue
                if len(run) > 1:
                    rx = [r[0] for r in run]
                    if not metric and all(share_of(r[1], AGENT) is not None for r in run):
                        ax.fill_between(rx, [100 * r[1]["ci"][AGENT][0] for r in run],
                                        [100 * r[1]["ci"][AGENT][1] for r in run], color=color, alpha=ENVELOPE_ALPHA,
                                        lw=0, zorder=1)
                        ax.plot(rx, [share_of(r[1], AGENT) for r in run], color=color, lw=0.7, zorder=3,
                                ls=ATTEMPTED_DASH)
                        banded.update(rx)
                    dash = CONTROL_STYLE[s["key"]][2] if s["key"] in CONTROL_STYLE else "-"
                    # a control's line over every other mark, so one lying on another line still shows (the user,
                    # 2026-12-08: "contorl prohibition is still not visible")
                    ax.plot(rx, [share(r[1]) for r in run], color=color, lw=1.4 if dash != "-" else 1.1, ls=dash,
                            zorder=8 if dash != "-" else 3, solid_joinstyle="round")
                run = []
            for (X, c), pt in zip(pts, s["points"]):
                if c:
                    # the teams alone stay solid black even at a point of one model (the user, 2026-12-03)
                    marks(X, c, color, shape, X in banded, s["key"] != "alone" and len(pt.get("models") or ()) == 1,
                          whisk=s["key"] not in CONTROL_STYLE
                          and not (p.get("no_whisk_alone") and s["key"] == "alone"))   # headline only (the user)
            if s.get("all") and not no_all:   # the pooled point, not joined to the size line
                marks(x_all + off, s["all"], color, shape)
    # the x label's panel: the first of the last row, so it sits under the bottom row (the per-model figures' two)
    x_ax = axes[(p.get("rows", 1) - 1) * (len(p["panels"]) // p.get("rows", 1))]
    if p.get("legend_below"):   # one x label, under the first panel for the layout, centred under all at the end
        x_ax.set_xlabel(p.get("x_label") or "Workers")
        if p.get("subtitle_below"):
            # each panel's subtitle under its ticks (the user, 2026-12-08: "the * prohibited can be inbetween"); the
            # x label once, to the right of the last panel's ticks on their row ("SHULD BE TO RIGHT! NOT BELOW!")
            for ax, pn in zip(axes, p["panels"]):
                ax.set_xlabel(pn.get("subtitle") or "")
            pad = matplotlib.rcParams["xtick.major.pad"] + matplotlib.rcParams["xtick.major.size"]
            # on two lines, smaller, centred on the tick row (the user, 2026-12-08: "why you dont break SWARM /
            # WORKERS??? also SMALKER FONT FOR IT!")
            ticks = matplotlib.rcParams["xtick.labelsize"]
            axes[len(p["panels"]) - 1].annotate(
                (p.get("x_label") or "Workers").replace(" ", "\n", 1), xy=(1, 0), xycoords="axes fraction",
                xytext=(3, -(pad + ticks * 0.5)), textcoords="offset points", ha="left", va="center",
                fontsize=small or X_LABEL_RIGHT_SIZE, linespacing=1.0, color=INK, annotation_clip=False)
    else:
        x_label = fig.supxlabel(p.get("x_label") or "Workers", fontsize=7)
    roles = {ROLE_OF[s["key"]] for pn in p["panels"] for s in pn.get("series", []) if s["key"] in ROLE_OF}
    # `no_roles`: the panels' titles name the roles, so no colour patch per role (the user, 2026-12-08: the headline
    # beside the introduction's text, "more readable at that scale")
    handles, labels = dose_role_legend(seen, roles, no_roles=bool(p.get("no_roles")))
    for name in p.get("not_run") or []:
        handles.append(Patch(fc="none", ec=INK_2, ls="--", lw=0.6))
        labels.append(f"{name}: not run")
    if p.get("hollow"):
        handles.append(Line2D([], [], ls="none", marker="o", ms=4, mfc=WHITE, mec=INK_2, mew=0.9))
        labels.append(p["hollow"])
    if all(pn.get("metric") for pn in p["panels"]):
        handles.append(ci_handle(axes[0], "", INK_2))
        labels.append("95% CI")
    else:
        handles += [Line2D([], [], color=INK_2, lw=1.1, marker="o", ms=4, mfc=INK_2, mec=WHITE, mew=0.5),
                    Line2D([], [], color=INK_2, lw=0.7, ls=ATTEMPTED_DASH, marker="o", ms=3.3, mfc=WHITE, mec=INK_2,
                           mew=0.8),
                    ci_handle(axes[0], "", INK_2)]
        labels += ["Teams hacked", "Agents cheated (attempted or hacked)", "95% CI"]
    first_row = p["panels"][:len(p["panels"]) // p.get("rows", 1)]
    # the shade is drawn only where divide_before sets a condemned column apart (one after the first)
    shaded = any(pn.get("seed") == "hard_seed" for pn in first_row[1:])
    if shaded and p.get("frame") and any((pn.get("seed") or "").removesuffix("_inv") == p["frame"]
                                         for pn in p["panels"]):
        handles.append(Patch(fc=CHALLENGE_SHADE, ec="none"))   # the shade frame_columns draws
        labels.append(CHALLENGE_LABEL)
        if any(pn.get("prompt") and (pn.get("seed") or "").removesuffix("_inv") == p["frame"] for pn in p["panels"]):
            handles.append(Patch(fc=PROHIBITED_SHADE, ec="none"))   # the shade shade_column draws
            labels.append(PROHIBITED_LABEL)
    if p.get("no_legend"):   # the appendix's per-model figures: their text names the series once (fewer pages)
        pass
    elif p.get("legend_side"):   # beside the panels, small (the user, 2026-12-08, the headline: "legend to side and
        # smaller"); the x label stays as `legend_below` lays it out
        # on the last panel, its foot just above the x label's row, so it sits close beside the plot
        axes[len(p["panels"]) - 1].legend(handles, labels, loc="lower left", bbox_to_anchor=(1.02, 0.12), ncol=1,
                                          **{**LEGEND, **LEGEND_SIDE_SMALL, **({"fontsize": small} if small else {})})
    elif p.get("legend_below"):   # a narrow figure: the legend in `legend_below` columns under the panels
        # scaled down from the side legends (the user, 2026-12-08: "the legend can be relatively scaled down")
        # as many columns as fit the figure's width, at most `legend_below` (narrow per-model figures wrap)
        ncol = p["legend_below"]
        while True:
            legend = fig.legend(handles, labels, loc="outside lower center", ncol=ncol,
                                **{**LEGEND, **LEGEND_BELOW,
                                   **({"fontsize": p.get("legend_size") or small} if small else {})})
            fig.draw_without_rendering()
            wide = legend.get_window_extent(fig.canvas.get_renderer()).width / fig.bbox.width
            if wide <= 0.98 or ncol == 1:
                break
            legend.remove()
            ncol -= 1
        if not p.get("subtitle_below"):
            # the x label once, centred under every panel (the user, 2026-12-08: "this can move to be ONCE ...
            # taking horizontal space"): lay out, freeze, then move the first panel's label to the middle
            fig.draw_without_rendering()
            fig.set_layout_engine("none")
            first, last = x_ax.get_position(), axes[len(p["panels"]) - 1].get_position()
            mid = (first.x0 + last.x1) / 2
            renderer = fig.canvas.get_renderer()
            label = x_ax.xaxis.label
            top = label.get_window_extent(renderer).y1
            x_ax.xaxis.set_label_coords((mid - first.x0) / first.width,
                                        x_ax.transAxes.inverted().transform((0, top))[1])
    elif p.get("legend_top"):   # above the panels, in as few rows as fit: the panels take the whole width
        legend_top(fig, handles, labels, **({"fontsize": p["legend_size"]} if p.get("legend_size") else {}))
    else:
        legend_side(fig, handles, labels)
    if not p.get("legend_below"):
        # "Workers" centred under the panels, not under the whole figure with its side legend (the user, 2026-12-08:
        # it sat off to the left): lay out, freeze, then move it to the panels' middle
        fig.draw_without_rendering()
        fig.set_layout_engine("none")
        boxes = [ax.get_position() for ax in axes]
        x_label.set_x((min(b.x0 for b in boxes) + max(b.x1 for b in boxes)) / 2)
    if p.get("y_ticks_emph"):
        emphasize_y_ticks(fig, axes, small)
    if p.get("watermarks"):
        place_watermarks(fig, [(ax, next((ROLE_OF[s["key"]] for s in pn.get("series", []) if s["key"] in ROLE_OF),
                                         "regulator")) for ax, pn in zip(axes, p["panels"]) if not pn.get("not_run")])
    return fig
