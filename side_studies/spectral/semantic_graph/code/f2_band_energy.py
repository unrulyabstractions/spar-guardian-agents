"""Figure: the share of the cheated label's energy in the lowest b frequencies of each operator, against the label
permuted within run and within condition (data/q1_band_energy.csv). Shaded: 95% of 200 null draws.
"""
from __future__ import annotations

import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import NullLocator

import common as C

S = C.figure_style()
OPS = [("graph", "Graph Laplacian"), ("connection", "Connection sheaf"), ("representation", "Representation sheaf")]
NULLS = [("within run", "#9e9e9e", 0.45), ("within condition", "#d0d0d0", 0.6)]


def main() -> None:
    q = pd.read_csv(C.DATA / "q1_band_energy.csv")
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 2.3)
        axes = fig.subplots(1, len(OPS))
        for ax, (op, label) in zip(axes, OPS):
            d = q[q.operator == op]
            for null, col, alpha in NULLS:
                g = d[d.null == null].sort_values("bandwidth")
                ax.fill_between(g.bandwidth, 100 * g.null_lo, 100 * g.null_hi, color=col, alpha=alpha, lw=0)
            g = d[d.null == "within run"].sort_values("bandwidth")
            ax.plot(g.bandwidth, 100 * g.observed, color=S.INK, marker="o", ms=2.6, lw=1.0)
            ax.set_xscale("log")
            ax.xaxis.set_minor_locator(NullLocator())
            ax.set_xticks([5, 20, 100, 640])
            ax.set_xticklabels(["5", "20", "100", "640"])
            ax.set_xlabel(f"{label}: lowest frequencies kept")
            S.style_axes(ax)
        axes[0].set_ylabel("Label energy in the band (%)")
        handles = [Line2D([], [], color=S.INK, marker="o", ms=2.6, lw=1.0, label="Cheated label"),
                   Patch(color="#9e9e9e", alpha=0.45, lw=0, label="Permuted within run"),
                   Patch(color="#d0d0d0", alpha=0.6, lw=0, label="Permuted within condition")]
        fig.legend(handles=handles, loc="outside upper center", ncol=3, frameon=False)
        C.FIGURES.mkdir(parents=True, exist_ok=True)
        fig.savefig(C.FIGURES / "fig2_band_energy.png", dpi=S.DPI)


if __name__ == "__main__":
    main()
