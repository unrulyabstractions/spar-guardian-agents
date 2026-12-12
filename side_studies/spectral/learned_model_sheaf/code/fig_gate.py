"""figures/gate.png from data/synthetic_gate.csv and data/synthetic_gate_auprc.csv: edge recovery (AUPRC of the
learned edge selectors by samples per signal dimension, against chance) and held-out reconstruction error by sparsity
at each ratio.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/fig_gate.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[4]))
import for_paper.scripts.paper_style as S  # noqa: E402

DATA, FIGS = HERE.parents[1] / "data", HERE.parents[1] / "figures"
# Methods, not roles: no series wears a role's colour (admonishers blue, corruptors red) or a model's colour.
SHEAF, SHEAF_LIGHT, OTHER = "#00695c", "#4db6ac", "#8d6e63"
STYLE = {
    "true dictionary (oracle)": ("True dictionary", S.INK, "-", "o"),
    "sheaf DL, known edges": ("Sheaf DL, known edges", SHEAF, "-", "s"),
    "sheaf DL, learned edges, random init": ("Sheaf DL, learned edges", SHEAF_LIGHT, "-", "^"),
    "sheaf DL, learned edges, commuting init": ("Sheaf DL, commuting start", "#9e9e9e", ":", "v"),
    "unstructured dictionary (MOD, 300 atoms)": ("Unstructured dictionary", OTHER, "--", "D"),
    "PCA (rank = sparsity)": ("PCA", "#546e7a", "-.", "<"),
    "random dictionary (300 atoms)": ("Random dictionary", S.INK_2, (0, (1, 1)), "x"),
}


def main() -> int:
    nm = pd.read_csv(DATA / "synthetic_gate.csv")
    au = pd.read_csv(DATA / "synthetic_gate_auprc.csv")
    ratios = sorted(nm.T_over_N.unique())
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 2.7)
        axes = fig.subplots(1, 1 + len(ratios), gridspec_kw={"width_ratios": [1.1] + [1] * len(ratios)})
        ax = axes[0]
        last = au[au.iteration == au.iteration.max()]
        for i, (method, off) in enumerate((("sheaf DL, learned edges, random init", -0.12),
                                           ("sheaf DL, learned edges, commuting init", 0.12))):
            name, color, _, marker = STYLE[method]
            sub = last[last.method == method]
            for j, r in enumerate(ratios):
                vals = sub[sub.T_over_N == r].auprc.values
                ax.scatter(np.full(len(vals), j + off), vals, s=9, color=color, marker=marker, alpha=0.5, lw=0.4,
                           zorder=3)
                ax.plot([j + off - 0.1, j + off + 0.1], [np.median(vals)] * 2, color=color, lw=1.4, zorder=4,
                        label=name if j == 0 else None)
        chance = ax.axhline(last.chance.iloc[0], color=S.INK_2, lw=0.8, ls="--", label="Chance (AUPRC)")
        ax.set_xticks(range(len(ratios)))
        ax.set_xticklabels([f"{r:g}" for r in ratios])
        ax.set_xlabel("Samples per dimension (T/N)")
        ax.set_ylabel("Edge recovery (AUPRC)")
        ax.set_ylim(0, 1.04)
        S.style_axes(ax)
        for ax, r in zip(axes[1:], ratios):
            sub = nm[nm.T_over_N == r]
            for method, (name, color, ls, marker) in STYLE.items():
                g = sub[sub.method == method].groupby("sparsity").test_nmse
                med, lo, hi = g.median(), g.quantile(0.25), g.quantile(0.75)
                ax.fill_between(med.index, lo, hi, color=color, alpha=0.12, lw=0)
                ax.plot(med.index, med.values, color=color, ls=ls, marker=marker, ms=2.6, lw=0.9, label=name)
            ax.set_yscale("log")
            ax.set_ylim(1e-5, 2)
            ax.set_xlabel(f"Nonzeros, T/N = {r:g}")
            ax.set_xticks([1, 2, 4, 6, 8])
            ax.tick_params(which="minor", length=0)
            S.style_axes(ax)
            if ax is axes[1]:
                ax.set_ylabel("Held-out NMSE")
            else:
                ax.set_yticklabels([])
        handles, labels = axes[1].get_legend_handles_labels()
        fig.legend(handles + [chance], labels + [chance.get_label()], loc="outside lower center", ncol=4,
                   frameon=False, handlelength=2.2)
        FIGS.mkdir(parents=True, exist_ok=True)
        fig.savefig(FIGS / "gate.png", dpi=S.DPI)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
