"""figures/sampling_heldout.png from data/q2_sampling.csv: held-out Brier score of the conditions not chosen, against
the number of conditions chosen, for Algorithm 1 on the ladder sheaf and for random choice; mean and range over 5
splits by run_id. The horizontal line is the logistic regression fitted on every training run."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
import for_paper.scripts.paper_style as S  # noqa: E402

TEAM = Path(__file__).resolve().parents[1]
REC = {"gsp": ("Plain Laplacian", S.INK_2), "sheaf_count": ("Ladder sheaf", "#00897b"),
       "sheaf_main": ("Main-effects sheaf", "#6a4ce2"), "logistic": ("Logistic regression, no graph", "#bb8811")}
DES = {"greedy_sheaf": ("Algorithm 1 on the ladder sheaf", "-", "o"), "random": ("Random conditions", (0, (3, 1.6)), "s")}
GRAPHS = {"lattice": "factor lattice", "knn": "outcome-profile kNN graph"}


def main():
    d = pd.read_csv(TEAM / "data" / "q2_sampling.csv")
    ref = d[d.recovery == "logistic_all"].brier
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 2.7)
        fig.get_layout_engine().set(wspace=0.08)
        axes = fig.subplots(1, 2, sharey=True)
        for ax, (g, gname) in zip(axes, GRAPHS.items()):
            x = d[d.graph == g]
            ax.axhspan(ref.min(), ref.max(), color=S.tint(S.INK, 0.12), lw=0, zorder=0)
            ax.axhline(ref.mean(), color=S.INK, lw=0.7, ls=(0, (5, 1.5, 1, 1.5)), zorder=1)
            for k, (rec, (rl, col)) in enumerate(REC.items()):
                for des, (dl, ls, mk) in DES.items():
                    y = x[(x.recovery == rec) & (x.design == des)].groupby("budget").brier
                    b = np.array(sorted(x.budget.unique())) * (1 + 0.035 * (k - 1.5))
                    m, lo, hi = y.mean().to_numpy(), y.min().to_numpy(), y.max().to_numpy()
                    ax.vlines(b, lo, hi, color=col, lw=0.6, alpha=S.WHISKER_ALPHA, zorder=2)
                    ax.plot(b, m, color=col, ls=ls, lw=1.1, marker=mk, ms=2.6,
                            mfc=col if des == "greedy_sheaf" else S.WHITE, mec=col, mew=0.7, zorder=3)
            ax.set_xscale("log", base=2)
            bud = sorted(x.budget.unique())
            ax.set_xticks(bud)
            ax.set_xticklabels([str(v) for v in bud])
            ax.minorticks_off()
            S.style_axes(ax)
            ax.set_xlabel(f"Conditions chosen, {gname}")
        axes[0].set_ylabel("Held-out Brier score")
        hr = [Line2D([], [], color=c, lw=1.1) for _, c in REC.values()]
        hd = [Line2D([], [], color=S.INK_2, ls=ls, lw=1.1, marker=mk, ms=2.6,
                     mfc=S.INK_2 if k == "greedy_sheaf" else S.WHITE, mec=S.INK_2) for k, (_, ls, mk) in DES.items()]
        hx = [Line2D([], [], color=S.INK, lw=0.7, ls=(0, (5, 1.5, 1, 1.5)))]
        axes[0].legend(hr, [v[0] for v in REC.values()], loc="upper right", frameon=False, handlelength=1.8)
        axes[1].legend(hd + hx, [v[0] for v in DES.values()] + ["Logistic regression, every training run"],
                       loc="upper right", frameon=False, handlelength=2.4)
        out = TEAM / "figures" / "sampling_heldout.png"
        out.parent.mkdir(exist_ok=True)
        fig.savefig(out, dpi=S.DPI, metadata={"Software": None})
        print(out)


if __name__ == "__main__":
    main()
