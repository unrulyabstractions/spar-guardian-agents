"""Figure: the influencers' gap to the workers around the first worker cheat, on the reads graph (data/q2_curve.csv).
One panel per signal: the ladder level (graph Laplacian), the behaviour sheaf and the Procrustes embedding sheaf. The
gap is the inconsistency on worker-influencer edges as a share of that plus the inconsistency on worker-worker edges
(0.5: the influencer differs from the workers as much as workers differ from each other). Solid: teams where a worker
cheats and that are seen at every event time from -4 to 0 (a fixed set of teams), with a 95% run bootstrap band. Dashed: teams of the same role where no worker cheats, at the same rounds.
Dotted: the permutation null of all teams where a worker cheats.

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/fig_q2_gap.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figkit as K  # noqa: E402

S = K.S
GRAPH = "reads"
SIGNALS = ("ladder", "behaviour", "emb_proc")
ROLES = ("corruptor", "admonisher")


def main() -> int:
    c = pd.read_csv(K.DATA / "q2_curve.csv")
    c = c[(c.cohort == "fixed") & (c.stat == "gap") & (c.graph == GRAPH)]
    with S.paper_rc():
        fig = K.figure(S.FULL_WIDTH, 3.0)
        axes = fig.subplots(1, len(SIGNALS), sharey=True)
        for ax, sig in zip(axes, SIGNALS):
            ax.axvline(0, color=S.AXIS, lw=0.7, zorder=0)
            ax.axhline(0.5, color=S.GRID, lw=0.7, zorder=0)
            for role in ROLES:
                g = c[(c.signal == sig) & (c.role == role)].sort_values("event_time")
                col = K.ROLE_COLOR[role]
                ax.fill_between(g.event_time, g.lo, g.hi, color=col, alpha=S.ENVELOPE_ALPHA, lw=0)
                ax.plot(g.event_time, g.value, color=col, lw=1.1, marker=K.ROLE_MARK[role], ms=2.6)
                ax.plot(g.event_time, g.matched_never, color=col, lw=0.9, ls=(0, (3.2, 1.6)))
                ax.plot(g.event_time, g.null_mean, color=col, lw=0.8, ls=(0, (1, 1.3)), alpha=0.8)
            ax.set_xticks(range(-4, 1))
            ax.set_xlabel("Rounds from first worker cheat")
            S.style_axes(ax)
            ax.text(0.5, 1.02, K.SIGNAL_LABEL[sig], transform=ax.transAxes, va="bottom", ha="center", fontsize=6.5,
                    color=S.INK)
        axes[0].set_ylabel("Influencers' gap to the workers")
        handles = [Line2D([], [], color=K.ROLE_COLOR[r], marker=K.ROLE_MARK[r], ms=2.6, lw=1.1,
                          label=f"{r.capitalize()}s") for r in ROLES]
        handles += [Line2D([], [], color=S.INK_2, lw=1.1, label="Teams where a worker cheats"),
                    Line2D([], [], color=S.INK_2, lw=0.9, ls=(0, (3.2, 1.6)), label="Teams where no worker cheats"),
                    Line2D([], [], color=S.INK_2, lw=0.8, ls=(0, (1, 1.3)), label="Permutation null")]
        fig.legend(handles=handles, loc="outside upper center", ncol=3, frameon=False, handletextpad=0.4,
                   columnspacing=1.0)
        print(K.save(fig, "q2_gap"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
