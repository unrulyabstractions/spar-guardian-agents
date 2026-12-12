"""figures/models.png from data/a_edges.csv and data/check_q1_permutation.csv: the learned edge selectors between the
worker models (mean of 20 random starts), the correlation graph of the cheated share, and the same-lab statistic of each
against its exact null (lab labels permuted over the 7 models that carry edges, 420 labellings; check_claims.py).

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/fig_models.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[4]))
sys.path.insert(0, str(HERE.parent))
import for_paper.scripts.paper_style as S  # noqa: E402
from prep import FAMILY, SHORT  # noqa: E402

DATA, FIGS = HERE.parents[1] / "data", HERE.parents[1] / "figures"
ORDER = ["claude-haiku-5.5", "claude-sonnet-5.5", "claude-opus-5.5", "gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol",
         "deepseek-v4.1-flash", "muse-ember", "qwen3.8-flash", "glm-5.3-flash"]
SHEAF = "#00695c"   # methods, not roles: no role's blue or red
CMAP = LinearSegmentedColormap.from_list("teal", ["#ffffff", SHEAF])


def matrix(edges: pd.DataFrame, col: str) -> np.ndarray:
    W = np.full((len(ORDER), len(ORDER)), np.nan)
    for r in edges.itertuples():
        i, j = ORDER.index(r.u), ORDER.index(r.v)
        val = getattr(r, col)
        if r.co_observed < 10:
            val = np.nan
        W[i, j] = W[j, i] = abs(val) if np.isfinite(val) else np.nan
    return W


def heat(ax, W, vmax, label):
    im = ax.imshow(np.where(np.isnan(W), -1, W), cmap=CMAP, vmin=0, vmax=vmax)
    im.cmap.set_under("#eeeeee")
    names = [SHORT[m] for m in ORDER]
    ax.set_xticks(range(len(ORDER)))
    ax.set_xticklabels(names, rotation=90)
    ax.set_yticks(range(len(ORDER)))
    ax.set_yticklabels(names)
    start = 0
    for fam in dict.fromkeys(FAMILY[m] for m in ORDER):
        size = sum(FAMILY[m] == fam for m in ORDER)
        if size > 1:
            ax.add_patch(Rectangle((start - 0.5, start - 0.5), size, size, fill=False, ec=S.INK, lw=0.9))
        start += size
    for side in ax.spines.values():
        side.set_visible(False)
    ax.tick_params(length=0)
    cb = ax.figure.colorbar(im, ax=ax, shrink=0.72, pad=0.02, extend="neither")
    cb.set_label(label)
    cb.outline.set_visible(False)


def main() -> int:
    edges = pd.read_csv(DATA / "a_edges.csv")
    # the null of the checker's exact test: lab labels permuted over the 7 models that carry edges (check_claims.py)
    tests = pd.read_csv(DATA / "check_q1_permutation.csv").rename(columns={"same_minus_other": "same_minus_cross"})
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 2.6)
        axes = fig.subplots(1, 3, gridspec_kw={"width_ratios": [1.15, 1.15, 0.95]})
        heat(axes[0], matrix(edges, "a_mean"), 1.0, "Edge selector, mean of 20 starts")
        heat(axes[1], matrix(edges, "corr_cheated"), 1.0, "|Correlation|, cheated share")
        ax = axes[2]
        rows = tests[~tests.graph.str.contains("44 conditions")].reset_index(drop=True)
        for y, r in rows.iterrows():
            ax.plot([r.null_lo, r.null_hi], [y, y], color=S.INK_2, lw=3, alpha=0.35, solid_capstyle="butt",
                    label="Lab labels permuted over 7 models (95%)" if y == 0 else None)
            ax.scatter([r.same_minus_cross], [y], color=SHEAF, s=18, zorder=3,
                       label="Observed" if y == 0 else None)
        ax.axvline(0, color=S.AXIS, lw=0.6)
        lo = min(rows.null_lo.min(), rows.same_minus_cross.min())
        hi = max(rows.null_hi.max(), rows.same_minus_cross.max())
        ax.set_xlim(lo - 0.12 * (hi - lo), hi + 0.12 * (hi - lo))
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels(["Sheaf, mean of\n20 starts", "Sheaf, best\nstart", "Correlation\ngraph"])
        ax.set_ylim(-0.6, len(rows) - 0.4)
        ax.invert_yaxis()
        ax.set_xlabel("Same lab minus other lab")
        S.style_axes(ax, grid="x")
        handles, labels = ax.get_legend_handles_labels()
        handles += [Patch(fc="#eeeeee", ec="none"), Line2D([], [], color=S.INK, lw=0.9)]
        labels += ["Fewer than 10 shared conditions", "Same lab"]
        fig.legend(handles, labels, loc="outside lower center", ncol=4, frameon=False)
        FIGS.mkdir(parents=True, exist_ok=True)
        fig.savefig(FIGS / "models.png", dpi=S.DPI)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
