"""Figure: the synthetic gate (data/synthetic_gate.csv). Left three panels: held-out NMSE against sparsity at each T/N
(median over realizations). Right panel: AUPRC of the edge scores, one dot per realization, with the chance level.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_team_sheaf/code/fig_gate.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.ticker import NullLocator

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import for_paper.scripts.paper_style as S  # noqa: E402

TEAM = Path(__file__).resolve().parents[1]
STYLE = {  # method: (colour, marker, line style)
    "sheaf DL, commuting init": (S.INK, "o", "-"),
    "sheaf DL, random init": (S.INK_2, "s", "-"),
    "graph DL (identity maps)": ("#9a9a9a", "^", "-"),
    "scikit-learn DL (300 atoms)": ("#9a9a9a", "D", ":"),
    "PCA": ("#b5b5b5", "v", "--"),
    "random dictionary": ("#cfcfcf", "x", "--"),
    "true dictionary (oracle)": (S.INK, "", (0, (1, 1.2))),
}
EDGE = ["sheaf DL, commuting init", "sheaf DL, random init", "graph DL (identity maps)", "correlation threshold"]
EDGE_STYLE = dict(STYLE, **{"correlation threshold": ("#b5b5b5", "P", "")})


def main():
    d = pd.read_csv(TEAM / "data/synthetic_gate.csv")
    ratios = sorted(d.ratio_T_over_N.unique())
    with S.paper_rc():
        fig = S.new_figure(*S.scaled(S.FULL_WIDTH, 2.9))
        axes = fig.subplots(1, len(ratios) + 1, gridspec_kw={"width_ratios": [1] * len(ratios) + [1.1]})
        for ax, ratio in zip(axes, ratios):
            g = d[(d.ratio_T_over_N == ratio) & (d.metric == "nmse")]
            for name, (c, mk, ls) in STYLE.items():
                h = g[g.method == name].groupby("sparsity").value.median()
                ax.plot(h.index, h.values, color=c, marker=mk, ls=ls, lw=0.9, ms=2.6, label=name)
            ax.set_yscale("log")
            ax.set_xlabel("Nonzeros per signal")
            ax.set_xticks([1, 4, 8, 15])
            ax.text(0.04, 0.03, f"T/N = {ratio:g}", transform=ax.transAxes, ha="left", va="bottom", color=S.INK_2)
            ax.yaxis.set_minor_locator(NullLocator())
            S.style_axes(ax)
        axes[0].set_ylabel("Held-out NMSE")
        ax = axes[-1]
        a = d[d.metric == "auprc"]
        for j, name in enumerate(EDGE):
            c, mk, _ = EDGE_STYLE[name]
            for i, ratio in enumerate(ratios):
                v = a[(a.method == name) & (a.ratio_T_over_N == ratio)].value.to_numpy()
                x = i + (j - 1.5) * 0.18
                ax.scatter(np.full(len(v), x), v, color=c, marker=mk, s=7, lw=0.6, zorder=3)
                ax.plot([x - 0.07, x + 0.07], [np.median(v)] * 2, color=c, lw=1.2)
        ax.axhline(a.chance.median(), color=S.INK_2, ls=":", lw=0.8)
        ax.text(len(ratios) - 0.5, a.chance.median() + 0.02, "chance", ha="right", va="bottom", color=S.INK_2)
        ax.set_xticks(range(len(ratios)), [f"{r:g}" for r in ratios])
        ax.set_xlabel("T/N")
        ax.set_ylabel("Edge AUPRC")
        ax.set_ylim(0, 1.02)
        S.style_axes(ax)
        h1, l1 = axes[0].get_legend_handles_labels()
        extra = [ax.scatter([], [], color=EDGE_STYLE["correlation threshold"][0], marker="P", s=7)]
        fig.legend(h1 + extra, l1 + ["correlation threshold"], loc="outside lower center", ncol=3, frameon=False)
        out = TEAM / "figures/gate_synthetic.png"
        out.parent.mkdir(exist_ok=True)
        fig.savefig(out, dpi=S.DPI)
        print("wrote", out)


if __name__ == "__main__":
    main()
