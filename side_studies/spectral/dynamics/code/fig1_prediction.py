"""Figure 1: held-out skill on the next round's ladder level and AUC on the next round's cheating, per model
(data/q1_scores.csv). Redraws figures/fig1_prediction.png.

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/fig1_prediction.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figstyle as F  # noqa: E402

S = F.S
ROWS = [  # label, model, graph, stalks, Q, colour
    ("Persistence (no change)", "persistence", "none", "level", 0, S.INK_2),
    ("Logistic on k_cor, k_peer, k_adm", "logistic k_cor k_peer k_adm", "none", "level", 0, S.INK_2),
    ("Logistic on the run's conditions", "logistic conditions", "none", "level", 0, S.INK_2),
    ("Conditions + sheaf filter terms", "logistic conditions + filter terms", "complete", "sheaf", 2, F.FORM["sheaf"][0]),
    ("Own level, no graph", "own-level table", "complete", "gsp_w", 0, S.INK_2),
    ("Own level + graph taps, workers", "own-level table + filter taps", "complete", "gsp_w", 1, F.FORM["gsp_w"][0]),
    ("Own level + graph taps, all agents", "own-level table + filter taps", "complete", "gsp", 1, F.FORM["gsp"][0]),
    ("Own level + sheaf taps", "own-level table + filter taps", "complete", "sheaf", 1, F.FORM["sheaf"][0]),
    ("Own level + sheaf taps, reads graph", "own-level table + filter taps", "reads", "sheaf", 1, F.FORM["sheaf"][0]),
    ("Own level + representation sheaf taps", "own-level table + filter taps", "complete", "rep", 1,
     F.FORM["rep"][0]),
    ("Paper's filter, no graph (Q = 0)", "no-graph autoregression", "complete", "gsp_w", 0, S.INK_2),
    ("Paper's filter, graph Laplacian", "polynomial filter", "complete", "gsp_w", 1, F.FORM["gsp_w"][0]),
    ("Paper's filter, sheaf", "polynomial filter", "complete", "sheaf", 1, F.FORM["sheaf"][0]),
]


def main() -> int:
    d = pd.read_csv(F.DATA / "q1_scores.csv")
    rows = []
    for label, model, graph, stalks, Q, color in ROWS:
        x = d[(d.model == model) & (d.graph == graph) & (d.stalks == stalks) & (d.Q == Q)]
        assert len(x) == 1, (label, len(x))
        rows.append((label, color, x.iloc[0]))
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 3.0)
        axs = fig.subplots(1, 2, sharey=True)
        y = list(range(len(rows)))[::-1]
        for ax, (col, lo, hi, ref, xlabel) in zip(axs, [
                ("skill", "skill_lo", "skill_hi", 0.0, "Held-out skill on next level (1 - MSE / MSE of persistence)"),
                ("auc", "auc_lo", "auc_hi", 0.5, "Held-out AUC on cheating next round")]):
            ax.axvline(ref, color=S.AXIS, lw=0.8, zorder=0)
            for yy, (label, color, r) in zip(y, rows):
                if pd.isna(r[col]):
                    continue
                ax.plot([r[lo], r[hi]], [yy, yy], color=color, lw=1.0, alpha=0.8)
                # no graph: an open marker, so it does not read as the all-agents grey
                ax.plot(r[col], yy, "o", color=color, ms=3.4, zorder=3, mew=0.9,
                        mfc=S.WHITE if color == S.INK_2 else color)
            S.style_axes(ax, grid="x")
            ax.set_xlabel(xlabel)
        axs[0].set_yticks(y)
        axs[0].set_yticklabels([r[0] for r in rows])
        axs[0].set_xlim(-0.005, 0.12)
        axs[1].set_xlim(0.45, 0.95)
        from matplotlib.lines import Line2D
        handles = [Line2D([], [], color=c, marker="o", ms=3.4, lw=1.0, mew=0.9,
                          mfc=S.WHITE if c == S.INK_2 else c, label=lab) for c, lab in (
            (S.INK_2, "No graph"), (F.FORM["gsp_w"][0], "Graph Laplacian, workers"),
            (F.FORM["gsp"][0], "Graph Laplacian, all agents"), (F.FORM["sheaf"][0], "Sheaf"),
            (F.FORM["rep"][0], "Representation sheaf"))]
        axs[1].legend(handles=handles, loc="center left", frameon=False, bbox_to_anchor=(0.0, 0.42))
        F.save(fig, "fig1_prediction")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
