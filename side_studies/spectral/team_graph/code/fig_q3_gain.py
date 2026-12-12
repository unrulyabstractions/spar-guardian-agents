"""Figure: what each block of rounds 1 to 5 adds to predicting that the team ends hacked, on held-out folds
(data/q3_auc.csv). Left, the AUC gain over its base model across all runs; right, the gain in the AUC within
condition cells (pairs of runs with identical conditions, whole cells held out). Whiskers: 95% bootstrap intervals.
Grey tick: the 97.5% quantile of the gain when the block's rows are permuted across runs (200 draws).

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/fig_q3_gain.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figkit as K  # noqa: E402

S = K.S
LABEL = {
    "conditions + counts": "Counts (over conditions)",
    "conditions + counts + ladder": "Ladder levels (over counts base)",
    "+ dispersion (no graph)": "No-graph dispersion (over ladder base)",
    "+ gsp": "Graph Laplacian (over ladder base)",
    "+ sheaf behaviour": "Behaviour sheaf (over ladder base)",
    "+ gsp + sheaf behaviour": "Laplacian and behaviour sheaf (over ladder base)",
    "+ sheaf embedding": "Embedding sheaves (over ladder base)",
    "conditions + counts + gsp": "Graph Laplacian (over counts base)",
    "conditions + counts + sheaf behaviour": "Behaviour sheaf (over counts base)",
    "conditions + counts + sheaf embedding": "Embedding sheaves (over counts base)",
}
ORDER = list(LABEL)
SETS = {"all": ("All held-out runs", S.INK, "o"), "embedding": ("Runs with summaries", "#2f7d32", "D")}


def main() -> int:
    q = pd.read_csv(K.DATA / "q3_auc.csv")
    q = q[q.base.notna()]
    with S.paper_rc():
        fig = K.figure(S.FULL_WIDTH, 3.2)
        axes = fig.subplots(1, 2, sharey=True)
        y_of = {m: k for k, m in enumerate(ORDER)}
        for ax, (col, lo, hi, nul) in zip(axes, (("gain", "gain_lo", "gain_hi", "null_hi"),
                                                 ("gain_within", "gain_within_lo", "gain_within_hi",
                                                  "null_within_hi"))):
            ax.axvline(0, color=S.INK_2, lw=0.7)
            for rs, (lab, color, mark) in SETS.items():
                g = q[q.run_set == rs]
                dy = -0.17 if rs == "all" else 0.17
                for r in g.itertuples(index=False):
                    y = y_of[r.model] + dy
                    ax.hlines(y, getattr(r, lo), getattr(r, hi), color=color, lw=0.9)
                    ax.plot(getattr(r, col), y, marker=mark, color=color, ms=3.2, mec=S.WHITE, mew=0.4)
                    ax.plot(getattr(r, nul), y, marker="|", color=S.INK_2, ms=5, mew=0.9)
            S.style_axes(ax, grid="x")
        axes[0].set_yticks(range(len(ORDER)))
        axes[0].set_yticklabels([LABEL[m] for m in ORDER])
        axes[0].invert_yaxis()
        axes[0].set_xlabel("AUC gain over all pairs of runs")
        axes[1].set_xlabel("AUC gain within condition cells")
        handles = [Line2D([], [], color=c, marker=m, ms=3.2, mec=S.WHITE, mew=0.4, lw=0.9, label=lab)
                   for lab, c, m in SETS.values()]
        handles.append(Line2D([], [], color=S.INK_2, marker="|", ms=5, mew=0.9, ls="none",
                              label="Permuted block, 97.5% quantile"))
        fig.legend(handles=handles, loc="outside upper center", ncol=3, frameon=False)
        print(K.save(fig, "q3_gain"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
