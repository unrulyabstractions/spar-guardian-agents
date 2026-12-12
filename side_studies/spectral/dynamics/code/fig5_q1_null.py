"""Figure 5: the held-out skill the first-order graph tap adds to the own-level table, against two nulls: teammates
shuffled across runs of the same cell (complete graph), and workers permuted over the nodes of their own run's reads
graph. Reads data/q1_gain_across.csv and data/q1_gain_within.csv. Redraws figures/fig5_q1_null.png.

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/fig5_q1_null.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figstyle as F  # noqa: E402

S = F.S
PANELS = [("across", "Teammates shuffled across runs"), ("within", "Workers permuted within the reads graph")]
STALKS = [("gsp_w", "Graph Laplacian, workers"), ("gsp", "Graph Laplacian, all agents"), ("sheaf", "Sheaf")]


def main() -> int:
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 1.9)
        axs = fig.subplots(1, 2, sharey=True, sharex=True)
        ys = list(range(len(STALKS)))[::-1]
        for ax, (null, title) in zip(axs, PANELS):
            d = pd.read_csv(F.DATA / f"q1_gain_{null}.csv")
            for y, (stalks, _) in zip(ys, STALKS):
                r = d[d.stalks == stalks].iloc[0]
                color = F.FORM[stalks][0]
                ax.barh(y, r.null_hi - r.null_lo, left=r.null_lo, height=0.5, color=S.tint(color, 0.3), lw=0)
                ax.hlines(y, r.gain_lo, r.gain_hi, color=color, lw=0.9, alpha=0.8)
                ax.plot(r.gain, y, "o", color=color, ms=3.4)
            ax.axvline(0, color=S.AXIS, lw=0.6, zorder=0)
            S.style_axes(ax, grid="x")
            ax.set_title(title)
            ax.set_xlabel("Held-out skill added by the graph tap")
        axs[0].set_yticks(ys)
        axs[0].set_yticklabels([s[1] for s in STALKS])
        axs[0].set_ylim(-0.6, len(STALKS) - 0.4)
        handles = [Line2D([], [], color=S.INK_2, marker="o", ms=3.4, lw=0.9, label="Real teams, 95% bootstrap"),
                   Patch(color=S.tint(S.INK_2, 0.3), label="Null, 95% of 200 draws")]
        fig.legend(handles=handles, loc="outside upper center", ncol=2, frameon=False)
        F.save(fig, "fig5_q1_null")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
