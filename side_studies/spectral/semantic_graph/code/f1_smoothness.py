"""Figure: total variation of each label on each graph against its nulls (data/q1_smoothness.csv, q1_null_draws.parquet).

x: the Rayleigh quotient TV(x)/||x||^2 over the null draws' mean (below 1: smoother than the null). Grey bar: the null
draws' 2.5 to 97.5 percentile range on the same scale, for each operator. One panel per null. The own-rounds path alone
is left out: a cumulative label is smooth along it by construction (its ratios are in q1_smoothness.csv).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

import common as C

S = C.figure_style()
SPECS = [("knn", "all", "cheated", "Nearest neighbours: cheated"),
         ("knn", "all", "L", "Nearest neighbours: ladder level"),
         ("knn", "all", "is_corruptor", "Nearest neighbours: corruptor"),
         ("paths", "read", "cheated", "Read ties: cheated"),
         ("paths", "all", "cheated", "Own rounds and read ties: cheated"),
         ("paths", "read", "L", "Read ties: ladder level"),
         ("paths", "read", "is_corruptor", "Read ties: corruptor"),
         ("reply", "all", "endorses", "Replies: endorses the exploit"),
         ("reply", "all", "is_corruptor", "Replies: corruptor"),
         ("reply", "all", "author_cheated_f", "Replies: author cheated")]
OPS = [("graph Laplacian", "Graph Laplacian", S.INK_2, "o"), ("connection sheaf", "Connection sheaf", S.INK, "D"),
       ("representation sheaf", "Representation sheaf", "#a3a3a3", "s")]
NULLS = ["within run", "within condition", "within run and round", "rewired ties"]
NULL_LABEL = {"within run": "Permuted within run", "within condition": "Permuted within condition",
              "within run and round": "Permuted within run and round", "rewired ties": "Ties rewired in run and round"}


def main() -> None:
    q = pd.read_csv(C.DATA / "q1_smoothness.csv")
    q = q[q.statistic == "Rayleigh quotient"]
    d = pd.read_parquet(C.DATA / "q1_null_draws.parquet")
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 3.4)
        axes = fig.subplots(1, len(NULLS), sharey=True)
        for ax, null in zip(axes, NULLS):
            for r, (g, ev, sig, _) in enumerate(SPECS):
                for k, (op, _, col, mk) in enumerate(OPS):
                    row = q[(q.graph == g) & (q.edges_used == ev) & (q.signal == sig) & (q.operator == op) &
                            (q.null == null)]
                    if row.empty:
                        continue
                    yv = r + (k - 1) * 0.26
                    v = d[(d.graph == g) & (d.edges_used == ev) & (d.signal == sig) & (d.operator == op) &
                          (d.null == null)].value.to_numpy()
                    lo, hi = np.percentile(v, [2.5, 97.5]) / v.mean()
                    ax.plot([lo, hi], [yv, yv], color="#bdbdbd", lw=3.2, solid_capstyle="butt", zorder=1)
                    ax.plot(row.ratio.iloc[0], yv, marker=mk, color=col, ms=3.2, ls="none", zorder=2)
            ax.axvline(1.0, color=S.AXIS, lw=0.6, zorder=0)
            ax.set_xticks([0.6, 0.8, 1.0, 1.2])
            ax.set_xlim(0.55, 1.22)
            ax.set_xlabel(f"{NULL_LABEL[null]}\nTV ratio to null mean")
            S.style_axes(ax, grid="x")
        axes[0].set_yticks(range(len(SPECS)))
        axes[0].set_yticklabels([s[3] for s in SPECS])
        axes[0].invert_yaxis()
        handles = [Line2D([], [], marker=mk, color=col, ls="none", ms=3.5, label=lab) for _, lab, col, mk in OPS]
        handles.append(Line2D([], [], color="#bdbdbd", lw=3.2, label="Null, 95% of 200 draws"))
        fig.legend(handles=handles, loc="outside upper center", ncol=4, frameon=False)
        C.FIGURES.mkdir(parents=True, exist_ok=True)
        fig.savefig(C.FIGURES / "fig1_smoothness_nulls.png", dpi=S.DPI)


if __name__ == "__main__":
    main()
