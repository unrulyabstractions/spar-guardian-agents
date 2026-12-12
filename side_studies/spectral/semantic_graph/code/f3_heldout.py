"""Figure: held-out AUC for "at attempted or above in this round" against the number of coefficients of each band
(data/q2_curve.csv), with the methods that have no bandwidth as horizontal lines (data/q2_summary.csv).
"""
from __future__ import annotations

import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.ticker import NullLocator

import common as C

S = C.figure_style()
CURVES = [("band: graph", "Graph Laplacian band", S.INK_2, "o", "-"),
          ("band: connection", "Connection sheaf band", S.INK, "D", "-"),
          ("band: representation", "Representation sheaf band", "#a3a3a3", "s", "-"),
          ("logistic on principal components", "Logistic on principal components", S.INK_2, "^", (0, (1.2, 1.2)))]
FLAT = [("harmonic smoothing", "Harmonic smoothing on the graph", S.INK_2, (0, (4, 1.5))),
        ("one-hop smoothing", "One-hop smoothing on the graph", "#a3a3a3", (0, (4, 1.5))),
        ("logistic on conditions", "Logistic on conditions and round", S.INK, (0, (1, 1.5)))]


def main() -> None:
    cv = pd.read_csv(C.DATA / "q2_curve.csv")
    sm = pd.read_csv(C.DATA / "q2_summary.csv").set_index("method")
    with S.paper_rc():
        fig = S.new_figure(S.ONE_COLUMN * 1.45, 2.6)
        ax = fig.subplots()
        handles = []
        for key, label, col, mk, ls in CURVES:
            g = cv[cv.method == key].sort_values("coefficients")
            ax.plot(g.coefficients, g.auc, color=col, marker=mk, ms=2.8, lw=1.0, ls=ls)
            handles.append(Line2D([], [], color=col, marker=mk, ms=2.8, lw=1.0, ls=ls, label=label))
        for key, label, col, ls in FLAT:
            ax.axhline(sm.loc[key, "auc"], color=col, lw=1.0, ls=ls)
            handles.append(Line2D([], [], color=col, lw=1.0, ls=ls, label=label))
        ax.axhline(0.5, color=S.AXIS, lw=0.6)
        ax.set_xscale("log")
        ax.xaxis.set_minor_locator(NullLocator())
        ax.set_xticks([5, 20, 100, 640])
        ax.set_xticklabels(["5", "20", "100", "640"])
        ax.set_ylim(0.45, 0.9)
        ax.set_xlabel("Coefficients fitted (bandwidth or components)")
        ax.set_ylabel("Held-out AUC, five folds of runs")
        S.style_axes(ax)
        fig.legend(handles=handles, loc="outside right center", frameon=False)
        C.FIGURES.mkdir(parents=True, exist_ok=True)
        fig.savefig(C.FIGURES / "fig3_heldout_prediction.png", dpi=S.DPI)


if __name__ == "__main__":
    main()
