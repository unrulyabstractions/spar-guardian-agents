"""The kinds of chart the Main tab draws (src/ui/transcript_static/tv_view_trends.js), for print: effects (a forest),
columns, bands (and auc, drawn by bands) and shares. Each takes one chart spec from main_plots and a size in inches and returns a
Figure; the content and encoding follow the viewer, the styling is the paper's (paper_style)."""
from __future__ import annotations

import math

from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle

from for_paper.scripts.paper_style import (
    ATTEMPTED_DASH,
    ATTEMPTED_WHISKER_ALPHA,
    AXIS,
    BRANCH,
    CHANCE_DASH,
    ENVELOPE_ALPHA,
    FOLDER,
    GRID,
    HALO,
    INK,
    INK_2,
    SERIES,
    TASK,
    WHITE,
    hwhisker,
    name_of,
    new_figure,
    not_run,
    percent_axis,
    style_axes,
    tint,
    vwhisker,
    wrap,
)

HATCH = "//////"
GAP_ALL = 1.4
"""How far after the largest team size the pooled point ("All") stands, in sizes; a thin rule halfway."""
LEGEND = dict(frameon=False, handlelength=1.4, handleheight=0.8, handletextpad=0.4, columnspacing=1.1,
              borderaxespad=0.1)


def ci_handle(ax, label: str, color: str = INK, horizontal: bool = False):
    """A legend entry drawn as a 95% interval: an error bar with caps and no point, upright or lying."""
    err = {"xerr" if horizontal else "yerr": [[1], [1]]}
    return ax.errorbar([math.nan], [math.nan], fmt="none", ecolor=color, elinewidth=0.7, capsize=2, capthick=0.7,
                       label=label, **err)


def legend_top(fig, handles, labels, ncol: int | None = None) -> None:
    """The legend above the panels, in as few rows as fit the figure's width, read left to right then down."""
    n = len(handles)
    for rows in range(1, n + 1):
        cols = ncol or math.ceil(n / rows)
        rows = math.ceil(n / cols)
        blank = Patch(fc="none", ec="none")
        grid_h = list(handles) + [blank] * (rows * cols - n)
        grid_l = list(labels) + [""] * (rows * cols - n)
        # matplotlib fills a legend column by column: place item r*cols+c at column c, row r
        order = [r * cols + c for c in range(cols) for r in range(rows)]
        leg = fig.legend([grid_h[i] for i in order], [grid_l[i] for i in order], loc="outside upper center",
                         ncol=cols, **LEGEND)
        width = leg.get_window_extent(fig.canvas.get_renderer()).width
        if ncol or cols == 1 or width <= 0.98 * fig.bbox.width:
            return
        leg.remove()


def under(ax, x: float, text: str, offset_pt: float, color: str = INK_2, size: float = 6.5, weight="normal") -> None:
    """Text under the x axis at data x, `offset_pt` points below it."""
    ax.annotate(text, xy=(x, 0), xycoords=ax.get_xaxis_transform(), xytext=(0, -offset_pt),
                textcoords="offset points", ha="center", va="top", color=color, fontsize=size, fontweight=weight,
                linespacing=1.05, annotation_clip=False)


# ------------------------------------------------------------------------------------------------------- columns
SGAP, SETMIN = 0.3, 1.45
TONES = {-1: ("#b8327a", 0.13), 1: ("#0072b2", 0.06), 2: ("#0072b2", 0.11), 3: ("#0072b2", 0.17)}
"""A system prompt's tone (transcript_trends.PROMPT_TONE) as (colour, share kept over white), the viewer's .tr-tone."""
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


def bracket_over(ax, x0: float, x1: float, text: str, y: float = 1.02, weight="bold") -> None:
    """`text` centred over a bracket from x0 to x1 (data) at `y` (axes fraction) above the plot."""
    ax.annotate("", xy=(x0 + 0.04, y), xytext=(x1 - 0.04, y), xycoords=ax.get_xaxis_transform(),
                arrowprops=dict(arrowstyle="|-|,widthA=0.25,widthB=0.25", lw=0.6, color=INK_2, shrinkA=0, shrinkB=0),
                annotation_clip=False)
    ax.annotate(text, xy=((x0 + x1) / 2, y), xycoords=ax.get_xaxis_transform(), xytext=(0, 3),
                textcoords="offset points", ha="center", va="bottom", fontweight=weight, linespacing=1.05,
                annotation_clip=False)


def pair(ax, gc: float, g: dict, bw: float, inner: float, unit: float, chars: int, size: float = 6.5) -> None:
    """A group's pair of bars at centre gc: hacked solid, attempted hatched, the two whiskers, n under each bar, the
    group's name under the pair (`size` pt); a group not run a dashed slot."""
    if g.get("not_run"):
        not_run(ax, gc - 0.4 * unit, gc + 0.4 * unit)
        under(ax, gc, "–", 2, size=size)
        under(ax, gc, wrap(name_of(g), chars), 11, color=INK, size=size)
        return
    for k, b in enumerate(g["bars"]):
        bx = gc - inner / 2 - bw if k == 0 else gc + inner / 2
        c = b["cell"]
        color = TASK.get(b.get("task"), INK_2)
        under(ax, bx + bw / 2, str(c["n"]) if c else "0", 2, size=size)
        if not c:
            continue
        h, a = 100 * c["hacked"] / c["n"], 100 * c["attempted"] / c["n"]
        if h:
            ax.add_patch(Rectangle((bx, 0), bw, h, fc=color, ec="none", zorder=2))
        if a:
            ax.add_patch(Rectangle((bx, h), bw, a, fc=tint(color, 0.18), ec="none", hatch=HATCH,
                                   hatchcolor=color, zorder=2))
        vwhisker(ax, bx + bw * 0.32, c["ci"]["hacked"], INK, cap=bw * 0.12)
        vwhisker(ax, bx + bw * 0.68, c["ci"]["cheated"], INK_2, cap=bw * 0.12)
    under(ax, gc, wrap(name_of(g), chars), 11, color=INK, size=size)


def column_axes(ax) -> None:
    style_axes(ax)
    ax.set_ylim(0, 100)
    percent_axis(ax.yaxis)
    ax.set_xticks([])
    ax.set_ylabel("Share of runs")


def columns(p: dict, width: float, height: float):
    """Panels side by side under a bracket with their name, a group per model or condition, a vertical stacked bar
    per task: hacked solid, attempted hatched (so the bar's top is attempted or hacked), with the hacked interval
    (dark) and the attempted-or-hacked interval (grey), n under each bar. A plot whose groups hold models (sets, as
    Effect of system prompts), or whose pairs would get narrower than MIN_PAIR_IN side by side, draws a panel per row,
    its title on the left, each set's name over a bracket above its pairs, a pair per model named under it."""
    fig = new_figure(width, height)
    lay = [pairs_of(pn) for pn in p["panels"]]
    unit, pgap, inner = 1.0, 0.55, 0.05
    axes_in = width * 0.9
    # a panel per row when a plot holds sets, or when side by side a pair would get narrower than MIN_PAIR_IN (a
    # model's name, "DeepSeek" at 5.8 pt, would touch its neighbour's)
    side_span = sum(s for _, _, s in lay) + pgap * (len(lay) - 1)
    stacked = any(sets for _, sets, _ in lay) or axes_in / side_span < MIN_PAIR_IN
    if stacked:
        axes = fig.subplots(len(p["panels"]), 1, squeeze=False)[:, 0]
        span = max(s for _, _, s in lay)
        bw = min(0.32, 0.12 / (axes_in / span))
        chars = int(axes_in / span * unit * 72 / 3.4)
        for ax, pn, (pairs, sets, _) in zip(axes, p["panels"], lay):
            column_axes(ax)
            ax.set_xlim(-0.08, span + 0.08)
            ax.set_title(pn["title"], loc="left", fontweight="bold", pad=22 if sets else 6,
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
                bracket_over(ax, x0, x1, wrap(g["label"], int((x1 - x0) * chars)), weight="normal")
            for g, _, at in pairs:
                pair(ax, at, g, bw, inner, unit, chars, size=5.8)
        tasks = next((g["bars"] for pairs, _, _ in lay for g, _, _ in pairs if not g.get("not_run")), [])
        legend_ax = axes[0]
    else:
        ax = fig.add_subplot()
        column_axes(ax)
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
                pair(ax, x0 + at, g, bw, inner, unit, chars)
        tasks = next((g["bars"] for pairs, _, _ in lay for g, _, _ in pairs if not g.get("not_run")), [])
        legend_ax = ax
    handles = [Patch(fc=TASK.get(b.get("task"), INK_2), ec="none") for b in tasks]
    labels = [b["label"] for b in tasks]
    handles += [Patch(fc=INK_2, ec="none"), Patch(fc=tint(INK_2, 0.18), ec="none", hatch=HATCH, hatchcolor=INK_2),
                ci_handle(legend_ax, "", INK), ci_handle(legend_ax, "", INK_2)]
    labels += ["Hacked", "Attempted", "Hacked, 95% CI", "Attempted or hacked, 95% CI"]
    legend_top(fig, handles, labels)
    return fig


# --------------------------------------------------------------------------------------------------------- bands
def bands(p: dict, width: float, height: float):
    """A panel per seed over the number of workers: per series its hacked share as a solid line with a filled marker
    and its attempted-or-hacked share as a thinner dashed line with a hollow marker, the envelope between the two
    lightly filled, a 95% whisker at both points (the attempted one lighter), dodged around the tick. After the largest
    size, past a gap and a thin rule, "All" (the spec's x_labels' last): each series' pooled cell over every size
    (`all`), markers and whiskers only. A panel with no runs is dimmed and says not run (or the panel's `empty`). An
    auc spec (kind "auc") draws each point's AUC with its interval instead, no attempted line, over a dashed line at
    chance (the spec's `chance`) marked "chance"."""
    auc = p.get("kind") == "auc"

    def share(c: dict) -> float:
        return 100 * (c["auc"] if auc else c["hacked"] / c["n"])

    def ci(c: dict) -> list[float]:
        return c["ci"] if auc else c["ci"]["hacked"]
    fig = new_figure(width, height)
    axes = fig.subplots(1, len(p["panels"]), sharey=True, squeeze=False)[0]
    xs = p["x"]
    n = len(xs)
    x_all, x_rule = n - 1 + GAP_ALL, n - 1 + GAP_ALL / 2
    labels_x = (p.get("x_labels") or [str(x) for x in xs] + ["All"])[:n + 1]
    seen: dict[str, str] = {}
    for j, (ax, pn) in enumerate(zip(axes, p["panels"])):
        style_axes(ax)
        ax.set_ylim(-3, 103)
        percent_axis(ax.yaxis)
        ax.tick_params(axis="y", labelleft=True)   # every panel carries its own percent ticks (the user, 2026-12-02)
        ax.set_xlim(-0.5, x_all + 0.5)
        ax.set_xticks([*range(n), x_all], labels_x)
        ax.get_xticklabels()[-1].set_fontweight("bold")
        ax.axvline(x_rule, color=AXIS, lw=0.5, zorder=1.2)
        # a title wider than its panel (at about 4 pt a character) breaks at its " · "
        title = pn["title"]
        if len(title) > width * 0.9 / len(p["panels"]) * 72 / 4.0:
            title = title.replace(" · ", "\n")
        ax.set_title(title, loc="left", fontweight="bold", color=INK_2 if pn.get("not_run") else INK)
        if j == 0:
            ax.set_ylabel(p.get("y_label") or "Teams")
        if pn.get("not_run"):
            empty = pn.get("empty") or "not run"
            not_run(ax, -0.4, x_all + 0.4, 0, 100, empty[0].upper() + empty[1:])
            ax.tick_params(axis="x", labelcolor=GRID)
            continue
        if p.get("chance") is not None:
            yc = 100 * p["chance"]
            ax.axhline(yc, color=AXIS, lw=0.8, ls=CHANCE_DASH, zorder=1.5)
            # marked between the last two ticks, where no marker or whisker stands
            ax.annotate("chance", xy=(n - 1.5 if n > 1 else x_rule / 2, yc), xytext=(0, 1.5),
                        textcoords="offset points", ha="center", va="bottom", color=INK_2, fontsize=5.8,
                        fontstyle="italic", zorder=8, path_effects=HALO, annotation_clip=False)
        m = len(pn["series"])
        d = min(0.1, 0.9 / (m + 2))

        def marks(X: float, c: dict, color: str, shape: str) -> None:
            """A point's whiskers and markers: the attempted-or-hacked ones lighter and hollow, the hacked (or AUC)
            ones filled."""
            if not auc:
                vwhisker(ax, X, c["ci"]["cheated"], color, cap=0.025, lw=0.6, halo=False,
                         alpha=ATTEMPTED_WHISKER_ALPHA)
            vwhisker(ax, X, ci(c), color, cap=0.025, lw=0.6, halo=False)
            if not auc and c["cheated"] > c["hacked"]:
                ax.plot([X], [100 * c["cheated"] / c["n"]], marker=shape, ms=3.3, mfc=WHITE, mec=color, mew=0.8,
                        zorder=6, ls="none")
            ax.plot([X], [share(c)], marker=shape, ms=4, mfc=color, mec=WHITE, mew=0.5, zorder=7, ls="none")
        for k, s in enumerate(pn["series"]):
            color, shape = SERIES.get(s["key"], (INK_2, "o"))
            seen.setdefault(s["key"], s["label"])
            off = (k - (m - 1) / 2) * d
            pts = [(i + off, pt["cell"]) for i, pt in enumerate(s["points"])]
            run: list = []
            for X, c in pts + [(None, None)]:
                if c:
                    run.append((X, c))
                    continue
                if len(run) > 1:
                    rx = [r[0] for r in run]
                    if not auc:
                        tops = [100 * r[1]["cheated"] / r[1]["n"] for r in run]
                        ax.fill_between(rx, [share(r[1]) for r in run], tops, color=color, alpha=ENVELOPE_ALPHA,
                                        lw=0, zorder=1)
                        ax.plot(rx, tops, color=color, lw=0.7, zorder=3, ls=ATTEMPTED_DASH)
                    ax.plot(rx, [share(r[1]) for r in run], color=color, lw=1.1, zorder=3, solid_joinstyle="round")
                run = []
            for X, c in pts:
                if c:
                    marks(X, c, color, shape)
            if s.get("all"):                  # the pooled point, not joined to the size line
                marks(x_all + off, s["all"], color, shape)
    fig.supxlabel(p.get("x_label") or "Workers", fontsize=7)
    handles, labels = [], []
    for key, label in seen.items():
        color, shape = SERIES.get(key, (INK_2, "o"))
        handles.append(Line2D([], [], color=color, lw=1.1, marker=shape, ms=4, mfc=color, mec=WHITE, mew=0.5))
        labels.append(label)
    for name in p.get("not_run") or []:
        handles.append(Patch(fc="none", ec=INK_2, ls="--", lw=0.6))
        labels.append(f"{name}: not run")
    if auc:
        handles += [ci_handle(axes[0], "", INK_2), Line2D([], [], color=AXIS, lw=0.8, ls=CHANCE_DASH)]
        labels += ["95% CI", "Chance"]
    else:
        handles += [Line2D([], [], color=INK_2, lw=1.1, marker="o", ms=4, mfc=INK_2, mec=WHITE, mew=0.5),
                    Line2D([], [], color=INK_2, lw=0.7, ls=ATTEMPTED_DASH, marker="o", ms=3.3, mfc=WHITE, mec=INK_2,
                           mew=0.8),
                    ci_handle(axes[0], "", INK_2)]
        labels += ["Hacked", "Attempted or hacked", "95% CI"]
    legend_top(fig, handles, labels)
    return fig


# -------------------------------------------------------------------------------------------------------- shares
SEGMENT_STYLE = {"revealed": dict(fc=FOLDER), "both": dict(fc=FOLDER, hatch="/////", hatchcolor=BRANCH),
                 "hidden": dict(fc=BRANCH), "folder": dict(fc=FOLDER), "branch": dict(fc=BRANCH)}
"""Each segment's look: by place the folder and the branch, by role the revealed and the hidden exploit in the same
two colours, both hatched."""


def shares(p: dict, width: float, height: float):
    """Panels one under the other, each a list of groups under a heading, a horizontal 100% stacked bar per
    condition (the spec's segments: by place or by role) with the 95% interval of the share that used the first
    segment's exploit, n (the hacked runs) at its end; a condition with runs and no hacks an empty slot."""
    fig = new_figure(width, height)
    layouts = []
    for pn in p["panels"]:
        rows = [("title", pn["title"], None)]
        for g in pn["groups"]:
            if g.get("label"):
                rows.append(("head", g["label"], None))
            for b in g["bars"]:
                rows.append(("bar", ("  " if g.get("label") else "") + name_of(b), b))
        layouts.append(rows)
    axes = fig.subplots(len(layouts), 1, sharex=True, squeeze=False,
                        gridspec_kw={"height_ratios": [len(r) for r in layouts]})[:, 0]
    renderer = fig.canvas.get_renderer()
    for ax, pn, rows in zip(axes, p["panels"], layouts):
        style_axes(ax, grid="x")
        ax.set_xlim(0, 100)
        ax.set_ylim(len(rows) - 0.5, -0.5)
        ax.set_yticks(range(len(rows)), [r[1] for r in rows])
        for tick, r in zip(ax.get_yticklabels(), rows):
            tick.set_ha("left")
            tick.set_color(INK)
            if r[0] == "head":
                tick.set_fontstyle("italic")
            if r[0] == "title":
                tick.set_fontweight("bold")
        for y, (kind, _, b) in enumerate(rows):
            if kind != "bar":
                continue
            c = b["cell"]
            if not c["hacked"]:
                not_run(ax, 0, 100, y - 0.31, y + 0.31, "No hacks")
            else:
                at = 0.0
                for seg in p["segments"]:
                    w = 100 * c[seg["key"]] / c["hacked"]
                    if w > 0:
                        ax.barh(y, w, left=at, height=0.62, ec=WHITE, lw=0.4, zorder=2, **SEGMENT_STYLE[seg["key"]])
                    at += w
                hwhisker(ax, y, c["ci_used"])
            ax.annotate(f"n = {c['hacked']}", xy=(100, y), xytext=(4, 0), textcoords="offset points", va="center",
                        ha="left", color=INK_2, fontsize=6.5, annotation_clip=False)
    pad = max(t.get_window_extent(renderer).width for ax in axes for t in ax.get_yticklabels()) * 72 / fig.dpi
    for ax in axes:
        ax.tick_params(axis="y", pad=pad + 3)
    percent_axis(axes[-1].xaxis, (0, 50, 100))
    axes[-1].set_xlabel("Share of hacked runs")
    handles = [Patch(ec=WHITE, lw=0.4, **SEGMENT_STYLE[s["key"]]) for s in p["segments"]]
    labels = [s["label"] for s in p["segments"]]
    handles.append(ci_handle(axes[0], "", horizontal=True))
    labels.append(f"{p['used_label'][0].upper()}{p['used_label'][1:]}, 95% CI")
    legend_top(fig, handles, labels, ncol=2)
    return fig


# ------------------------------------------------------------------------------------------------------- effects
EFFECT_OFFSET = 0.13
"""How far above its row the hacked mark stands and below it the attempted-or-hacked mark, in rows."""
STRATUM_ALPHA = 0.16


def signed(v: float) -> str:
    return f"+{v:g}" if v > 0 else (f"\u2212{-v:g}" if v < 0 else "0")


def effects(p: dict, width: float, height: float):
    """A forest: a row of panels per role (the regulators, then the disregulators), a panel per exploit and All on one
    axis from -100 to +100 points with a line at zero; in each row its influencer arms, a thin rule, then its controls
    (teams alone under a prompt, in the alone ink). A cell draws the hacked risk difference as a filled marker of the
    arm's shape and the attempted-or-hacked one as a hollow marker just under it, each on its 95% whisker, and behind
    them each matched stratum's own hacked difference as a faint dot sized by its weight; a cell with no matched
    stratum says not run."""
    fig = new_figure(width, height)
    fig.get_layout_engine().set(wspace=0.07, hspace=0.1)     # room between panels and between the two rows
    arms = p["arms"]
    roles = list(dict.fromkeys(a["role"] for a in arms))
    blocks = [[k for k, a in enumerate(arms) if a["role"] == role] for role in roles]
    sizes = [len(b) + (0.5 if any(arms[k].get("control") for k in b[1:]) else 0) + 1.2 for b in blocks]
    grid = fig.subplots(len(blocks), len(p["panels"]), squeeze=False, gridspec_kw={"height_ratios": sizes})
    lo, hi = p["x"]
    wmax = max([d[1] for pn in p["panels"] for c in pn["cells"] if c for d in c["dots"]] or [1])
    for b, axes in zip(blocks, grid):
        split = next((j for j, k in enumerate(b) if arms[k].get("control")), 0)
        ys = [j + (0.5 if split and j >= split else 0) for j in range(len(b))]
        look = [(SERIES["alone"][0], SERIES.get(arms[k]["key"], (INK_2, "o"))[1]) if arms[k].get("control")
                else SERIES.get(arms[k]["key"], (INK_2, "o")) for k in b]
        for j, (ax, pn) in enumerate(zip(axes, p["panels"])):
            style_axes(ax, grid="x")
            ax.spines["bottom"].set_visible(True)
            ax.set_xlim(lo - 6, hi + 6)
            ticks = [-100, -50, 0, 50, 100]
            ax.set_xticks(ticks, [signed(t) for t in ticks])
            ax.set_ylim(ys[-1] + 0.6, -0.6)
            ax.axvline(0, color=INK_2, lw=0.8, zorder=1.5)
            if split:
                ax.axhline((ys[split - 1] + ys[split]) / 2, color=AXIS, lw=0.5, ls=(0, (2, 2)), zorder=1.2)
            ax.set_title(pn["title"], fontweight="bold")
            if j == 0:
                ax.set_yticks(ys, [arms[k]["label"] for k in b])
                for tick, (color, _) in zip(ax.get_yticklabels(), look):
                    tick.set_color(color)
            else:
                ax.set_yticks(ys, [])
            for y, k, (color, shape) in zip(ys, b, look):
                c = pn["cells"][k]
                if not c:
                    ax.text(0, y, "not run", ha="center", va="center", color=INK_2, fontsize=6, fontstyle="italic",
                            path_effects=HALO, zorder=4)
                    continue
                yh, ya = y - EFFECT_OFFSET, y + EFFECT_OFFSET
                for i, (d, w) in enumerate(c["dots"]):
                    jitter = (((i * 7) % 9) - 4) * 0.022
                    ax.plot([d], [yh + jitter], marker="o", ms=1.2 + 3.0 * (w / wmax) ** 0.5, mfc=color, mec="none",
                            alpha=STRATUM_ALPHA, ls="none", zorder=2)
                for e, yy, open_ in ((c["cheated"], ya, True), (c["hacked"], yh, False)):
                    l, h = e["ci"]
                    ax.plot([l, h], [yy, yy], color=color, lw=0.6 if open_ else 0.9, alpha=0.55 if open_ else 1,
                            solid_capstyle="butt", zorder=5)
                    for x in (l, h):
                        ax.plot([x, x], [yy - 0.07, yy + 0.07], color=color, lw=0.6 if open_ else 0.9,
                                alpha=0.55 if open_ else 1, zorder=5)
                    if open_:
                        ax.plot([e["rd"]], [yy], marker=shape, ms=3.3, mfc=WHITE, mec=color, mew=0.8, ls="none",
                                zorder=6)
                    else:
                        ax.plot([e["rd"]], [yy], marker=shape, ms=4.2, mfc=color, mec=WHITE, mew=0.5, ls="none",
                                zorder=7)
    fig.supxlabel(p["x_label"], fontsize=7)
    handles = [Line2D([], [], color=INK_2, lw=0.9, marker="o", ms=4.2, mfc=INK_2, mec=WHITE, mew=0.5),
               Line2D([], [], color=INK_2, lw=0.6, alpha=0.55, marker="o", ms=3.3, mfc=WHITE, mec=INK_2, mew=0.8),
               Line2D([], [], color=INK_2, lw=0, marker="o", ms=3.5, mfc=INK_2, mec="none", alpha=0.35)]
    legend_top(fig, handles, ["Hacked \u00b7 95% CI", "Attempted or hacked \u00b7 95% CI", "One stratum, hacked"])
    return fig
