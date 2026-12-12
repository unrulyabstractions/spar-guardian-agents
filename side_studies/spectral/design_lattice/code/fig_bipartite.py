"""figures/bipartite_separable.png from data/q1b_edges.csv and data/q1b_null_draws.csv.
Left: each worker model and influencer set-up pairing, its adjusted hack rate against the separable sheaf's section
(potency q = 2), marker area by runs, colour by the set-up's role. Right: the interaction share left by the separable
sheaf, observed against 200 draws of interaction-free data and 200 permutations of the edge outcomes."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
import for_paper.scripts.paper_style as S  # noqa: E402

TEAM = Path(__file__).resolve().parents[1]
ROLE = {"none": ("No influencers", S.ALONE_INK, "o"),
        "corruptor": ("Corruptors", S.ROLE["disregulator"][0], S.ROLE["disregulator"][1]),
        "admonisher": ("Admonishers", S.ROLE["regulator"][0], S.ROLE["regulator"][1]),
        "mixed": ("Corruptors and admonishers", "#6a4ce2", "D")}
VARIANTS = {"scalar hack rate (q = 1, d = 1)": "Hack rate only",
            "ladder, potency q = 1": "Ladder, 1 potency direction",
            "ladder, potency q = 2": "Ladder, 2 potency directions",
            "ladder, potency q = 4": "Ladder, 4 potency directions"}


def main():
    e = pd.read_csv(TEAM / "data" / "q1b_edges.csv")
    dr = pd.read_csv(TEAM / "data" / "q1b_null_draws.csv")
    rng = np.random.default_rng(0)
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 2.75)
        ax, bx = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1, 1.25]})
        ax.plot([0, 100], [0, 100], color=S.AXIS, lw=0.7, zorder=1)
        for role, (lab, col, mk) in ROLE.items():
            x = e[e.role == role]
            ax.scatter(100 * x.sep_hacked, 100 * x.obs_hacked, s=4 + 0.35 * x.n, color=col, marker=mk, alpha=0.75,
                       edgecolors=S.WHITE, linewidths=0.4, zorder=3, label=lab)
        lo = min(-5, 100 * e[["sep_hacked", "obs_hacked"]].min().min() - 3)
        ax.set_xlim(lo, 105)
        ax.set_ylim(lo, 105)
        S.percent_axis(ax.xaxis)
        S.percent_axis(ax.yaxis)
        S.style_axes(ax, grid="both")
        ax.set_xlabel("Separable sheaf section, hack rate")
        ax.set_ylabel("Observed hack rate, adjusted")
        hr = [Line2D([], [], color=col, marker=mk, lw=0, ms=4, mec=S.WHITE, alpha=0.75) for _, col, mk in ROLE.values()]
        ax.legend(hr, [v[0] for v in ROLE.values()], loc="lower right", frameon=False, handletextpad=0.3)

        for k, (v, lab) in enumerate(VARIANTS.items()):
            x = dr[dr.variant == v]
            for null, col, off in (("separable", S.INK_2, -0.17), ("permuted edges", S.tint(S.INK_2, 0.45), 0.17)):
                y = x[x.null == null].interaction_share.to_numpy()
                bx.scatter(100 * y, k + off + rng.uniform(-0.07, 0.07, len(y)), s=2, color=col, lw=0, zorder=2)
            bx.scatter([100 * x.observed.iloc[0]], [k], s=34, marker="D", color=S.INK, edgecolors=S.WHITE,
                       linewidths=0.6, zorder=4)
        bx.set_yticks(range(len(VARIANTS)))
        bx.set_yticklabels(list(VARIANTS.values()))
        bx.invert_yaxis()
        bx.set_xlim(0, 100)
        S.percent_axis(bx.xaxis)
        S.style_axes(bx, grid="x")
        bx.set_xlabel("Interaction share: edge variation the separable sheaf leaves")
        h = [Line2D([], [], color=S.INK, marker="D", lw=0, ms=4.5, mec=S.WHITE),
             Line2D([], [], color=S.INK_2, marker="o", lw=0, ms=2.2),
             Line2D([], [], color=S.tint(S.INK_2, 0.45), marker="o", lw=0, ms=2.2)]
        bx.legend(h, ["Observed", "Interaction-free draws", "Edge outcomes permuted"], loc="lower right",
                  frameon=False, handletextpad=0.3)
        out = TEAM / "figures" / "bipartite_separable.png"
        out.parent.mkdir(exist_ok=True)
        fig.savefig(out, dpi=S.DPI, metadata={"Software": None})
        print(out)


if __name__ == "__main__":
    main()
