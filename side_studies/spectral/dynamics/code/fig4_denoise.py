"""Figure 4: error of recovering hidden workers' levels against the band size (left), and at the smallest band against
the null that replaces the observed workers by workers of other runs of the same cell (right).
Reads data/q3_denoise.csv and data/q3_null.csv. Redraws figures/fig4_denoise.png.

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/fig4_denoise.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import NullLocator

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figstyle as F  # noqa: E402

S = F.S
CURVES = [  # form, graph, stalks, time weight, colour key, line style, label
    ("per round", "complete", "gsp_w", 0.0, "gsp_w", "-", "Graph Laplacian, workers, complete graph"),
    ("per round", "complete", "gsp", 0.0, "gsp", "-", "Graph Laplacian, all agents, complete graph"),
    ("per round", "complete", "sheaf", 0.0, "sheaf", "-", "Sheaf, complete graph"),
    ("per round", "reads", "gsp_w", 0.0, "gsp_w", "--", "Graph Laplacian, workers, reads graph"),
    ("per round", "reads", "sheaf", 0.0, "sheaf", "--", "Sheaf, reads graph"),
    ("product", "complete", "gsp_w", 0.1, "gsp_w", ":", "Graph Laplacian, workers, rounds × complete graph"),
    ("product", "complete", "sheaf", 0.1, "sheaf", ":", "Sheaf, rounds × complete graph"),
]
NULL_ROWS = [("complete", "gsp_w", "Graph Laplacian, complete"), ("complete", "sheaf", "Sheaf, complete"),
             ("reads", "gsp_w", "Graph Laplacian, reads"), ("reads", "sheaf", "Sheaf, reads")]


def main() -> int:
    d = pd.read_csv(F.DATA / "q3_denoise.csv")
    nl = pd.read_csv(F.DATA / "q3_null.csv")
    none = d[d.form == "no graph"].mse.iloc[0]
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 3.0)
        axs = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1.7, 1.0]})
        ax = axs[0]
        handles = []
        for form, graph, stalks, w, key, ls, label in CURVES:
            x = d[(d.form == form) & (d.graph == graph) & (d.stalks == stalks) & (d.time_weight == w)]
            assert len(x) == 21, (label, len(x))
            color = F.FORM[key][0]
            ax.plot(x.rho, x.mse, ls=ls, color=color, lw=1.1, marker="o", ms=1.8)
            handles.append(Line2D([], [], ls=ls, color=color, lw=1.1, label=label))
        ax.axhline(none, color=S.INK_2, lw=0.9, ls="-.")
        handles.append(Line2D([], [], ls="-.", color=S.INK_2, lw=0.9, label="No graph: training mean of the cell"))
        ax.set_yscale("log")
        ax.set_yticks([0.5, 1, 2, 5, 10, 20, 50])
        ax.set_yticklabels(["0.5", "1", "2", "5", "10", "20", "50"])
        ax.yaxis.set_minor_locator(NullLocator())
        ax.set_xlim(-0.02, 1.02)
        ax.set_xlabel("Band size ρ (share of dimensions kept)")
        ax.set_ylabel("Mean squared error on hidden levels")
        S.style_axes(ax, grid="y")
        ax = axs[1]
        ys = list(range(len(NULL_ROWS)))[::-1]
        for y, (graph, stalks, label) in zip(ys, NULL_ROWS):
            r = nl[(nl.graph == graph) & (nl.stalks == stalks)].iloc[0]
            color = F.FORM[stalks][0]
            ax.barh(y, r.null_hi - r.null_lo, left=r.null_lo, height=0.5, color=S.tint(color, 0.28), lw=0)
            ax.plot(r.mse, y, "o", color=color, ms=3.4)
        ax.axvline(none, color=S.INK_2, lw=0.9, ls="-.")
        ax.set_yticks(ys)
        ax.set_yticklabels([r[2] for r in NULL_ROWS])
        ax.set_xlim(0.4, 1.6)
        ax.set_xlabel("Error at ρ = 0 (first eigenspace)")
        S.style_axes(ax, grid="x")
        handles.append(Patch(color=S.tint(S.INK_2, 0.28), label="Null: observed workers from other runs, 95%"))
        fig.legend(handles=handles, loc="outside upper center", ncol=3, frameon=False)
        F.save(fig, "fig4_denoise")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
