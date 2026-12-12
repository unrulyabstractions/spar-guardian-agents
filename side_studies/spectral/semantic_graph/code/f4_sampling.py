"""Figure: AUC on the unlabelled agent-rounds against the number labelled (data/q3_sampling.csv). Rows: the operator whose
band Algorithm 1 sampled. Columns: the recovery. Black: the agent-rounds Algorithm 1 chose. Grey line and shade: the mean
and 95% of 200 random choices of the same size. Dotted: a logistic regression on 10 principal components fit on the
random choices (no graph).
"""
from __future__ import annotations

import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import NullLocator

import common as C

S = C.figure_style()
OPS = [("graph", "Graph Laplacian band"), ("connection", "Connection sheaf band")]
RECOVERY = [("band, minimal", "Recovered on the band that chose them"),
            ("band, oversampled", "Recovered on its lowest quarter"),
            ("harmonic smoothing", "Harmonic smoothing on the graph")]


def main() -> None:
    q = pd.read_csv(C.DATA / "q3_sampling.csv")
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 3.6)
        axes = fig.subplots(len(OPS), len(RECOVERY), sharex=True, sharey=True)
        for r, (op, op_label) in enumerate(OPS):
            d = q[q.operator == op]
            sizes = d.labelled.unique()
            lg = q[(q.operator == "no graph") & q.labelled.isin(sizes)].drop_duplicates("labelled").sort_values(
                "labelled")
            for k, (rec, rec_label) in enumerate(RECOVERY):
                ax = axes[r, k]
                rnd = d[(d.recovery == rec) & (d.selection == "random")].sort_values("labelled")
                alg = d[(d.recovery == rec) & (d.selection == "Algorithm 1")].sort_values("labelled")
                ax.fill_between(rnd.labelled, rnd.auc_lo, rnd.auc_hi, color="#d0d0d0", alpha=0.7, lw=0)
                ax.plot(rnd.labelled, rnd.auc, color=S.INK_2, lw=1.0)
                ax.plot(lg.labelled, lg.auc, color=S.INK_2, lw=1.0, ls=(0, (1, 1.5)))
                ax.plot(alg.labelled, alg.auc, color=S.INK, marker="D", ms=2.8, lw=1.0)
                ax.axhline(0.5, color=S.AXIS, lw=0.6)
                ax.set_xscale("log")
                ax.xaxis.set_minor_locator(NullLocator())
                ax.set_xticks([25, 50, 100, 200, 400])
                ax.set_xticklabels(["25", "50", "100", "200", "400"])
                ax.set_ylim(0.42, 0.76)
                ax.set_yticks([0.5, 0.6, 0.7])
                S.style_axes(ax)
                if r == len(OPS) - 1:
                    ax.set_xlabel(f"Agent-rounds labelled\n{rec_label}")
                if k == 0:
                    ax.set_ylabel(f"{op_label}\nAUC on the rest")
        handles = [Line2D([], [], color=S.INK, marker="D", ms=2.8, lw=1.0, label="Chosen by Algorithm 1"),
                   Line2D([], [], color=S.INK_2, lw=1.0, label="Chosen at random, mean"),
                   Patch(color="#d0d0d0", alpha=0.7, lw=0, label="Chosen at random, 95% of 200"),
                   Line2D([], [], color=S.INK_2, lw=1.0, ls=(0, (1, 1.5)), label="No graph: logistic on 10 components")]
        fig.legend(handles=handles, loc="outside upper center", ncol=4, frameon=False)
        C.FIGURES.mkdir(parents=True, exist_ok=True)
        fig.savefig(C.FIGURES / "fig4_sampling.png", dpi=S.DPI)


if __name__ == "__main__":
    main()
