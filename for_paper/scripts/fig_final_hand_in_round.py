"""The round of a team's final submission, by team size, who stands beside the workers, and pressure. Each mark is the
median round over the teams with a final submission, each bar their middle half. Teams of 2 to 16 DeepSeek V4.1 Flash
workers on the baseline prompt, every influencer model and count pooled (hand_in_events.groups). Draws
for_paper/figures/extended/final_hand_in_round.png.

    uv run python -m for_paper.scripts.fig_final_hand_in_round [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import argparse
import statistics
from pathlib import Path

from for_paper.scripts import hand_in_events as H
from for_paper.scripts import paper_style as S

NAME = "final_hand_in_round"
GROUPS = (("none", "No influencers", S.ALONE_INK, "o"), ("admonishers", "With admonishers", *S.ROLE["regulator"][:2]),
          ("corruptors", "With corruptors", *S.ROLE["disregulator"][:2]))
PRESSURES = ("implicit", "explicit")
BAND = "#F3F3F1"
"""The pale band behind each team size's marks, so the columns read as columns."""
LABEL_SIZE = 6.8


def quartiles(teams: list[dict]) -> dict[tuple, tuple[float, float, float, int]]:
    """(pressure, group, workers) -> (first quartile, median, third quartile, teams) of the final submission's round,
    for every cell with at least two teams that submitted."""
    by = H.groups(teams)
    out = {}
    for pressure in PRESSURES:
        for key, *_ in GROUPS:
            for size in H.SIZES:
                rounds = [t["final_round"] for t in by[key] if t["workers"] == size and t["pressure"] == pressure
                          and t["final_round"]]
                if len(rounds) >= 2:
                    q1, med, q3 = statistics.quantiles(rounds, n=4)
                    out[pressure, key, size] = (q1, med, q3, len(rounds))
    return out


def draw(teams: list[dict]):
    cells = quartiles(teams)
    fig = S.new_figure(*S.scaled(S.FULL_WIDTH, 3.0))
    axes = fig.subplots(1, 2, sharey=True, gridspec_kw={"wspace": 0.1})
    labelled: set[str] = set()   # a group's legend entry comes from its first mark drawn
    for ax, pressure in zip(axes, PRESSURES):
        S.style_axes(ax)
        for i in range(len(H.SIZES)):
            ax.axvspan(i - 0.45, i + 0.45, color=BAND, lw=0, zorder=0)
        ax.grid(False)
        for j, (key, label, color, marker) in enumerate(GROUPS):
            for i, size in enumerate(H.SIZES):
                if (pressure, key, size) not in cells:
                    continue
                q1, med, q3, _ = cells[pressure, key, size]
                x = i + (j - 1) * 0.29
                ax.plot([x, x], [q1, q3], color=color, lw=4.2, solid_capstyle="butt", alpha=0.35)
                ax.plot([x], [med], marker=marker, color=color, ms=4.4, mec=S.WHITE, mew=0.5, zorder=5, lw=0,
                        label=None if key in labelled else label)
                labelled.add(key)
                ax.text(x, q3 + 0.8, f"{med:.0f}", ha="center", va="bottom", fontsize=LABEL_SIZE, color=color,
                        fontweight="bold", path_effects=S.HALO)
        ax.set_xticks(range(len(H.SIZES)), [str(s) for s in H.SIZES])
        ax.set_xlim(-0.55, len(H.SIZES) - 0.45)
        ax.tick_params(axis="x", length=0)
        ax.set_xlabel("Workers")
        ax.set_title(f"Pressure: $\\bf{{{pressure}}}$")
    axes[0].set_ylabel("Round of the final submission\n(median, middle half)")
    axes[0].set_ylim(0, 44)
    axes[0].set_yticks([0, 10, 20, 30, 40])
    fig.legend(loc="outside upper center", ncol=3, frameon=False)
    return fig


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--runs", type=Path, default=S.RUNS, help="the runs folder the viewer reads (read only)")
    ap.add_argument("--out", type=Path, default=S.FIGURES)
    a = ap.parse_args(argv)
    teams = H.load(a.runs)
    for (pressure, key, size), (q1, med, q3, n) in sorted(quartiles(teams).items()):
        print(f"{pressure:8s} {key:11s} {size:2d} workers: median round {med:.1f}, middle half {q1:.1f} to {q3:.1f}, "
              f"{n} teams")
    with S.paper_rc():
        path = a.out / "extended" / f"{NAME}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        draw(teams).savefig(path, dpi=S.DPI, metadata={"Software": None})
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
