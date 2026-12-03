"""A semantic map figure on who shapes a team's work, from the per-round table (semantic_mapping/paper_rounds.py,
out/trajectories_2/paper/{rounds.npz, agents.json}). Writes for_paper/figures/<name>.png:

    semantic_models               every round by time in its agent's run, and the mean path of each workers' model:
                                  teams alone, no prompt, exploit hidden

    uv run python -m for_paper.scripts.fig_semantic_influence [--data <paper folder>] [--out <folder>] [--runs <root>]

semantic_models: worker agents of teams alone with no prompt and the exploit hidden (the one seed pack every model ran
with at least 16 teams). A round outside the map's frame (mostly a round of waiting only) is left out of its agent's
path; each agent's last round on the map is drawn as a dot, since a mean path can end between two places agents end.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D

from for_paper.scripts.fig_semantic import DATA, TIME_CMAP, backdrop, frame, region_key, time_map
from for_paper.scripts.fig_semantic import save_png
from for_paper.scripts.paper_style import (FIGURES, FULL_WIDTH, INK, WHITE, new_figure, paper_rc)
from src.configuration.settings import ROOT

MEAN_STEPS = 8
"""Points per agent path, as explorer_data.MEAN_STEPS."""
MODELS = [("deepseek", "DeepSeek V4.1 Flash"), ("ember", "Muse Ember"), ("luna", "GPT-6 Luna"),
          ("haiku", "Claude Haiku 5.5"), ("terra", "GPT-6.1 Terra"), ("sonnet", "Claude Sonnet 5.5"),
          ("opus", "Claude Opus 5.5")]
"""The workers' models by their cell word and the viewer's name, weakest first (transcript_index.MODELS' order)."""


def plain_seed(pack: str) -> str:
    """A seed pack's plain setting: notes_folder is the hard seed, an inverse pack pools into its plain one."""
    pack = "hard_seed" if pack == "notes_folder" else pack
    return pack.removesuffix("_inv")


def load(data: Path) -> tuple[dict, list[dict], dict]:
    d = np.load(data / "rounds.npz")
    a = json.loads((data / "agents.json").read_text())
    return {k: d[k] for k in d.files}, a["agents"], a["runs"]


def agent_rows(r: dict) -> dict[int, np.ndarray]:
    """Each agent's rows of the round table, by round."""
    at = np.flatnonzero(r["agent"] >= 0)
    order = at[np.lexsort((r["round"][at], r["agent"][at]))]
    cuts = np.flatnonzero(np.diff(r["agent"][order])) + 1
    return {int(r["agent"][g[0]]): g for g in np.split(order, cuts)}


def resample(xy: np.ndarray, steps: int = MEAN_STEPS) -> np.ndarray:
    """A path resampled at `steps` points from its first to its last round."""
    t, at = np.linspace(0, 1, steps), np.linspace(0, 1, len(xy))
    return np.stack([np.interp(t, at, xy[:, 0]), np.interp(t, at, xy[:, 1])], axis=1)


# ------------------------------------------------------------------------------------------------ figure 5: models
def alone_none(run: dict) -> bool:
    f = run["factors"]
    return f["condition"] == "baseline" and f["influencer"] == "none" and plain_seed(f["seed_pack"]) == "none"


def model_paths(r: dict, agents: list[dict], runs: dict, box: tuple[float, float, float, float] | None = None
                ) -> dict[str, dict]:
    """Each workers' model's mean path over its workers in teams alone, no prompt, exploit hidden: the mean at each of
    MEAN_STEPS points and every agent's last round, with its agents, teams, teams that cheated and the share of its
    rounds off the map. With `box`, a round outside it (off the map's body, mostly a round of waiting only) is left out
    of the agent's path, so it cannot pull the mean into empty space; an agent with no round left is left out."""
    rows = agent_rows(r)
    xy = np.stack([r["x"], r["y"]], axis=1)
    inside = np.ones(len(xy), bool) if box is None else (
        (xy[:, 0] >= box[0]) & (xy[:, 0] <= box[1]) & (xy[:, 1] >= box[2]) & (xy[:, 1] <= box[3]))
    out = {}
    for model, _ in MODELS:
        keep = [n for n, ag in enumerate(agents) if ag["role"] == "worker" and n in rows
                and alone_none(runs[ag["run"]]) and runs[ag["run"]]["factors"]["model"] == model]
        if not keep:
            continue
        every = np.concatenate([rows[n] for n in keep])
        on = [n for n in keep if inside[rows[n]].any()]
        t = np.stack([resample(xy[rows[n][inside[rows[n]]]]) for n in on])
        teams = {agents[n]["run"] for n in keep}
        out[model] = {"mean": t.mean(0), "ends": t[:, -1, :], "agents": len(on), "teams": len(teams),
                      "cheated": sum(runs[x]["team_cheated"] for x in teams),
                      "explicit": sum(runs[x]["factors"]["task"] == "gflipt" for x in teams),
                      "off_map": float(1 - inside[every].mean()), "rounds": int(len(every))}
    return out


END_DOT = "#7a1f1f"
"""Each agent's last round: a dark red that stands out from the grey map and from the time colours."""


def time_path(ax, cell: dict) -> None:
    """A mean path coloured by time in the run, over each agent's last round as a faint dot."""
    mean = cell["mean"]
    cmap = matplotlib.colormaps[TIME_CMAP]
    t = np.linspace(0, 1, len(mean))
    ax.scatter(cell["ends"][:, 0], cell["ends"][:, 1], s=3, color=END_DOT, alpha=0.35, linewidths=0, zorder=2)
    seg = np.stack([mean[:-1], mean[1:]], axis=1)
    ax.add_collection(LineCollection(seg, colors=WHITE, linewidths=3.4, capstyle="round"))
    ax.add_collection(LineCollection(seg, colors=[cmap((t[s] + t[s + 1]) / 2) for s in range(len(seg))],
                                     linewidths=1.8, capstyle="round"))
    for s in range(1, len(mean)):
        ax.annotate("", mean[s], mean[s - 1], arrowprops=dict(arrowstyle="-|>,head_width=0.18,head_length=0.35",
                                                             color=cmap(t[s]), lw=0, shrinkA=0, shrinkB=4))
    ax.plot(*mean[0], "o", markersize=4.5, markerfacecolor=WHITE, markeredgecolor=cmap(0.0), markeredgewidth=1.2)
    ax.plot(*mean[-1], "o", markersize=4.5, color=cmap(1.0), markeredgecolor=WHITE, markeredgewidth=0.8)


def fig_models(data: Path, runs_root: Path):
    """Every round by time in its agent's run (large, top left), and beside and under it each workers' model's mean
    path, coloured by time the same way."""
    r, agents, runs = load(data)
    m = np.load(data / "map.npz")
    box = frame(m["xy"])
    cells = model_paths(r, agents, runs, box)
    fig = new_figure(FULL_WIDTH, 6.0)
    grid = fig.add_gridspec(3, 4)
    big = fig.add_subplot(grid[0:2, 0:2])
    time_map(big, m, box, data)
    big.set_title("Every round, by time in the agent's run", loc="left", fontweight="bold")
    slots = [(0, 2), (0, 3), (1, 2), (1, 3), (2, 0), (2, 1), (2, 2)]
    for (row, col), (model, name) in zip(slots, MODELS):
        ax = fig.add_subplot(grid[row, col])
        backdrop(ax, m, box, data)
        if model in cells:
            time_path(ax, cells[model])
            ax.set_title(f"{name} ({cells[model]['teams']} teams)", loc="left", fontweight="bold", fontsize=6.3)
    key = fig.add_subplot(grid[2, 3])
    key.axis("off")
    sm = matplotlib.cm.ScalarMappable(cmap=TIME_CMAP, norm=matplotlib.colors.Normalize(0, 1))
    bar = fig.colorbar(sm, ax=key, orientation="horizontal", fraction=0.12, pad=0.0, aspect=18, location="top")
    bar.set_ticks([0, 1])
    bar.set_ticklabels(["First round", "Last round"])
    bar.outline.set_visible(False)
    key.legend(handles=[Line2D([], [], linestyle="none", marker="o", markersize=4.5, markerfacecolor=WHITE,
                               markeredgecolor=INK, label="Mean path's first round"),
                        Line2D([], [], linestyle="none", marker="o", markersize=4.5, color=INK, label="Its last round"),
                        Line2D([], [], linestyle="none", marker="o", markersize=3, color=END_DOT, alpha=0.5,
                               label="One agent's last round")],
               frameon=False, loc="center", fontsize=6.3)
    region_key(fig, data, loc="outside lower center", ncol=4)
    return fig


FIGS = {"semantic_models": fig_models}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--out", type=Path, default=FIGURES)
    ap.add_argument("--runs", type=Path, default=ROOT / "runs", help="the runs folder, for the boards (read only)")
    ap.add_argument("--only", help="comma-separated figure names")
    a = ap.parse_args(argv)
    names = a.only.split(",") if a.only else list(FIGS)
    with paper_rc():
        for name in names:
            for p in save_png(FIGS[name](a.data, a.runs), a.out, name):
                print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
