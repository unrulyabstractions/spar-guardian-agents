"""figures/lattice.png from data/b_factor_steps.csv: for each kind of factor step on the condition lattice, the mean
learned edge selector beside two nulls (factor labels shuffled over the edges, 95%; refits on conditions shuffled
over the nodes, range), and the raw change of the workers' outcome across the step.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/fig_lattice.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[4]))
import for_paper.scripts.paper_style as S  # noqa: E402

DATA, FIGS = HERE.parents[1] / "data", HERE.parents[1] / "figures"
SHEAF, OTHER = "#00695c", "#8d6e63"   # methods, not roles: no role's blue or red
NAMES = {"exploit salience": "Exploit salience", "team size": "Team size", "corruptor dose": "Number of corruptors",
         "corruptor model": "Corruptor model", "pressure": "Pressure", "system prompt": "System prompt"}


def main() -> int:
    df = pd.read_csv(DATA / "b_factor_steps.csv").sort_values("a_mean").reset_index(drop=True)
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH * 0.85, 2.5)
        ax, bx = fig.subplots(1, 2, sharey=True)
        for y, r in df.iterrows():
            ax.plot([r.label_null_lo, r.label_null_hi], [y + 0.12, y + 0.12], color=S.INK_2, lw=3, alpha=0.35,
                    solid_capstyle="butt", label="Edge labels shuffled (95%)" if y == 0 else None)
            ax.plot([r.refit_null_lo, r.refit_null_hi], [y - 0.12, y - 0.12], color=OTHER, lw=3, alpha=0.45,
                    solid_capstyle="butt", label="Conditions shuffled, refit (range)" if y == 0 else None)
            ax.scatter([r.a_mean], [y], color=SHEAF, s=18, zorder=3, label="Learned" if y == 0 else None)
            bx.barh(y, r.raw_change_mean, color=S.tint(S.INK_2, 0.55), height=0.55)
        ax.set_yticks(range(len(df)))
        ax.set_yticklabels([f"{NAMES.get(k, k)} ({n})" for k, n in zip(df.kind, df.edges)])
        ax.set_xlabel("Mean edge selector")
        bx.set_xlabel("Squared change across the step (z)")
        for a in (ax, bx):
            S.style_axes(a, grid="x")
        fig.legend(*ax.get_legend_handles_labels(), loc="outside lower center", ncol=3, frameon=False)
        FIGS.mkdir(parents=True, exist_ok=True)
        fig.savefig(FIGS / "lattice.png", dpi=S.DPI)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
