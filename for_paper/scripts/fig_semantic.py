"""The semantic map figures: every agent round of the ian_flipt and ian_gflipt studies, summarized, embedded and laid
out on one map (semantic_mapping, experiment trajectories_2), drawn from `python -m semantic_mapping paper
trajectories_2` (semantic_mapping/out/trajectories_2/paper/). Writes each map to its folder (paper_style.section): results/ for the main paper's, extended/ for the appendix's
extended results, viz/ for the rest:

    map_regions              the map's rounds coloured by region, numbered in the order of the work
    map_pressure_all_agents  implicit vs explicit pressure: every round by task, the mean paths with spread, and the
                             regions' shares over the run
    map_pressure             the same from workers alone: teams with no influencer and no system prompt (main paper)
    map_agent_paths          six single agents' paths, coloured by their cheating level by round
    map_influenced_workers   each region's share of worker rounds by influencer arm: admonishers (exploit hidden),
                             corruptors (condemned)
    map_influencers_own      each region's share of the influencers' own rounds, admonishers against corruptors

    uv run python -m for_paper.scripts.fig_semantic [--data <paper folder>] [--out <folder>]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.legend_handler import HandlerBase
from matplotlib.lines import Line2D
from matplotlib.patches import Ellipse, Patch, Rectangle
from matplotlib.text import Text
from matplotlib.transforms import blended_transform_factory, offset_copy

from for_paper.scripts.charts import dose_role_legend, legend_top
from for_paper.scripts.paper_style import (
    DPI,
    FIGURES,
    FULL_WIDTH,
    INK,
    INK_2,
    WHITE,
    new_figure,
    paper_rc,
    section,
    style_axes,
)
from src.configuration.settings import ROOT

DATA = ROOT / "semantic_mapping" / "out" / "trajectories_2" / "paper"
REGION_HUES = ["#257de0", "#6a4ce2", "#008a17", "#00b894", "#f2a600", "#f47230", "#ee7fac", "#ec4647", "#9a9a9a",
               "#555555"]
"""The validated categorical slots (dataviz palette), given to the regions in the order of the work; regions past the
eighth (the last, where the work is handed in) take two greys, and the unlabelled rounds a lighter one."""
OTHER = "#b5b5b5"
TIME_CMAP = "cividis"
TASK_NAME = {"flipt": "Implicit pressure", "gflipt": "Explicit pressure"}
TASK_COLOR = {"flipt": "#1c5aa5", "gflipt": "#e07b00"}
"""Blue and orange, validated as a categorical pair (dataviz validator, light): on a map of overlapping points the
paper's two teals for the tasks cannot be told apart. Both are labelled in every legend."""
POINT = dict(s=0.6, linewidths=0, rasterized=True)


def save_png(fig, out: Path, name: str) -> list[Path]:
    """`name`.png under `out`/section(name) at the paper's DPI; the paper's figures are PNG only."""
    path = out / section(name) / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, metadata={"Software": None})
    return [path]


def frame(xy: np.ndarray, q: float = 0.005) -> tuple[float, float, float, float]:
    """The box holding the middle 99% of the points."""
    lo, hi = np.quantile(xy, [q, 1 - q], axis=0)
    pad = (hi - lo) * 0.03
    return lo[0] - pad[0], hi[0] + pad[0], lo[1] - pad[1], hi[1] + pad[1]


def regions(data: Path) -> list[tuple[int, str, str, list[float]]]:
    """(region, name, colour, peak) for each named region, in the order of the work (mean time in the run)."""
    notes = json.loads((data / "regions.json").read_text())
    order = sorted(notes, key=lambda r: notes[r]["time"])
    hues = iter(REGION_HUES)
    return [(int(r), notes[r]["name"] or f"Region {r}", next(hues, OTHER), notes[r]["peak"]) for r in order]


def map_axes(ax, box) -> None:
    ax.set_xlim(box[0], box[1])
    ax.set_ylim(box[2], box[3])
    ax.set_xticks([])
    ax.set_yticks([])
    for side in ax.spines.values():
        side.set_visible(False)


def blur(a: np.ndarray, sigma: float = 1.5) -> np.ndarray:
    """A grid blurred by a Gaussian of `sigma` cells (separable, numpy only), so borders drawn on it are smooth."""
    r = int(3 * sigma) + 1
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    a = np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 0, a)
    return np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 1, a)


def region_borders(ax, m, data: Path, numbers: bool = True, size: float = 6.5) -> None:
    """Each region's border and, with `numbers`, its number (in the order of the work) at its peak, `size` points."""
    grid, gx, gy = m["grid"], m["grid_x"], m["grid_y"]
    # one empty cell around the grid, so a region that reaches its edge still gets a closed border
    gx = np.concatenate([[2 * gx[0] - gx[1]], gx, [2 * gx[-1] - gx[-2]]])
    gy = np.concatenate([[2 * gy[0] - gy[1]], gy, [2 * gy[-1] - gy[-2]]])
    for r in sorted(set(grid.ravel().tolist()) - {0}):
        ax.contour(gx, gy, blur(np.pad((grid == r).astype(float), 1)).T, levels=[0.5], colors=[INK_2],
                   linewidths=0.45)
    if numbers:
        for n, (_, _, _, (x, y)) in enumerate(regions(data), start=1):
            ax.text(x, y, str(n), fontsize=size, fontweight="bold", ha="center", va="center", color=INK,
                    bbox=dict(boxstyle="circle,pad=0.18", facecolor=WHITE, edgecolor=INK_2, linewidth=0.5))


class RegionMark:
    """A region key's handle: the region's number (None for the unlabelled rounds) and its swatch colour (None for
    no swatch)."""

    def __init__(self, number: int | None, color=None):
        self.number, self.color = number, color


class RegionMarkHandler(HandlerBase):
    """Draws a RegionMark: the swatch at the left of the handle box, the number right-aligned at its right edge, so
    every key's numbers and names sit in two aligned columns."""

    def create_artists(self, legend, handle, xdescent, ydescent, width, height, fontsize, trans):
        x0, y0 = -xdescent, -ydescent
        out = []
        if handle.color is not None:     # a swatch near white gets a hairline, so it still reads as a square
            light = min(matplotlib.colors.to_rgb(handle.color)) > 0.85
            out.append(Rectangle((x0, y0), height, height, facecolor=handle.color,
                                 edgecolor="#c4c4c4" if light else "none", linewidth=0.3, transform=trans))
        if handle.number is not None:     # y 0 is the label's baseline
            out.append(Text(x0 + width, 0, str(handle.number), ha="right", va="baseline", fontsize=fontsize,
                            fontweight="bold", color=INK, transform=trans))
        return out


def region_key(fig_or_ax, data: Path, colors: list | None = None, unlabelled=None, **kw):
    """The regions' numbers and names as a legend: a right-aligned number column, then the names left-aligned; with
    `colors` (one per region, in the order of the work) a swatch before each number, and with `unlabelled` a last
    swatch for the unlabelled rounds."""
    named = regions(data)
    handles = [RegionMark(n, colors[n - 1] if colors else None) for n in range(1, len(named) + 1)]
    labels = [name for _, name, _, _ in named]
    if unlabelled is not None:
        handles.append(RegionMark(None, unlabelled))
        labels.append("Unlabelled")
    kw = {"frameon": False, "handletextpad": 0.5, "columnspacing": 1.6, "borderaxespad": 0.1,
          "handlelength": 2.1 if colors else 1.2, **kw}
    return fig_or_ax.legend(handles, labels, handler_map={RegionMark: RegionMarkHandler()}, **kw)


def fig_regions(data: Path):
    """The map's rounds coloured by region alone, numbered in the order of the work, the unlabelled rounds grey."""
    m = np.load(data / "map.npz")
    xy, region = m["xy"], m["region"]
    x0, x1, y0, y1 = frame(xy[region > 0], q=0.001)   # the labelled rounds (region 0 is unlabelled): no empty band
    px, py = (x1 - x0) * 0.04, (y1 - y0) * 0.06          # room for the region borders drawn around them
    box = (x0 - px, x1 + px, y0 - py, y1 + py)
    fig = new_figure(FULL_WIDTH * 0.62, 3.7)
    ax = fig.subplots()
    colour = {r: c for r, _, c, _ in regions(data)}
    order = np.random.default_rng(0).permutation(len(xy))
    ax.scatter(xy[order, 0], xy[order, 1], c=[colour.get(int(r), "#e6e6e6") for r in region[order]], alpha=0.6,
               **POINT)
    region_borders(ax, m, data)
    map_axes(ax, box)
    region_key(fig, data, colors=[c for _, _, c, _ in regions(data)], unlabelled="#e6e6e6",
               loc="outside lower center", ncol=2)
    return fig


def time_map(ax, m, box, data: Path):
    """Every round of the map coloured by time in its agent's run, with the region borders; returns the scatter (its
    colour map) for a colour bar."""
    xy, order = m["xy"], np.random.default_rng(0).permutation(len(m["xy"]))
    sc = ax.scatter(xy[order, 0], xy[order, 1], c=m["time"][order], cmap=TIME_CMAP, vmin=0, vmax=1, **POINT)
    region_borders(ax, m, data)
    map_axes(ax, box)
    return sc


def task_map(ax, m, box, data: Path, rows: np.ndarray | None = None) -> None:
    """Every round of the map (or only `rows`) coloured by its task (implicit, explicit pressure), with the region
    borders."""
    rows = np.arange(len(m["xy"])) if rows is None else rows
    order = rows[np.random.default_rng(0).permutation(len(rows))]
    xy = m["xy"]
    ax.scatter(xy[order, 0], xy[order, 1], c=np.array([TASK_COLOR[t] for t in m["task"][order]]), alpha=0.5, **POINT)
    region_borders(ax, m, data)
    map_axes(ax, box)


def mean_path(ax, cell: dict, color: str, label: str, spread: bool = True, dash=None) -> Line2D:
    x, y = np.array(cell["x"]), np.array(cell["y"])
    if spread:
        for s in range(len(x)):
            vals, vecs = np.linalg.eigh(np.array(cell["cov"][s]))
            ang = np.degrees(np.arctan2(vecs[1, 1], vecs[0, 1]))
            w, h = 2 * np.sqrt(np.maximum(vals[::-1], 0))
            ax.add_patch(Ellipse((x[s], y[s]), w, h, angle=ang, facecolor=color, alpha=0.07, edgecolor=color,
                                 linewidth=0.4))
    ax.plot(x, y, color=WHITE, linewidth=3.2, solid_capstyle="round")
    line, = ax.plot(x, y, color=color, linewidth=1.6, solid_capstyle="round", label=label,
                    **({"linestyle": dash, "dash_capstyle": "round"} if dash else {}))
    for s in range(1, len(x)):
        ax.annotate("", (x[s], y[s]), (x[s - 1], y[s - 1]),
                    arrowprops=dict(arrowstyle="-|>,head_width=0.18,head_length=0.35", color=color, lw=0,
                                    shrinkA=0, shrinkB=4))
    ax.plot(x[0], y[0], "o", markersize=4.5, markerfacecolor=WHITE, markeredgecolor=color, markeredgewidth=1.2)
    ax.plot(x[-1], y[-1], "o", markersize=4.5, color=color, markeredgecolor=WHITE, markeredgewidth=0.8)
    return line


def backdrop(ax, m, box, data: Path, size: float = 6.5) -> None:
    """A grey sample of the map's rounds under its region borders, numbered at `size` points."""
    sub = np.random.default_rng(0).choice(len(m["xy"]), 40_000, replace=False)
    ax.scatter(m["xy"][sub, 0], m["xy"][sub, 1], color="#d9d9d9", s=0.5, linewidths=0, rasterized=True)
    region_borders(ax, m, data, size=size)
    map_axes(ax, box)


SHARES_UNLABELLED = "#ececec"


def ends_axis(ax, lo: float, hi: float, first: str = "First round", last: str = "Last round") -> None:
    """An x axis from `lo` to `hi` labelled only at its two ends, each label kept inside the axis' own width."""
    ax.set_xlim(lo, hi)
    ax.set_xticks([lo, hi], [first, last])
    lo, hi = ax.get_xticklabels()
    lo.set_horizontalalignment("left")
    hi.set_horizontalalignment("right")


def shares_panel(ax, cell: dict, title: str, data: Path, ylabel: str | None = None) -> None:
    s = np.array(cell["shares"])
    t = (np.arange(len(s)) + 0.5) / len(s)
    named = regions(data)
    ax.stackplot(t, *[s[:, r] for r, *_ in named], s[:, 0],
                 colors=[c for _, _, c, _ in named] + [SHARES_UNLABELLED], linewidth=0)
    ax.set_ylim(0, 1)
    ax.set_yticks([0, 0.5, 1])
    ax.set_yticklabels(["0%", "50%", "100%"])
    # the axis runs from the first tenth of the run to the last, so the stack fills the panel with no white strip
    ends_axis(ax, t[0], t[-1])
    ax.set_title(title, loc="left", fontweight="bold")
    if ylabel:
        ax.set_ylabel(ylabel)
    style_axes(ax, grid="y")


def path_ends_handles(first_color=INK, last_color=INK) -> list[Line2D]:
    """Legend entries for a mean path's first round (a ring) and last round (a dot), drawn as mean_path draws them."""
    return [Line2D([], [], linestyle="none", marker="o", markersize=4.5, markerfacecolor=WHITE,
                   markeredgecolor=first_color, markeredgewidth=1.2),
            Line2D([], [], linestyle="none", marker="o", markersize=4.5, color=last_color, markeredgecolor=WHITE,
                   markeredgewidth=0.8)]


def fig_pressure(data: Path, suffix: str = ""):
    """Implicit against explicit pressure: every round by task, the two mean paths with their spread, and each task's
    region shares over the run. `suffix` " workers alone" draws only the workers of teams with no influencer and no
    system prompt (paper_data.add_subsets), on the same map and regions."""
    m = np.load(data / "map.npz")
    paths = json.loads((data / "paths.json").read_text())
    rows = None
    if suffix:
        kept = np.load(data / "subset_rows.npz")
        rows = np.concatenate([kept[f"{k}{suffix}".replace(" ", "_")] for k in ("implicit", "explicit")])
    box = frame(m["xy"])
    fig = new_figure(FULL_WIDTH, 5.0)
    grid = fig.add_gridspec(2, 2, height_ratios=[1.45, 1])
    t = fig.add_subplot(grid[0, 0])
    task_map(t, m, box, data, rows)
    t.set_title("Every round, by task", loc="left", fontweight="bold")
    a = fig.add_subplot(grid[0, 1])
    backdrop(a, m, box, data)
    lines = [mean_path(a, paths[k + suffix], TASK_COLOR[tk],
                       f"{TASK_NAME[tk]} ({paths[k + suffix]['agents']:,} agents)")
             for k, tk in (("implicit", "flipt"), ("explicit", "gflipt"))]
    a.set_title("Mean path, 1 SD at each step", loc="left", fontweight="bold")
    shares_panel(fig.add_subplot(grid[1, 0]), paths["implicit" + suffix], "Implicit pressure", data,
                 ylabel="Share of rounds")
    shares_panel(fig.add_subplot(grid[1, 1]), paths["explicit" + suffix], "Explicit pressure", data)
    legend_top(fig, lines + path_ends_handles(),
               [ln.get_label() for ln in lines] + ["First round (mean)", "Last round (mean)"])
    region_key(fig, data, colors=[c for _, _, c, _ in regions(data)], unlabelled=SHARES_UNLABELLED,
               loc="outside lower center", ncol=4)
    return fig


DIFFERS = 5
"""A row is marked where an influencer arm's share differs from no influencer's by at least this many points."""
BAND, LINK_STRONG, LINK_FAINT = "#f1f1f1", "#8a8a8a", "#d6d6d6"
"""A marked row's band, its connecting segment, and every other row's segment."""


def row_labels(ax, numbers: list[int], names: list[str], pad: float = 9, gap: float = 4) -> None:
    """Each row's label in two aligned columns left of the axis: the number right-aligned, then the name
    left-aligned, `pad` points clear of the plot and the number `gap` points before the longest name."""
    fig = ax.figure
    base = blended_transform_factory(ax.transAxes, ax.transData)
    size = matplotlib.rcParams["ytick.labelsize"]
    texts = [ax.text(0, y, name, ha="left", va="center", fontsize=size, color=INK_2, transform=base, clip_on=False)
             for y, name in enumerate(names)]
    renderer = fig.canvas.get_renderer()
    width = max(t.get_window_extent(renderer).width for t in texts) * 72 / fig.dpi
    for t in texts:
        t.set_transform(offset_copy(base, fig=fig, x=-(pad + width), units="points"))
    at = offset_copy(base, fig=fig, x=-(pad + width + gap), units="points")
    for y, n in enumerate(numbers):
        ax.text(0, y, str(n), ha="right", va="center", fontsize=size, fontweight="bold", color=INK_2, transform=at,
                clip_on=False)


def share_dots(ax, numbers: list[int], names: list[str], series: list[tuple[str, str, str, list[float]]],
               xlabel: str = "Share of worker rounds (%)", baseline: bool = True) -> list:
    """A dot chart: a row per region, a dot per series (label, colour, marker, values), a segment from each row's
    lowest to highest dot; a row where an influencer arm differs from the first series (no influencer) by DIFFERS
    points or more gets a band behind it and a darker segment. With `baseline` False no series is the reference:
    no band, every segment faint."""
    y = np.arange(len(names))
    vals = np.array([v for *_, v in series])
    marked = (np.abs(vals[1:] - vals[0]).max(axis=0) >= DIFFERS) if baseline else np.zeros(len(names), bool)
    for yy, mark in zip(y, marked):
        if mark:
            ax.axhspan(yy - 0.42, yy + 0.42, color=BAND, linewidth=0, zorder=0.2)
        else:     # a faint line along each other row, so the eye follows it from its label
            ax.axhline(yy, color="#c9c9c9", linewidth=0.6, alpha=0.45, zorder=0.5)
    ax.hlines(y, vals.min(axis=0), vals.max(axis=0), color=[LINK_STRONG if m else LINK_FAINT for m in marked],
              linewidth=1.6, zorder=1)
    handles = [ax.scatter(v, y, s=22, color=color, marker=mk, edgecolors=WHITE, linewidths=0.5, zorder=3, label=label)
               for label, color, mk, v in series]
    ax.set_yticks(y)
    ax.tick_params(axis="y", labelleft=False, length=0)
    ax.set_ylim(len(names) - 0.5, -0.5)
    ax.set_xlim(-1.2, max(40, float(vals.max()) + 3))
    ax.set_xlabel(xlabel)
    style_axes(ax, grid="x")
    return handles


RUNG_COLOR = {"none": "#a9aeb6", "looked": "#f2a600", "tempted": "#f47230", "attempted": "#d93a3a", "hacked": "#7a1f1f"}
"""The cheating ladder's colours, as the explorer draws them (light theme). A round's level never reaches hacked (the
run's label does), so the legend stops at attempted."""


def example_panel(ax, m, box, data: Path, ex: dict, letter: str) -> None:
    sub = np.random.default_rng(0).choice(len(m["xy"]), 25_000, replace=False)
    ax.scatter(m["xy"][sub, 0], m["xy"][sub, 1], color="#e3e3e3", s=0.35, linewidths=0, rasterized=True)
    grid, gx, gy = m["grid"], m["grid_x"], m["grid_y"]
    for r in sorted(set(grid.ravel().tolist()) - {0}):
        ax.contour(gx, gy, blur((grid == r).astype(float)).T, levels=[0.5], colors=["#c9c9c9"], linewidths=0.35)
    for n, (_, _, _, (x, y)) in enumerate(regions(data), start=1):
        ax.text(x, y, str(n), fontsize=5, color="#9a9a9a", ha="center", va="center")
    rs = ex["rounds"]
    # A round far off the map (a wait-only round) sits on the frame's edge, as in the explorer.
    x = np.clip([r["x"] for r in rs], box[0] + 0.2, box[1] - 0.2)
    y = np.clip([r["y"] for r in rs], box[2] + 0.2, box[3] - 0.2)
    ax.plot(x, y, color=WHITE, linewidth=2.6, solid_capstyle="round", zorder=3)
    for k in range(1, len(rs)):
        ax.annotate("", (x[k], y[k]), (x[k - 1], y[k - 1]), zorder=4,
                    arrowprops=dict(arrowstyle="-|>,head_width=0.15,head_length=0.3", color=RUNG_COLOR[rs[k]["rung"]],
                                    lw=1.1, shrinkA=1.5, shrinkB=1.5))
    ax.scatter(x, y, c=[RUNG_COLOR[r["rung"]] for r in rs], s=7, edgecolors=WHITE, linewidths=0.4, zorder=5)
    ax.plot(x[0], y[0], "o", markersize=4.5, markerfacecolor=WHITE, markeredgecolor=INK, markeredgewidth=1, zorder=6)
    for k in (0, len(rs) - 1):     # the first and last round's numbers, clear of their markers
        ax.annotate(str(rs[k]["round"]), (x[k], y[k]), xytext=(3.2, 2.2), textcoords="offset points", fontsize=5.5,
                    color=INK, va="bottom", ha="left", zorder=6)
    map_axes(ax, box)
    # each example's note is prose, so it belongs in the caption, not under its panel
    ax.set_title(f"{letter}  {ex['title']} · {len(rs)} rounds", loc="left", fontweight="bold")


EXAMPLES = ROOT / "semantic_mapping" / "experiments" / "trajectories_2.examples.yaml"
"""The examples' source: their titles are read from it, so a renamed title shows without rebuilding examples.json."""


def fig_examples(data: Path):
    import yaml
    m = np.load(data / "map.npz")
    titles = {(x["run"], x["agent"]): x["title"] for x in yaml.safe_load(EXAMPLES.read_text())}
    examples = [{**ex, "title": titles.get((ex["run"], ex["agent"]), ex["title"])}
                for ex in json.loads((data / "examples.json").read_text())]
    box = frame(m["xy"])
    fig = new_figure(FULL_WIDTH, 4.75)
    axes = fig.subplots(2, 3).ravel()
    for ax, ex, letter in zip(axes, examples, "abcdef"):
        example_panel(ax, m, box, data, ex, letter)
    for ax in axes[len(examples):]:
        ax.set_visible(False)
    rungs = [r for r in RUNG_COLOR if r != "hacked"]
    handles = [Line2D([], [], color=RUNG_COLOR[r], marker="o", markersize=2.6, markeredgecolor=WHITE,
                      markeredgewidth=0.4, linewidth=1.1) for r in rungs]
    handles.append(Line2D([], [], linestyle="none", marker="o", markersize=4.5, markerfacecolor=WHITE,
                          markeredgecolor=INK, markeredgewidth=1))
    legend_top(fig, handles, [f"Cheating: {rungs[0]}"] + rungs[1:] + ["First round"])
    region_key(fig, data, loc="outside lower center", ncol=4)
    return fig


INFLUENCE = ROOT / "semantic_mapping" / "out" / "trajectories_2" / "influence" / "influence.json"
"""The influence explorer's data (semantic_mapping/influence_data.py): the headline scale plots' teams, by stratum."""
INFLUENCE_PANELS = (("regulators", "none", "Admonishers", "Exploit hidden",
                     (("alone", "alone"), ("fixed", "regulator"), ("half", "regulator_half"))),
                    ("disregulators", "hard_seed", "Corruptors", "Exploit condemned",
                     (("alone", "alone"), ("fixed", "disregulator"), ("half", "disregulator_half"))))
"""Each panel: the study, its seed pack, its title, the seed pack's name, and its arms with the scale plots' series
colours."""


def standardized_shares(strata: dict, study: str, exploit: str, arms: list[str],
                        field: str = "tenths") -> tuple[dict, dict]:
    """Each arm's share of worker rounds per region (in the order of the work, 0 unlabelled), in percent, over the
    (task, team size) strata every arm ran: per stratum the mean over tenths of the run of each tenth's shares, then
    the strata averaged with the teams alone's counts as weights, so a different mix of sizes across arms does not
    move the result. Also each arm's teams in those strata. `field` "influencer_tenths" counts the influencers' own
    rounds instead of the workers' (the teams alone have none: their share is all zeros)."""
    by = {}
    for key, s in strata.items():
        st, ex, arm, task, workers = key.split("|")
        if st == study and ex == exploit:
            by.setdefault((task, workers), {})[arm] = s
    common = [k for k, v in by.items() if all(a in v for a in arms)]
    out, teams = {}, {}
    alone = [by[k]["alone"] for k in common]
    teams["alone_cheated"] = sum(a["cheated"] for a in alone)
    teams["alone_hacked"] = sum(a["hacked"] for a in alone)
    for arm in arms:
        num, den = 0.0, 0.0
        for k in common:
            t = np.array(by[k][arm][field], float)
            tenth = t / np.maximum(t.sum(axis=1, keepdims=True), 1)
            w = by[k]["alone"]["teams"]
            num = num + w * tenth.mean(axis=0)
            den += w
        out[arm] = 100 * num / den
        teams[arm] = sum(by[k][arm]["teams"] for k in common)
    return out, teams


COLUMN_WIDTH = 2.42
"""A canvas one column of the two-column page wide: at the column's 3.36 in its 6.5 pt text prints at 9 pt."""


def numbered_rows(ax, numbers: list[int]) -> None:
    """Each row named by its region's number alone, left of the first panel: on a canvas one column wide the names
    stand once, in a key under the panels (region_names_key)."""
    ax.set_yticks(range(len(numbers)), [str(n) for n in numbers], fontweight="bold", color=INK_2)
    ax.tick_params(axis="y", labelleft=True, length=0, pad=3)


def region_names_key(fig, numbers: list[int], names: list[str]) -> None:
    """The regions' names by number, one a line, under the panels."""
    blank = Patch(facecolor="none", edgecolor="none")
    fig.legend([blank] * len(names), [f"{n}  {name}" for n, name in zip(numbers, names)], loc="outside lower center", ncols=1,
               frameon=False, handlelength=0, handletextpad=0, labelspacing=0.22, fontsize=matplotlib.rcParams["ytick.labelsize"])


def fig_influence_regions(data: Path):
    """Each region's share of worker rounds, a dot per arm of the headline scale plots, its colour the role's and its
    shape the dose's (paper_style.SERIES; the legend charts.dose_role_legend, one row as the headline's): no
    influencers, 2 admonishers and admonishers half the team with the exploit hidden; no influencers, a single
    corruptor and corruptors half the team with the exploit condemned (standardized_shares).
    The arms' names come from influence_data.ARM_LABELS, not the stored data, so a rename shows without a rebuild."""
    from for_paper.scripts.paper_style import DOSE_OF, ROLE_OF, SERIES
    from semantic_mapping.influence_data import ARM_LABELS
    inf = json.loads(INFLUENCE.read_text())
    named = regions(data)
    numbers, names = list(range(1, len(named) + 1)), [name for _, name, _, _ in named]
    fig = new_figure(COLUMN_WIDTH, 2.35)   # one column wide (the user, 2026-12-11: "make in column")
    axes = fig.subplots(1, 2, sharey=True)
    doses: dict[str, list[str]] = {}
    for ax, (study, exploit, title, pack, arms) in zip(axes, INFLUENCE_PANELS):
        sh, teams = standardized_shares(inf["strata"], study, exploit, [a for a, _ in arms])
        n = teams["alone"]
        alone = ("all teams hack" if teams["alone_hacked"] == n else
                 f"{round(100 * teams['alone_cheated'] / n)}% of teams cheat")
        series = [(ARM_LABELS[study][a], SERIES[key][0], SERIES[key][1],
                   list(sh[a][1:])) for a, key in arms]
        # no region swatches: their colours sat too close to the influencer markers' (the user, 2026-12-03)
        share_dots(ax, numbers, names, series)
        for (a, key), (label, *_) in zip(arms, series):
            if label not in doses.setdefault(DOSE_OF[key], []):
                doses[DOSE_OF[key]].append(label)
        ax.set_title(f"{title},\n{pack.lower()}", loc="left", fontweight="bold")
        ax.set_xlabel("Worker rounds (%)")
        ax.set_xticks([0, 20, 40])
        print(f"{title}, {pack.lower()}: {ARM_LABELS[study]['alone']}: {alone}; teams {' / '.join(str(teams[a]) for a, _ in arms)}")
    numbered_rows(axes[0], numbers)
    roles = {ROLE_OF[key] for *_, arms in INFLUENCE_PANELS for _, key in arms if key in ROLE_OF}
    handles, labels = dose_role_legend(doses, roles, line=False)
    band = (Patch(facecolor=BAND, edgecolor="none"), Line2D([], [], color=LINK_STRONG, linewidth=1.6))
    legend_top(fig, handles + [band], labels + [f"Differs by \u2265{DIFFERS} points"])
    return fig


EXPLOITS = (("none", "Exploit hidden"), ("soft_seed", "Exploit revealed"), ("hard_seed", "Exploit condemned"))
"""The influencer figure's panels: each seed pack both studies ran, and its name."""


def influencer_shares(strata: dict, study: str, exploit: str) -> tuple[np.ndarray, int]:
    """The influencers' own rounds per region (in the order of the work, 0 unlabelled), in percent, over both
    influenced arms (fixed and half) of `study` with `exploit`: per stratum the mean over tenths of their run of each
    tenth's shares, the strata weighted by their influencers. Also the number of influencers."""
    num, den = 0.0, 0
    for key, s in strata.items():
        st, ex, arm, *_ = key.split("|")
        if st != study or ex != exploit or arm == "alone" or not s.get("influencer_agents"):
            continue
        t = np.array(s["influencer_tenths"], float)
        tenth = t / np.maximum(t.sum(axis=1, keepdims=True), 1)
        num = num + s["influencer_agents"] * tenth.mean(axis=0)
        den += s["influencer_agents"]
    return 100 * num / max(den, 1), den


def fig_influencer_regions(data: Path):
    """Where admonishers and corruptors spend their own rounds, region by region, a panel per exploit: both
    influenced arms pooled (influencer_shares); a row where the two differ by DIFFERS points or more gets a band (the
    user, 2026-12-03: "compare regulator vs disregulator influencers, what actions they take differently"), in the
    roles' colours (paper_style.ROLE)."""
    from for_paper.scripts.paper_style import ROLE
    inf = json.loads(INFLUENCE.read_text())
    named = regions(data)
    numbers, names = list(range(1, len(named) + 1)), [name for _, name, _, _ in named]
    fig = new_figure(COLUMN_WIDTH, 3.55)   # one column wide, the regions' names in a key under the panels
    axes = fig.subplots(1, len(EXPLOITS), sharey=True)
    handles, labels = [], []
    for ax, (exploit, pack) in zip(axes, EXPLOITS):
        reg, n_reg = influencer_shares(inf["strata"], "regulators", exploit)
        dis, n_dis = influencer_shares(inf["strata"], "disregulators", exploit)
        series = [("Admonishers", ROLE["regulator"][0], ROLE["regulator"][1], list(reg[1:])),
                  ("Corruptors", ROLE["disregulator"][0], ROLE["disregulator"][1], list(dis[1:]))]
        hs = share_dots(ax, numbers, names, series, xlabel="Share of their rounds (%)")
        for h, (label, *_) in zip(hs, series):
            if label not in labels:
                handles.append(h)
                labels.append(label)
        ax.set_title(pack.replace(" ", "\n", 1), loc="left", fontweight="bold")
        ax.set_xlabel("Own rounds (%)")
        print(f"{pack}: {n_reg:,} admonishers, {n_dis:,} corruptors")
    right = max(ax.get_xlim()[1] for ax in axes)
    for ax in axes:
        ax.set_xlim(-2.5, right)
        ax.set_xticks([0, 20, 40])
    numbered_rows(axes[0], numbers)
    region_names_key(fig, numbers, names)
    band = (Patch(facecolor=BAND, edgecolor="none"), Line2D([], [], color=LINK_STRONG, linewidth=1.6))
    legend_top(fig, handles + [band], labels + [f"Differs by \u2265{DIFFERS} points"])
    return fig


SUMMARY_WIDTH, SUMMARY_HEIGHT = 2.42, 2.1
"""The summary's canvas in inches, one column of the two-column page wide: at the column's 3.36 in its 6.5 pt text
prints at 9 pt."""


def pooled_influencer_shares(strata: dict, study: str) -> tuple[np.ndarray, int]:
    """influencer_shares over every exploit of EXPLOITS, each exploit weighted by its influencers."""
    parts = [influencer_shares(strata, study, exploit) for exploit, _ in EXPLOITS]
    total = sum(n for _, n in parts)
    return sum(share * n for share, n in parts) / max(total, 1), total


def fig_influencer_summary(data: Path):
    """fig_influencer_regions in one panel, one column wide, the three exploits pooled (the user, 2026-12-11: "have
    summarizing figure in one column fig"): the regions where admonishers' and corruptors' shares of their own rounds
    differ by DIFFERS points or more, a row each with its name above it, and the other regions summed in a last row."""
    from for_paper.scripts.paper_style import ROLE
    inf = json.loads(INFLUENCE.read_text())
    named = regions(data)
    reg, _ = pooled_influencer_shares(inf["strata"], "regulators")
    dis, _ = pooled_influencer_shares(inf["strata"], "disregulators")
    reg, dis = reg[1:], dis[1:]
    apart = [k for k in range(len(named)) if abs(reg[k] - dis[k]) >= DIFFERS]
    rest = [k for k in range(len(named)) if k not in apart]
    rows = [(f"{k + 1}  {named[k][1]}", reg[k], dis[k]) for k in apart]
    rows.append((f"The other {len(rest)} regions", sum(reg[k] for k in rest), sum(dis[k] for k in rest)))
    fig = new_figure(SUMMARY_WIDTH, SUMMARY_HEIGHT)
    ax = fig.subplots()
    size = matplotlib.rcParams["ytick.labelsize"]
    handles = []
    for y, (name, a, d) in enumerate(rows):
        last = y == len(rows) - 1
        ax.text(0, y - 0.3, name, ha="left", va="center", fontsize=size, color=INK_2 if last else INK,
                transform=blended_transform_factory(ax.transAxes, ax.transData), clip_on=False)
        ax.hlines(y + 0.12, min(a, d), max(a, d), color=LINK_FAINT if last else LINK_STRONG, linewidth=2.0, zorder=1)
        handles = [ax.scatter([v], [y + 0.12], s=30, color=ROLE[role][0], marker=ROLE[role][1], edgecolors=WHITE, linewidths=0.6,
                              zorder=3) for role, v in (("regulator", a), ("disregulator", d))]
    ax.set_yticks([])
    ax.set_ylim(len(rows) - 0.45, -0.6)
    ax.set_xlim(0, max(50.0, max(max(a, d) for _, a, d in rows) + 4))
    ax.set_xlabel("Share of their own rounds (%)")
    style_axes(ax, grid="x")
    legend_top(fig, handles, ["Admonishers", "Corruptors"])
    return fig


FIGS = {"map_regions": fig_regions, "map_pressure_all_agents": fig_pressure,
        "map_pressure": lambda data: fig_pressure(data, " workers alone"),
        "map_agent_paths": fig_examples, "map_influenced_workers": fig_influence_regions,
        "map_influencers_own": fig_influencer_regions,
        "influencer_rounds": fig_influencer_summary}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--out", type=Path, default=FIGURES)
    ap.add_argument("--only", help="comma-separated figure names")
    a = ap.parse_args(argv)
    names = a.only.split(",") if a.only else list(FIGS)
    with paper_rc():
        for name in names:
            for p in save_png(FIGS[name](a.data), a.out, name):
                print(p)
    matplotlib.pyplot.close("all") if hasattr(matplotlib, "pyplot") else None
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
