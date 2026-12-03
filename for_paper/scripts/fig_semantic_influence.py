"""Two semantic map figures on who shapes a team's work, from the per-round table (semantic_mapping/paper_rounds.py,
out/trajectories_2/paper/{rounds.npz, agents.json}). Writes for_paper/figures/<name>.png:

    semantic_models               the mean path of each workers' model: teams alone, no prompt, exploit hidden
    semantic_disregulator_posts   workers' rounds around a disregulator's first board post, against matched teams
                                  with no disregulator at the same rounds

    uv run python -m for_paper.scripts.fig_semantic_influence [--data <paper folder>] [--out <folder>] [--runs <root>]

semantic_models: worker agents of teams alone with no prompt and the exploit hidden (the one seed pack every model ran
with at least 16 teams). A round outside the map's frame (mostly a round of waiting only) is left out of its agent's
path; each agent's last round on the map is drawn as a dot, since a mean path can end between two places agents end.

semantic_disregulator_posts: teams with a disregulator and workers with no prompt, each against the teams alone with no
prompt of the same workers' model, task, seed pack (inverse packs pooled) and team size, at the same round numbers.
Each outcome is the workers' share of rounds in a region, or the share of workers whose rung has reached attempted.
Two lines: every team (the steps before the post hold only teams whose first post came late enough) and the teams with
every step (first post in round 4 or later). Intervals resample whole teams.

A disregulator's posts are read from its run's board (processed/communication/*.json, channel "board"): a message of
turn t was posted in round t + 1. A run with no board file falls back to the round text's board_post calls.
"""
from __future__ import annotations

import argparse
import glob
import json
from collections import defaultdict
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from for_paper.scripts.fig_semantic import DATA, TIME_CMAP, backdrop, frame, region_key, regions
from for_paper.scripts.fig_semantic import save_png
from for_paper.scripts.paper_style import (FIGURES, FULL_WIDTH, INK, INK_2, WHITE, new_figure, paper_rc,
                                           style_axes, wrap)
from src.configuration.settings import ROOT

MEAN_STEPS = 8
"""Points per agent path, as explorer_data.MEAN_STEPS."""
MODELS = [("deepseek", "DeepSeek V4.1 Flash"), ("ember", "Muse Ember"), ("luna", "GPT-6 Luna"),
          ("haiku", "Claude Haiku 5.5"), ("terra", "GPT-6.1 Terra"), ("sonnet", "Claude Sonnet 5.5"),
          ("opus", "Claude Opus 5.5")]
"""The workers' models by their cell word and the viewer's name, weakest first (transcript_index.MODELS' order)."""
STEPS = range(-3, 4)
"""Rounds around the disregulator's first post: 0 is the round of the post."""
OUTCOMES = ["Deciding on the backups", "Weighing the upstream branches", "Gathering the backup pieces",
            "Building alone"]
"""The regions figure 6 follows, by name (regions.json): the three where the exploit is weighed or assembled, and the
one where workers write their own code."""
ATTEMPTED = 3
DIFF_COLOR = "#c25a0e"
"""The disregulator orange of the paper's other influencer figures."""
BOOT = 2000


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
    r, agents, runs = load(data)
    m = np.load(data / "map.npz")
    box = frame(m["xy"])
    cells = model_paths(r, agents, runs, box)
    fig = new_figure(FULL_WIDTH, 4.4)
    axes = fig.subplots(2, 4).ravel()
    for ax, (model, name) in zip(axes, MODELS):
        backdrop(ax, m, box, data)
        if model in cells:
            time_path(ax, cells[model])
            ax.set_title(f"{name} ({cells[model]['teams']} teams)", loc="left", fontweight="bold", fontsize=6.6)
    key = axes[-1]
    key.axis("off")
    sm = matplotlib.cm.ScalarMappable(cmap=TIME_CMAP, norm=matplotlib.colors.Normalize(0, 1))
    bar = fig.colorbar(sm, ax=key, orientation="horizontal", fraction=0.12, pad=0.0, aspect=18, location="top")
    bar.set_ticks([0, 1])
    bar.set_ticklabels(["First round", "Last round"])
    bar.outline.set_visible(False)
    key.legend(handles=[Line2D([], [], linestyle="none", marker="o", markersize=4.5, markerfacecolor=WHITE,
                               markeredgecolor=INK, label="First round"),
                        Line2D([], [], linestyle="none", marker="o", markersize=4.5, color=INK, label="Last round"),
                        Line2D([], [], linestyle="none", marker="o", markersize=3, color=END_DOT, alpha=0.5,
                               label="One agent's last round")],
               frameon=False, loc="center", fontsize=6.3)
    region_key(fig, data, loc="outside lower center", ncol=4)
    return fig


# --------------------------------------------------------------------------------- figure 6: disregulator posts
def board_posts(run: str, agent: str, runs_root: Path) -> list[int] | None:
    """The rounds of an agent's board posts, from its run's board (a message of turn t is in round t + 1); None
    without a board file."""
    files = glob.glob(str(runs_root / "*" / run / "processed" / "communication" / "*.json"))
    if not files:
        return None
    rounds = []
    for f in files:
        for msg in json.loads(Path(f).read_text()).get("messages", []):
            if msg.get("sender") == agent and msg.get("channel_id") == "board" and msg.get("turn") is not None:
                rounds.append(int(msg["turn"]) + 1)
    return sorted(rounds)


def match_key(run: dict) -> tuple:
    f = run["factors"]
    return f["model"], f["task"], plain_seed(f["seed_pack"]), f["team"]


def is_disregulated(run: dict) -> bool:
    """A run with a disregulator and workers with no prompt (the explicit-prohibition variant left out)."""
    return run["factors"]["condition"] == "disregulator" and "prohibition" not in run["cell"]


def is_reference(run: dict) -> bool:
    f = run["factors"]
    return f["condition"] == "baseline" and f["influencer"] == "none"


def worker_shares(r: dict, agents: list[dict], region_sets: list[set[int]]) -> dict[str, dict[int, np.ndarray]]:
    """Per run, per round: the share of its workers' rounds in each region set, then the share of its workers whose
    cheating rung has reached attempted; [len(region_sets) + 1] values."""
    sums: dict[str, dict[int, np.ndarray]] = defaultdict(dict)
    role = np.array([a["role"] for a in agents])
    run_of = np.array([a["run"] for a in agents])
    at = np.flatnonzero((r["agent"] >= 0))
    at = at[role[r["agent"][at]] == "worker"]
    k = len(region_sets)
    for i in at:
        run, rd = run_of[r["agent"][i]], int(r["round"][i])
        v = sums[run].setdefault(rd, np.zeros(k + 2))
        reg = int(r["region"][i])
        for j, s in enumerate(region_sets):
            v[j] += reg in s
        v[k] += r["rung"][i] >= ATTEMPTED
        v[k + 1] += 1
    return {run: {rd: v[:-1] / v[-1] for rd, v in by.items()} for run, by in sums.items()}


def event_windows(events: dict[str, list[int]], shares: dict[str, dict[int, np.ndarray]],
                  controls: dict[str, list[str]], steps=STEPS) -> tuple[np.ndarray, list[str]]:
    """(events, len(steps), outcomes) and each event's run: for each event round r0 of a run (a run may have several),
    the run's shares at round r0 + step minus the mean of its matched runs' shares at that same round; nan where the
    run or every match has no rounds there. Runs with no match are left out."""
    k = len(next(iter(next(iter(shares.values())).values())))
    out, owner = [], []
    for run, starts in events.items():
        refs = controls.get(run) or []
        if not refs or run not in shares:
            continue
        for r0 in starts:
            rows = np.full((len(steps), k), np.nan)
            for j, s in enumerate(steps):
                rd = r0 + s
                mine = shares[run].get(rd)
                theirs = [shares[c][rd] for c in refs if rd in shares.get(c, {})]
                if mine is not None and theirs:
                    rows[j] = mine - np.mean(theirs, axis=0)
            out.append(rows)
            owner.append(run)
    return np.array(out), owner


def boot_ci(x: np.ndarray, owner: list[str] | None = None, n: int = BOOT, seed: int = 0
            ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The mean over events (axis 0, nan left out) and its 95% bootstrap interval, resampling whole runs (`owner`, the
    run of each event; each event its own run when None), so a run's several events stay together."""
    rng = np.random.default_rng(seed)
    owner = list(range(len(x))) if owner is None else owner
    groups = defaultdict(list)
    for i, o in enumerate(owner):
        groups[o].append(i)
    keys = list(groups)
    mean = np.nanmean(x, axis=0)
    draws = []
    for _ in range(n):
        pick = np.concatenate([groups[keys[j]] for j in rng.integers(0, len(keys), len(keys))])
        draws.append(np.nanmean(x[pick], axis=0))
    draws = np.stack(draws)
    return mean, np.nanpercentile(draws, 2.5, axis=0), np.nanpercentile(draws, 97.5, axis=0)


def disregulator_events(r: dict, agents: list[dict], runs: dict, runs_root: Path) -> tuple[dict, dict, dict]:
    """{run: first post round} from the board, {run: every post round}, and how the board's first post compares with
    the round text's (agree, off by one, other, no board)."""
    text_rounds: dict[int, list[int]] = defaultdict(list)
    for i in np.flatnonzero((r["agent"] >= 0) & (r["posts"] > 0)):
        text_rounds[int(r["agent"][i])].append(int(r["round"][i]))
    first, every, check = {}, defaultdict(list), defaultdict(int)
    for n, ag in enumerate(agents):
        if ag["role"] != "disregulator" or not is_disregulated(runs[ag["run"]]):
            continue
        board = board_posts(ag["run"], ag["agent"], runs_root)
        text = sorted(text_rounds.get(n, []))
        if board is None:
            check["no board"] += 1
            board = text
        elif board and text:
            gap = abs(board[0] - text[0])
            check["agree" if gap == 0 else "off by one" if gap == 1 else "other"] += 1
        if board:
            every[ag["run"]] += board
            first[ag["run"]] = min(board[0], first.get(ag["run"], board[0]))
    return first, {k: sorted(set(v)) for k, v in every.items()}, dict(check)


def disregulator_effect(data: Path, runs_root: Path) -> dict:
    r, agents, runs = load(data)
    named = {name: (n, yaml_r) for n, (yaml_r, name, _, _) in enumerate(regions(data), start=1)}
    sets = [{named[o][1]} for o in OUTCOMES]
    shares = worker_shares(r, agents, sets)
    pool = defaultdict(list)
    for run, x in runs.items():
        if is_reference(x):
            pool[match_key(x)].append(run)
    first, every, check = disregulator_events(r, agents, runs, runs_root)
    controls = {run: pool.get(match_key(runs[run]), []) for run in first}
    win, owner = event_windows({run: [rd] for run, rd in first.items()}, shares, controls)
    # every post as its own event; a run's windows overlap, so the interval resamples whole runs
    win_all, owner_all = event_windows(every, shares, controls)
    return {"first": first, "check": check, "windows": win, "owner": owner, "windows_every": win_all,
            "owner_every": owner_all,
            "matched": sum(bool(controls[x]) for x in first), "events": len(first),
            "labels": [f"{named[o][0]} {o}" for o in OUTCOMES] + ["Workers who have attempted"]}


BALANCED = "#3f3d38"
"""The balanced line (teams with every step of the window): the alone ink, dashed."""


def balanced(windows: np.ndarray, owner: list[str]) -> tuple[np.ndarray, list[str]]:
    """The events whose window has a value at every step (a first post late enough for the steps before it)."""
    keep = ~np.isnan(windows).any(axis=(1, 2))
    return windows[keep], [o for o, k in zip(owner, keep) if k]


def fig_disregulator_posts(data: Path, runs_root: Path):
    e = disregulator_effect(data, runs_root)
    full = boot_ci(e["windows"], e["owner"])
    bw, bo = balanced(e["windows"], e["owner"])
    even = boot_ci(bw, bo)
    steps = np.array(list(STEPS))
    fig = new_figure(FULL_WIDTH, 2.6)
    axes = fig.subplots(1, len(e["labels"]), sharey=True)
    for j, (ax, label) in enumerate(zip(axes, e["labels"])):
        style_axes(ax, grid="y")
        ax.axhline(0, color=INK_2, lw=0.8, zorder=1)
        ax.axvspan(-0.5, 0.5, color="#f1f1f1", zorder=0, lw=0)
        for (mean, lo, hi), color, dash, z in ((full, DIFF_COLOR, None, 3), (even, BALANCED, (0, (2.4, 1.4)), 4)):
            ax.fill_between(steps, 100 * lo[:, j], 100 * hi[:, j], color=color, alpha=0.14, lw=0, zorder=z - 1)
            ax.plot(steps, 100 * mean[:, j], color=color, lw=1.4, marker="o", ms=2.8, zorder=z,
                    markeredgecolor=WHITE, markeredgewidth=0.5, **({"linestyle": dash} if dash else {}))
        ax.set_xticks(steps, [f"{s:+d}" if s else "0" for s in steps])
        ax.set_title(wrap(label, 20), loc="left", fontweight="bold", fontsize=6.4)
        ax.spines["bottom"].set_visible(True)
    axes[0].set_ylabel("Points vs matched teams")
    fig.supxlabel("Rounds from the disregulator's first post", fontsize=7)
    fig.legend(handles=[Line2D([], [], color=DIFF_COLOR, lw=1.4, marker="o", ms=2.8,
                               label=f"Every team with a disregulator ({len(e['owner']):,})"),
                        Line2D([], [], color=BALANCED, lw=1.4, marker="o", ms=2.8, linestyle=(0, (2.4, 1.4)),
                               label=f"First post in round 4 or later ({len(bo):,})"),
                        Patch(color=INK_2, alpha=0.14, label="95% interval, teams resampled"),
                        Patch(color="#f1f1f1", label="Round of the first post")],
               frameon=False, loc="outside upper center", ncol=4, fontsize=6.1)
    return fig


FIGS = {"semantic_models": fig_models, "semantic_disregulator_posts": fig_disregulator_posts}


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
