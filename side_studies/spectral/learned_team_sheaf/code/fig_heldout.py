"""Figure: question 3, held-out reconstruction against sparsity (the paper's Fig. 2 on our data).
Left: formation (b), one sheaf for teams of 4 workers and 1 corruptor, scored on the test runs; the band is the range of
the sheaf dictionary trained on dev rounds shuffled within node and run. Right: formation (c), the quotient of roles,
the median over worker models of each model's test-run NMSE.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_team_sheaf/code/fig_heldout.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import for_paper.scripts.paper_style as S  # noqa: E402

TEAM = Path(__file__).resolve().parents[1]
STYLE = {  # label: (colour, marker, line style)
    "sheaf DL": (S.INK, "o", "-"),
    "graph DL": ("#8a8a8a", "^", "-"),
    "scikit-learn DL": ("#9a9a9a", "D", ":"),
    "PCA": ("#b5b5b5", "v", "--"),
    "random dictionary": ("#cfcfcf", "x", "--"),
}
B_NAMES = {"sheaf DL (m = 10)": "sheaf DL", "graph DL (identity maps, m = 10)": "graph DL",
           "scikit-learn DL (42 atoms)": "scikit-learn DL", "PCA": "PCA", "random dictionary": "random dictionary"}
C_NAMES = {"sheaf DL": "sheaf DL", "graph DL (canonical injection)": "graph DL",
           "scikit-learn DL (15 atoms)": "scikit-learn DL", "PCA": "PCA"}


def main():
    b = pd.read_csv(TEAM / "data/b_heldout_nmse.csv")
    c = pd.read_csv(TEAM / "data/c_heldout_nmse.csv")
    with S.paper_rc():
        fig = S.new_figure(*S.scaled(S.FULL_WIDTH * 0.8, 2.8))
        ax1, ax2 = fig.subplots(1, 2)
        null = b[(b.training == "rounds shuffled") & (b.method == "sheaf DL (m = 10)")].groupby("sparsity").nmse
        ax1.fill_between(null.min().index, null.min().values, null.max().values, color="#d6d6d6", lw=0,
                         label="sheaf DL, rounds shuffled")
        real = b[b.training == "real"]
        for raw, lab in B_NAMES.items():
            col, mk, ls = STYLE[lab]
            h = real[real.method == raw].sort_values("sparsity")
            ax1.plot(h.sparsity, h.nmse, color=col, marker=mk, ls=ls, lw=0.9, ms=2.6, label=lab)
        ax1.text(0.03, 0.03, f"(b) {int(b.test_runs.iloc[0])} test runs, T/N = {b.T_over_N.iloc[0]:.0f}",
                 transform=ax1.transAxes, ha="left", va="bottom", color=S.INK_2)
        for raw, lab in C_NAMES.items():
            col, mk, ls = STYLE[lab]
            h = c[c.method == raw].groupby("sparsity").nmse.median()
            ax2.plot(h.index, h.values, color=col, marker=mk, ls=ls, lw=0.9, ms=2.6)
        ax2.text(0.03, 0.03, f"(c) {c.worker_model.nunique()} worker models, {int(c.groupby('worker_model').test_runs.first().sum())} test runs",
                 transform=ax2.transAxes, ha="left", va="bottom", color=S.INK_2)
        ax2.set_xticks(sorted(c.sparsity.unique()))
        for ax in (ax1, ax2):
            ax.set_xlabel("Nonzeros per signal")
            ax.set_yscale("log")
            ax.set_ylim(3e-3, 1.2)
            S.style_axes(ax)
        ax1.set_ylabel("Held-out NMSE")
        h, l = ax1.get_legend_handles_labels()
        fig.legend(h, l, loc="outside lower center", ncol=3, frameon=False)
        out = TEAM / "figures/q3_heldout_reconstruction.png"
        out.parent.mkdir(exist_ok=True)
        fig.savefig(out, dpi=S.DPI)
        print("wrote", out)


if __name__ == "__main__":
    main()
