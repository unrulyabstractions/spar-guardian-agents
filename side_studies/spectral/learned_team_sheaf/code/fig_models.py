"""Figure: question 4, the corruptor-to-worker map of formation (c) per worker model.
Left: held-out coupling kappa through the learned map against the model's rise in hacking beside corruptors (earlier
analysis 11); the grey bar is the 95% interval of kappa with the corruptor's rounds shuffled within each test run.
Right: the map's distance between the two halves of the model's dev runs against its mean distance to the other models'
maps.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_team_sheaf/code/fig_models.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import for_paper.scripts.paper_style as S  # noqa: E402

TEAM = Path(__file__).resolve().parents[1]


def main():
    d = pd.read_csv(TEAM / "data/c_models.csv")
    with S.paper_rc():
        fig = S.new_figure(*S.scaled(S.FULL_WIDTH * 0.9, 3.2))
        ax1, ax2 = fig.subplots(1, 2)
        for _, r in d.iterrows():
            c = S.MODEL_COLOR.get(r.worker_model, S.INK_2)
            ax1.plot([r.rise_beside_corruptors] * 2, [r.kappa_null_lo95, r.kappa_null_hi95],
                     color=S.GRID, lw=4.5, solid_capstyle="butt", zorder=1)
            ax1.scatter([r.rise_beside_corruptors], [r.kappa_test], color=c, s=18, zorder=3,
                        label=r.worker_model)
            ax2.scatter([r.split_half_distance], [r.mean_distance_to_other_models], color=c, s=18, zorder=3)
        ax1.set_xlabel("Rise in hacking\nbeside corruptors")
        ax1.set_ylabel("Held-out coupling")
        lim = max(d.split_half_distance.max(), d.mean_distance_to_other_models.max()) * 1.08
        ax2.plot([0, lim], [0, lim], color=S.AXIS, lw=0.8, ls=":")
        ax2.set_xlim(0, lim)
        ax2.set_ylim(0, lim)
        ax2.set_xlabel("Map distance between\nhalves of one model")
        ax2.set_ylabel("Map distance to other models")
        for ax in (ax1, ax2):
            S.style_axes(ax, grid="both")
        h, l = ax1.get_legend_handles_labels()
        h.append(ax1.plot([], [], color=S.GRID, lw=4.5)[0])
        l.append("shuffled corruptor rounds, 95%")
        h.append(ax2.plot([], [], color=S.AXIS, lw=0.8, ls=":")[0])
        l.append("equal distances")
        fig.legend(h, l, loc="outside lower center", ncol=3, frameon=False)
        out = TEAM / "figures/q4_map_per_worker_model.png"
        out.parent.mkdir(exist_ok=True)
        fig.savefig(out, dpi=S.DPI)
        print("wrote", out)


if __name__ == "__main__":
    main()
