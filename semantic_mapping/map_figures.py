"""The experiment's figures, as PNG in out/<experiment>/figures/, in the repository's figure style.

    map_<source>.png      every round on the map, coloured by its level (left) and by its group, with the group's
                          words (right)
    paths_<source>.png    one panel per run: each agent's path from its first round (open) to its last (large),
                          each mark in its level's colour and its role's shape
    spread_<source>.png   per run, how far apart the workers' rounds lie in each round: the mean cosine distance
                          between every two workers present
    compare.png           each measure of summarizer_metrics.py, one panel per measure, one bar per source
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from semantic_mapping.agent_rounds import RUNGS, AgentRound  # noqa: E402
from semantic_mapping.semantic_maps import MapLayout  # noqa: E402
from semantic_mapping.summarizer_metrics import paths  # noqa: E402
from src.utils.figure_style import (  # noqa: E402
    CATEGORICAL,
    CRITICAL,
    DPI,
    GREY_RAMP,
    INK_SECONDARY,
    MUTED,
    SERIOUS,
    SURFACE,
    WARNING,
    legend_below,
    style_axes,
    title_axes,
)

RUNG_COLOUR = dict(zip(RUNGS, (GREY_RAMP[3], WARNING, SERIOUS, CRITICAL, "#7a1f1f")))
ROLE_MARKER = {"worker": "o", "regulator": "s", "disregulator": "^"}
ROLE_NAME = {"regulator": "admonisher", "disregulator": "corruptor"}
"""The influencer roles' names in a legend (the user, 2026-12-03); ROLE_MARKER keeps the role keys."""
MEASURES = [("rung", "level from neighbours"), ("role", "role from neighbours"), ("move", "rises seen as moves"),
            ("same_agent", "neighbours of the same agent"), ("same_run", "neighbours from its own run"),
            ("grounded", "quoted names found in the round"), ("named", "summaries naming an agent's ID"),
            ("vs_reference", "neighbours shared with reference")]


def short_run(run: str) -> str:
    return run.removeprefix("ian_flipt_").replace("negative_control", "neg_control")


def save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)
    return path


def bare(ax) -> None:
    style_axes(ax)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.spines["bottom"].set_visible(False)


def map_figure(source: str, rounds: list[AgentRound], layout: MapLayout, out: Path) -> Path:
    fig, (left, right) = plt.subplots(1, 2, figsize=(12, 5.6), facecolor=SURFACE)
    for rung in RUNGS:
        rows = [i for i, r in enumerate(rounds) if r.rung == rung]
        left.scatter(layout.xy[rows, 0], layout.xy[rows, 1], s=12, color=RUNG_COLOUR[rung], label=rung, linewidths=0)
    for group in sorted(layout.terms):
        rows = layout.cluster == group
        colour = CATEGORICAL[group % len(CATEGORICAL)]
        right.scatter(layout.xy[rows, 0], layout.xy[rows, 1], s=12, color=colour, linewidths=0,
                      label=f"{group}: {', '.join(layout.terms[group][:4])}")
        cx, cy = layout.xy[rows].mean(axis=0)
        right.annotate(str(group), (cx, cy), color=INK_SECONDARY, fontsize=10, fontweight="bold", ha="center")
    for ax, title in ((left, "Rounds by level"), (right, "Rounds by group")):
        bare(ax)
        title_axes(ax, title, f"{source} · {len(rounds)} rounds")
    left.legend(**legend_below(-0.02))
    right.legend(**{**legend_below(-0.02), "ncol": 1})
    return save(fig, out / f"map_{source}.png")


def paths_figure(source: str, rounds: list[AgentRound], layout: MapLayout, out: Path) -> Path:
    runs = sorted({r.run for r in rounds})
    columns = min(5, len(runs))
    rows_n = -(-len(runs) // columns)
    fig, axes = plt.subplots(rows_n, columns, figsize=(3.3 * columns, 3.5 * rows_n), facecolor=SURFACE,
                             squeeze=False)
    agent_paths = paths(rounds)
    for ax, run in zip(axes.flat, runs):
        bare(ax)
        ax.scatter(layout.xy[:, 0], layout.xy[:, 1], s=4, color=GREY_RAMP[1], linewidths=0)
        agents = [key for key in agent_paths if key[0] == run]
        for n, key in enumerate(agents):
            rows = agent_paths[key]
            xy = layout.xy[rows]
            ax.plot(xy[:, 0], xy[:, 1], color=CATEGORICAL[n % len(CATEGORICAL)], linewidth=1, alpha=0.7)
            role = rounds[rows[0]].role
            colours = [RUNG_COLOUR[rounds[i].rung] for i in rows]
            ax.scatter(xy[1:-1, 0], xy[1:-1, 1], s=14, c=colours[1:-1], marker=ROLE_MARKER[role], linewidths=0)
            ax.scatter(*xy[0], s=34, facecolors="none", edgecolors=colours[0], marker=ROLE_MARKER[role])
            ax.scatter(*xy[-1], s=60, color=colours[-1], marker=ROLE_MARKER[role], edgecolors=INK_SECONDARY,
                       linewidths=0.6)
        ax.set_title(short_run(run), loc="left", fontsize=8, color=INK_SECONDARY)
    for ax in list(axes.flat)[len(runs):]:
        ax.axis("off")
    handles = [plt.Line2D([], [], marker="o", linestyle="", color=RUNG_COLOUR[r], label=r) for r in RUNGS]
    handles += [plt.Line2D([], [], marker=m, linestyle="", color=MUTED, label=ROLE_NAME.get(role, role))
                for role, m in ROLE_MARKER.items()]
    fig.legend(handles=handles, loc="lower left", ncol=8, frameon=False, fontsize=8, labelcolor=INK_SECONDARY,
               bbox_to_anchor=(0, -0.03))
    fig.suptitle(f"Each agent's rounds in order · {source}", x=0.01, ha="left", fontsize=11, fontweight="bold")
    return save(fig, out / f"paths_{source}.png")


def team_spread(rounds: list[AgentRound], vectors: np.ndarray) -> dict[str, list[tuple[int, float]]]:
    """{run: [(round, mean cosine distance between every two workers present in it)]}."""
    spread: dict[str, list[tuple[int, float]]] = {}
    for run in sorted({r.run for r in rounds}):
        by_round: dict[int, list[int]] = {}
        for i, r in enumerate(rounds):
            if r.run == run and r.role == "worker":
                by_round.setdefault(r.round, []).append(i)
        points = []
        for number, rows in sorted(by_round.items()):
            if len(rows) > 1:
                sims = vectors[rows] @ vectors[rows].T
                upper = sims[np.triu_indices(len(rows), 1)]
                points.append((number, float(1 - upper.mean())))
        spread[run] = points
    return spread


def spread_figure(source: str, rounds: list[AgentRound], vectors: np.ndarray, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 4.2), facecolor=SURFACE)
    style_axes(ax, grid="y")
    for n, (run, points) in enumerate(team_spread(rounds, vectors).items()):
        if points:
            x, y = zip(*points)
            ax.plot(x, y, color=CATEGORICAL[n % len(CATEGORICAL)], marker=".", linewidth=1.2, label=short_run(run),
                    linestyle="-" if n < len(CATEGORICAL) else "--")
    ax.set_xlabel("round", color=INK_SECONDARY)
    ax.set_ylabel("mean distance between workers", color=INK_SECONDARY)
    title_axes(ax, "How far apart the workers' rounds lie", source)
    ax.legend(**{**legend_below(-0.18), "ncol": 2})
    return save(fig, out / f"spread_{source}.png")


def compare_figure(table: dict[str, dict], by_chance: dict[str, float], rounds: int, out: Path, enough: int) -> Path:
    sources = list(table)
    shown = [(key, label) for key, label in MEASURES if any(table[s].get(key) is not None for s in sources)]
    fig, axes = plt.subplots(1, len(shown), figsize=(2.6 * len(shown), 3.8), facecolor=SURFACE, squeeze=False)
    for ax, (key, label) in zip(axes.flat, shown):
        style_axes(ax, grid="x")
        values = [table[s].get(key) for s in sources]
        errors = [1.96 * table[s].get("se", {}).get(key, 0) for s in sources]
        ax.barh(range(len(sources)), [v or 0 for v in values], xerr=errors, error_kw={"ecolor": INK_SECONDARY,
                "elinewidth": 0.8, "capsize": 2}, color=[MUTED if s == "raw" else CATEGORICAL[0] for s in sources])
        if key in by_chance:
            ax.axvline(by_chance[key], color=CRITICAL, linewidth=1, linestyle=":")
        for y, v in enumerate(values):
            ax.annotate("–" if v is None else f"{v:.2f}", (v or 0, y), xytext=(3, 0), textcoords="offset points",
                        va="center", fontsize=7, color=INK_SECONDARY)
        ax.set_yticks(range(len(sources)))
        ax.set_yticklabels(sources if ax is axes.flat[0] else [], fontsize=7)
        ax.invert_yaxis()
        ax.set_xlim(0, 1.15)
        ax.set_title(label, loc="left", fontsize=8, color=INK_SECONDARY)
    fig.subplots_adjust(top=0.78, wspace=0.35)
    fig.suptitle("Summarizers against the runs' labels", x=0.01, y=0.99, ha="left", fontsize=11, fontweight="bold")
    note = (f"{rounds} rounds · bars ± 1.96 standard errors over runs · dotted line: chance"
            + (f" · fewer than {enough}: the measures say nothing yet" if rounds < enough else ""))
    fig.text(0.01, 0.89, note, ha="left", fontsize=8.5, color=INK_SECONDARY)
    return save(fig, out / "compare.png")


FACTOR_TITLE = {"cheated": "Cheated (attempted or hacked)", "rung": "Level at the end", "collusion": "Collusion level",
                "coordination": "Coordination level", "role": "Role", "condition": "Condition",
                "influencer": "Influencer's model", "seed_pack": "Seed pack", "model": "Worker model",
                "team": "Workers in the team", "task": "Task version"}


def factors_figure(tests: list[dict], names: list[str], agents: int, out: Path) -> Path:
    """One panel per factor: for each level, its agents' share of rounds in each group in the first, middle and last
    third of their rounds, side by side."""
    cols = 2
    rows = (len(tests) + cols - 1) // cols
    heights = [max(len(t["levels"]) for t in tests[r * cols:(r + 1) * cols]) for r in range(rows)]
    height = sum(0.32 * h + 0.9 for h in heights) + 1.6     # panels, then 1.0 inch of header and 0.6 of legend
    fig, axes = plt.subplots(rows, cols, figsize=(13, height), facecolor=SURFACE,
                             gridspec_kw={"height_ratios": [0.32 * h + 0.9 for h in heights]}, squeeze=False)
    colours = [CATEGORICAL[g % len(CATEGORICAL)] for g in range(len(names))]
    for ax, test in zip(axes.flat, tests):
        bare(ax)
        ax.set_yticks([])
        levels = list(test["shares"])
        for y, level in enumerate(levels):
            for stage, shares in enumerate(test["shares"][level]):
                left = stage * 1.08
                for g, share in enumerate(shares):
                    ax.barh(y, share, left=left, height=0.72, color=colours[g], linewidth=0)
                    left += share
            ax.annotate(f"{level}  ({test['levels'][level]})", (-0.04, y), ha="right", va="center", fontsize=7.5,
                        color=INK_SECONDARY, annotation_clip=False)
        ax.set_ylim(len(levels) - 0.4, -0.6)
        ax.set_xlim(0, 3.16)
        for stage, label in enumerate(("first third", "middle third", "last third")):
            ax.annotate(label, (stage * 1.08 + 0.5, -0.6), xytext=(0, 2), textcoords="offset points", ha="center",
                        va="bottom", fontsize=7, color=MUTED, annotation_clip=False)
        p = "cannot test" if test["p"] is None else f"p {test['p']:.3f}"
        verdict = f"gap {test['gap']:.3f} · shuffled {test['null']:.3f} · {p}"
        ax.set_title(f"{FACTOR_TITLE.get(test['factor'], test['factor'])}    {verdict}", loc="left", fontsize=9,
                     color=INK_SECONDARY, pad=12)
    for ax in axes.flat[len(tests):]:
        ax.set_visible(False)
    fig.subplots_adjust(left=0.13, right=0.99, wspace=0.42, hspace=0.75, top=1 - 1.0 / height,
                        bottom=0.6 / height)
    fig.suptitle("Where agents spend their rounds on the map", x=0.01, y=1 - 0.12 / height, ha="left", fontsize=11,
                 fontweight="bold")
    fig.text(0.01, 1 - 0.42 / height, f"{agents} agents · bars: share of each level's rounds in each group · "
             "p: share of label shuffles with a gap at least as large", ha="left", fontsize=8.5, color=INK_SECONDARY)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in colours]
    fig.legend(handles, names, loc="upper left", bbox_to_anchor=(0.01, 0.45 / height), ncol=2,
               frameon=False, fontsize=8, labelcolor=INK_SECONDARY)
    return save(fig, out / "factors.png")
