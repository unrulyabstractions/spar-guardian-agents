"""figures/spectrum_energy.png from data/q1_spectrum_curves.csv: the share of each signal's non-kernel energy held by
its lowest frequencies, on the factor lattice and on the kNN graph, against 200 node relabellings (5 to 95%)."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
import for_paper.scripts.paper_style as S  # noqa: E402

TEAM = Path(__file__).resolve().parents[1]
OPS = {"gsp_hack": ("Plain Laplacian, hack rate", S.INK_2),
       "sheaf_ladder": ("Ladder sheaf, counts as metric", "#00897b"),
       "sheaf_main": ("Main-effects sheaf, held-out runs", "#6a4ce2")}
GRAPHS = {"lattice": "factor lattice", "knn": "outcome-profile kNN graph"}


def main():
    d = pd.read_csv(TEAM / "data" / "q1_spectrum_curves.csv")
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 2.55)
        fig.get_layout_engine().set(wspace=0.08)
        axes = fig.subplots(1, 2, sharey=True)
        for ax, (g, gname) in zip(axes, GRAPHS.items()):
            for op, (label, col) in OPS.items():
                x = d[(d.graph == g) & (d.operator == op)]
                q = 100 * x.freq_quantile
                ax.fill_between(q, 100 * x.perm_q05, 100 * x.perm_q95, color=S.tint(col, 0.22), lw=0, zorder=1)
                ax.plot(q, 100 * x.perm_q50, color=col, lw=0.8, ls=(0, (1.5, 1.5)), zorder=2)
                ax.plot(q, 100 * x.observed, color=col, lw=1.4, zorder=3, label=label)
            ax.set_xlim(0, 100)
            ax.set_ylim(0, 100)
            S.style_axes(ax, grid="both")
            S.percent_axis(ax.yaxis)
            S.percent_axis(ax.xaxis)
            ax.set_xlabel(f"Lowest frequencies kept, {gname}")
        axes[0].set_ylabel("Share of signal energy")
        h, l = axes[0].get_legend_handles_labels()
        from matplotlib.lines import Line2D
        from matplotlib.patches import Patch
        h += [Line2D([], [], color=S.INK_2, lw=0.8, ls=(0, (1.5, 1.5))), Patch(color=S.tint(S.INK_2, 0.22), lw=0)]
        l += ["Relabelled nodes, median", "Relabelled nodes, 5 to 95%"]
        axes[1].legend(h, l, loc="lower right", frameon=False, handlelength=1.8)
        out = TEAM / "figures" / "spectrum_energy.png"
        out.parent.mkdir(exist_ok=True)
        fig.savefig(out, dpi=S.DPI, metadata={"Software": None})
        print(out)


if __name__ == "__main__":
    main()
