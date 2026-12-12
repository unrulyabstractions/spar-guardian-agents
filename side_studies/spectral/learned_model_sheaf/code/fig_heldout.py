"""figures/heldout.png from data/a_heldout.csv, a_heldout_null.csv, b_heldout.csv and c_heldout.csv: the held-out
squared error of the cheated share by method in each formation (mean over 5 folds, whiskers the fold range); in (a)
the shaded band is the sheaf fitted on conditions shuffled within each model (range of the 10 draws' fold means).

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/fig_heldout.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[4]))
import for_paper.scripts.paper_style as S  # noqa: E402

DATA, FIGS = HERE.parents[1] / "data", HERE.parents[1] / "figures"
SHEAF = "#00695c"   # methods, not roles: no role's blue or red
PANELS = (("a_heldout.csv", "mse_cheated", None, "(a) Models as nodes"),
          ("b_heldout.csv", "mse_share", "q_cheated", "(b) Conditions as nodes"),
          ("c_heldout.csv", "mse_share", "q_cheated", "(c) Two layers"))


def main() -> int:
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH * 0.72, 5.0)
        axes = fig.subplots(3, 1, sharex=True, gridspec_kw={"height_ratios": [7, 7, 6]})
        for ax, (name, col, coord, label) in zip(axes, PANELS):
            df = pd.read_csv(DATA / name)
            if coord:
                df = df[df.coordinate == coord]
            g = df.groupby("method")[col]
            stat = pd.DataFrame({"mean": g.mean(), "lo": g.min(), "hi": g.max()}).sort_values("mean",
                                                                                              ascending=False)
            for y, (method, r) in enumerate(stat.iterrows()):
                color = SHEAF if method == "sheaf DL" else S.INK_2
                ax.plot([r.lo, r.hi], [y, y], color=color, lw=0.8, alpha=0.6)
                ax.scatter([r["mean"]], [y], color=color, s=16, zorder=3)
            if name == "a_heldout.csv":
                null = pd.read_csv(DATA / "a_heldout_null.csv").groupby("draw").mse_cheated.mean()
                ax.axvspan(null.min(), null.max(), color=SHEAF, alpha=0.12, lw=0)
            ax.set_yticks(range(len(stat)))
            ax.set_yticklabels([m[0].upper() + m[1:] for m in stat.index])
            ax.set_ylim(-0.6, len(stat) - 0.4)
            ax.yaxis.set_label_position("right")
            ax.set_ylabel(label)
            ax.set_xlim(0, 0.17)
            S.style_axes(ax, grid="x")
        axes[-1].set_xlabel("Held-out squared error, cheated share")
        handles = [Line2D([], [], marker="o", ls="-", lw=0.8, color=SHEAF, ms=4),
                   Line2D([], [], marker="o", ls="-", lw=0.8, color=S.INK_2, ms=4),
                   Patch(fc=SHEAF, alpha=0.12, ec="none")]
        labels = ["Sheaf DL (fold range)", "Baseline (fold range)", "Sheaf DL, conditions shuffled"]
        fig.legend(handles, labels, loc="outside lower center", ncol=3, frameon=False)
        FIGS.mkdir(parents=True, exist_ok=True)
        fig.savefig(FIGS / "heldout.png", dpi=S.DPI)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
