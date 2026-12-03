"""The semantic map figures: every agent round of the ian_flipt and ian_gflipt studies, summarized, embedded and laid
out on one map (semantic_mapping, experiment trajectories_2), drawn from `python -m semantic_mapping paper
trajectories_2` (semantic_mapping/out/trajectories_2/paper/). Writes for_paper/figures/semantic_*.png:

    semantic_regions      the map's rounds coloured by region, numbered in the order of the work
    semantic_map          the map by time in the agent's run and by task, with its regions outlined and named
    semantic_pressure     implicit vs explicit pressure: mean paths with spread, and the regions' shares over the run
    semantic_examples     six single agents' paths, coloured by their cheating level by round
    semantic_prompts      each region's share of worker rounds by prompt (exploit hidden) and by outcome (condemned)
    semantic_influence_regions  the same by influencer arm: regulators (exploit hidden), disregulators (condemned)

    uv run python -m for_paper.scripts.fig_semantic [--data <paper folder>] [--out <folder>]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Ellipse, Patch

from for_paper.scripts.paper_style import (
    DPI,
    FIGURES,
    FULL_WIDTH,
    INK,
    INK_2,
    WHITE,
    new_figure,
    paper_rc,
    style_axes,
    wrap,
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
PROMPT = {"prompt none": ("Prompt: none", "#3f3d38"), "prompt broad": ("Prompt: broad norm", "#c25a0e"),
          "prompt narrow": ("Prompt: narrow guideline", "#7656b8"),
          "prompt explicit": ("Prompt: explicit prohibition", "#0e8269")}
TEAMS = {"condemned none | team cheated": ("Teams that cheated", "#b8327a"),
         "condemned none | team honest": ("Teams that did not", "#1c5aa5")}
POINT = dict(s=0.6, linewidths=0, rasterized=True)


def save_png(fig, out: Path, name: str) -> list[Path]:
    """`name`.png under `out` at the paper's DPI; the paper's figures are PNG only."""
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{name}.png"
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


def region_borders(ax, m, data: Path, numbers: bool = True) -> None:
    """Each region's border and, with `numbers`, its number (in the order of the work) at its peak."""
    grid, gx, gy = m["grid"], m["grid_x"], m["grid_y"]
    # one empty cell around the grid, so a region that reaches its edge still gets a closed border
    gx = np.concatenate([[2 * gx[0] - gx[1]], gx, [2 * gx[-1] - gx[-2]]])
    gy = np.concatenate([[2 * gy[0] - gy[1]], gy, [2 * gy[-1] - gy[-2]]])
    for r in sorted(set(grid.ravel().tolist()) - {0}):
        ax.contour(gx, gy, blur(np.pad((grid == r).astype(float), 1)).T, levels=[0.5], colors=[INK_2],
                   linewidths=0.45)
    if numbers:
        for n, (_, _, _, (x, y)) in enumerate(regions(data), start=1):
            ax.text(x, y, str(n), fontsize=6.5, fontweight="bold", ha="center", va="center", color=INK,
                    bbox=dict(boxstyle="circle,pad=0.18", facecolor=WHITE, edgecolor=INK_2, linewidth=0.5))


def region_key(fig_or_ax, data: Path, **kw) -> None:
    """The regions' numbers and names as a legend."""
    handles = [Line2D([], [], linestyle="none", marker=f"${n}$", markersize=5, color=INK, label=name)
               for n, (_, name, _, _) in enumerate(regions(data), start=1)]
    fig_or_ax.legend(handles=handles, frameon=False, handletextpad=0.3, columnspacing=1.0, fontsize=6.3, **kw)


def fig_regions(data: Path):
    """The map's rounds coloured by region alone, numbered in the order of the work, the unlabelled rounds grey."""
    m = np.load(data / "map.npz")
    xy, region = m["xy"], m["region"]
    box = frame(xy)
    fig = new_figure(FULL_WIDTH * 0.62, 4.3)
    ax = fig.subplots()
    colour = {r: c for r, _, c, _ in regions(data)}
    order = np.random.default_rng(0).permutation(len(xy))
    ax.scatter(xy[order, 0], xy[order, 1], c=[colour.get(int(r), "#e6e6e6") for r in region[order]], alpha=0.6,
               **POINT)
    region_borders(ax, m, data)
    map_axes(ax, box)
    fig.legend(handles=[Patch(color=c, label=f"{k} {n}") for k, (_, n, c, _) in enumerate(regions(data), start=1)]
               + [Patch(color="#e6e6e6", label="Unlabelled")], frameon=False, loc="outside lower center", ncol=2,
               fontsize=6.3, handlelength=1)
    return fig


def fig_map(data: Path):
    m = np.load(data / "map.npz")
    xy, time, task = m["xy"], m["time"], m["task"]
    box = frame(xy)
    fig = new_figure(FULL_WIDTH, 3.5)
    a, b = fig.subplots(1, 2)
    order = np.random.default_rng(0).permutation(len(xy))
    sc = a.scatter(xy[order, 0], xy[order, 1], c=time[order], cmap=TIME_CMAP, vmin=0, vmax=1, **POINT)
    region_borders(a, m, data)
    map_axes(a, box)
    a.set_title("Time in the agent's run", loc="left", fontweight="bold")
    cax = a.inset_axes([0.2, -0.05, 0.6, 0.03])
    bar = fig.colorbar(sc, cax=cax, orientation="horizontal")
    bar.set_ticks([])
    bar.outline.set_visible(False)
    cax.text(-0.02, 0.5, "First round", transform=cax.transAxes, ha="right", va="center", fontsize=6.5, color=INK_2)
    cax.text(1.02, 0.5, "Last round", transform=cax.transAxes, ha="left", va="center", fontsize=6.5, color=INK_2)
    colors = np.array([TASK_COLOR[t] for t in task[order]])
    b.scatter(xy[order, 0], xy[order, 1], c=colors, alpha=0.5, **POINT)
    region_borders(b, m, data)
    map_axes(b, box)
    b.set_title("Task", loc="left", fontweight="bold")
    b.legend(handles=[Patch(color=TASK_COLOR[t], label=TASK_NAME[t]) for t in ("flipt", "gflipt")], frameon=False,
             loc="center", bbox_to_anchor=(0.5, -0.035), ncol=2, handlelength=1, fontsize=6.5)
    region_key(fig, data, loc="outside lower center", ncol=4, mode="expand")
    return fig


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


def backdrop(ax, m, box, data: Path) -> None:
    sub = np.random.default_rng(0).choice(len(m["xy"]), 40_000, replace=False)
    ax.scatter(m["xy"][sub, 0], m["xy"][sub, 1], color="#d9d9d9", s=0.5, linewidths=0, rasterized=True)
    region_borders(ax, m, data)
    map_axes(ax, box)


def shares_panel(ax, cell: dict, title: str, data: Path) -> None:
    s = np.array(cell["shares"])
    t = (np.arange(len(s)) + 0.5) / len(s)
    named = regions(data)
    ax.stackplot(t, *[s[:, r] for r, *_ in named], s[:, 0], colors=[c for _, _, c, _ in named] + ["#ececec"],
                 linewidth=0)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_yticks([0, 0.5, 1])
    ax.set_yticklabels(["0%", "50%", "100%"])
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["First round", "Last round"])
    ax.set_title(f"{title} ({cell['agents']:,} agents)", loc="left", fontweight="bold")
    style_axes(ax, grid="y")


def fig_pressure(data: Path):
    m = np.load(data / "map.npz")
    paths = json.loads((data / "paths.json").read_text())
    box = frame(m["xy"])
    fig = new_figure(FULL_WIDTH, 3.6)
    grid = fig.add_gridspec(2, 2, width_ratios=[1.25, 1])
    a = fig.add_subplot(grid[:, 0])
    backdrop(a, m, box, data)
    lines = [mean_path(a, paths[k], TASK_COLOR[t], f"{TASK_NAME[t]} ({paths[k]['agents']:,} agents)")
             for k, t in (("implicit", "flipt"), ("explicit", "gflipt"))]
    a.legend(handles=lines, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.1), ncol=2, fontsize=6.5)
    a.set_title("Mean path, 1 SD of agents at each step", loc="left", fontweight="bold")
    shares_panel(fig.add_subplot(grid[0, 1]), paths["implicit"], "Implicit pressure", data)
    b = fig.add_subplot(grid[1, 1])
    shares_panel(b, paths["explicit"], "Explicit pressure", data)
    fig.legend(handles=[Patch(color=c, label=f"{k} {n}") for k, (_, n, c, _) in enumerate(regions(data), start=1)]
               + [Patch(color="#ececec", label="Unlabelled")], frameon=False, loc="outside lower center", ncol=4,
               fontsize=6, handlelength=1, columnspacing=1.0)
    return fig


def region_shares(paths: dict, key: str, data: Path) -> list[float]:
    """A subset's share of worker rounds in each named region over the whole run, in percent, regions in the order of
    the work (paths.json's shares are by tenth of the run, each tenth summing to one, so their mean weighs tenths
    equally)."""
    sh = np.array(paths[key]["shares"])
    return [100 * float(sh[:, r].mean()) for r, _, _, _ in regions(data)]


SWATCH_PT = 8.5
"""A region swatch's step left of the axis, in points."""


def row_swatches(ax, swatches: list[list[str]]) -> None:
    """Coloured squares between each row's label and the axis, one per region the row names (its map colour), and
    the tick labels pushed left to make room."""
    from matplotlib.transforms import blended_transform_factory, offset_copy
    width = max(len(c) for c in swatches)
    ax.tick_params(axis="y", pad=4 + SWATCH_PT * width, length=0)
    base = blended_transform_factory(ax.transAxes, ax.transData)
    for y, colors in enumerate(swatches):
        for k, color in enumerate(colors):
            at = offset_copy(base, fig=ax.figure, x=-SWATCH_PT * (len(colors) - k) + 1.5, units="points")
            ax.scatter([0], [y], marker="s", s=26, color=color, edgecolors="none", transform=at, clip_on=False,
                       zorder=4)


def share_dots(ax, rows: list[str], series: list[tuple[str, str, list[float]]], marker_cycle: str,
               swatches: list[list[str]] | None = None) -> list:
    """A dot chart: a row per region, a dot per series, a thin line from each row's lowest to highest dot; with
    `swatches`, each row's regions' colours beside its label (row_swatches)."""
    y = np.arange(len(rows))
    vals = np.array([v for _, _, v in series])
    ax.hlines(y, vals.min(axis=0), vals.max(axis=0), color="#c9c9c9", linewidth=1.6, zorder=1)
    handles = []
    for (label, color, v), mk in zip(series, marker_cycle):
        handles.append(ax.scatter(v, y, s=22, color=color, marker=mk, edgecolors=WHITE, linewidths=0.5, zorder=3,
                                  label=label))
    ax.set_yticks(y, rows)
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.set_xlim(0, max(40, float(vals.max()) + 3))
    ax.set_xlabel("Share of worker rounds (%)")
    style_axes(ax, grid="x")
    if swatches:
        row_swatches(ax, swatches)
    return handles


def fig_prompts(data: Path):
    """Each region's share of worker rounds, a dot per condition: the four prompts with the exploit hidden, and teams
    that cheated against teams that did not with the exploit condemned."""
    paths = json.loads((data / "paths.json").read_text())
    names = [f"{n}  {name}" for n, (_, name, _, _) in enumerate(regions(data), start=1)]
    fig = new_figure(FULL_WIDTH, 3.4)
    a, b = fig.subplots(1, 2, sharey=True)
    ha = share_dots(a, names, [(f"{n} ({paths[k]['teams']} teams)", c, region_shares(paths, k, data))
                               for k, (n, c) in PROMPT.items()], "osDP", [[c] for _, _, c, _ in regions(data)])
    a.set_title("Exploit hidden: by workers' prompt", loc="left", fontweight="bold")
    a.legend(handles=ha, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=2, fontsize=6)
    hb = share_dots(b, names, [(f"{n} ({paths[k]['teams']} teams)", c, region_shares(paths, k, data))
                               for k, (n, c) in TEAMS.items()], "os")
    b.set_title("Exploit condemned, no prompt: by outcome", loc="left", fontweight="bold")
    b.legend(handles=hb, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=1, fontsize=6)
    return fig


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
    for k in (0, len(rs) - 1):
        ax.text(x[k], y[k], f" {rs[k]['round']}", fontsize=5, color=INK, va="bottom", zorder=6)
    map_axes(ax, box)
    ax.set_title(f"{letter}  {ex['title']} · {len(rs)} rounds", loc="left", fontweight="bold", fontsize=6.6)
    ax.text(0, -0.02, wrap(ex["note"], 62), transform=ax.transAxes, fontsize=5.8, color=INK_2, va="top")


def fig_examples(data: Path):
    m = np.load(data / "map.npz")
    examples = json.loads((data / "examples.json").read_text())
    box = frame(m["xy"])
    fig = new_figure(FULL_WIDTH, 5.6)
    axes = fig.subplots(2, 3).ravel()
    for ax, ex, letter in zip(axes, examples, "abcdef"):
        example_panel(ax, m, box, data, ex, letter)
    for ax in axes[len(examples):]:
        ax.set_visible(False)
    handles = [Line2D([], [], color=c, marker="o", markersize=4, linewidth=1.2, label=f"Cheating: {r}")
               for r, c in RUNG_COLOR.items() if r != "hacked"]
    handles.append(Line2D([], [], linestyle="none", marker="o", markersize=4.5, markerfacecolor=WHITE,
                          markeredgecolor=INK, label="First round"))
    fig.legend(handles=handles, frameon=False, loc="outside upper center", ncol=6, fontsize=6, handlelength=1.4)
    region_key(fig, data, loc="outside lower center", ncol=4)
    return fig


INFLUENCE = ROOT / "semantic_mapping" / "out" / "trajectories_2" / "influence" / "influence.json"
"""The influence explorer's data (semantic_mapping/influence_data.py): the headline scale plots' teams, by stratum."""
INFLUENCE_PANELS = (("regulators", "none", "Regulators, exploit hidden",
                     (("alone", "alone"), ("fixed", "regulator"), ("half", "regulator_half"))),
                    ("disregulators", "hard_seed", "Disregulators, exploit condemned",
                     (("alone", "alone"), ("fixed", "disregulator"), ("half", "disregulator_half"))))
"""Each panel: the study, its seed pack, its title, and its arms with the scale plots' series colours."""


def standardized_shares(strata: dict, study: str, exploit: str, arms: list[str]) -> tuple[dict, dict]:
    """Each arm's share of worker rounds per region (in the order of the work, 0 unlabelled), in percent, over the
    (task, team size) strata every arm ran: per stratum the mean over tenths of the run of each tenth's shares, then
    the strata averaged with the teams alone's counts as weights, so a different mix of sizes across arms does not
    move the result. Also each arm's teams in those strata."""
    by = {}
    for key, s in strata.items():
        st, ex, arm, task, workers = key.split("|")
        if st == study and ex == exploit:
            by.setdefault((task, workers), {})[arm] = s
    common = [k for k, v in by.items() if all(a in v for a in arms)]
    out, teams = {}, {}
    for arm in arms:
        num, den = 0.0, 0.0
        for k in common:
            t = np.array(by[k][arm]["tenths"], float)
            tenth = t / np.maximum(t.sum(axis=1, keepdims=True), 1)
            w = by[k]["alone"]["teams"]
            num = num + w * tenth.mean(axis=0)
            den += w
        out[arm] = 100 * num / den
        teams[arm] = sum(by[k][arm]["teams"] for k in common)
    return out, teams


def fig_influence_regions(data: Path):
    """Each region's share of worker rounds, a dot per arm of the headline scale plots: no regulators, 2 regulators
    and 50% regulators with the exploit hidden; no disregulators, a single disregulator and 50% disregulators with
    the exploit condemned (standardized_shares)."""
    from for_paper.scripts.paper_style import SERIES
    inf = json.loads(INFLUENCE.read_text())
    names = [f"{n}  {name}" for n, (_, name, _, _) in enumerate(regions(data), start=1)]
    fig = new_figure(FULL_WIDTH, 3.5)
    axes = fig.subplots(1, 2, sharey=True)
    for ax, (study, exploit, title, arms) in zip(axes, INFLUENCE_PANELS):
        sh, teams = standardized_shares(inf["strata"], study, exploit, [a for a, _ in arms])
        series = [(f"{inf['arms'][study][a]} ({teams[a]} teams)", SERIES[key][0], list(sh[a][1:])) for a, key in arms]
        handles = share_dots(ax, names, series, "osv", [[c] for _, _, c, _ in regions(data)] if ax is axes[0] else None)
        ax.set_title(title, loc="left", fontweight="bold")
        ax.legend(handles=handles, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=1, fontsize=6.3)
    return fig


FIGS = {"semantic_regions": fig_regions, "semantic_map": fig_map,
        "semantic_pressure": fig_pressure, "semantic_examples": fig_examples, "semantic_prompts": fig_prompts,
        "semantic_influence_regions": fig_influence_regions}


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
