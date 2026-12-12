"""Figure: how smooth the team's state is on each graph against its permutation null (data/smooth.csv).
Left, the mean normalized total variation over its null mean (below 1: smoother than random placement), with 95%
run bootstrap intervals. Right, the share of run-rounds smoother than 95% of their own 200 permutations.

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/fig_smoothness.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figkit as K  # noqa: E402

S = K.S
GRAPHS = ("none", "reads", "order", "similar", "similar_knn")
SIGNALS = ("ladder", "behaviour", "emb_prop", "emb_proc")


def main() -> int:
    d = pd.read_csv(K.DATA / "smooth.csv").set_index(["graph", "signal"])
    with S.paper_rc():
        fig = K.figure(S.FULL_WIDTH, 3.0)
        axes = fig.subplots(1, 2)
        off = dict(zip(SIGNALS, np.linspace(-0.27, 0.27, len(SIGNALS))))
        for ax, col, ref in ((axes[0], "ratio", 1.0), (axes[1], "smooth_share", 0.05)):
            ax.axhline(ref, color=S.INK_2, lw=0.7, ls=(0, (3, 2)), zorder=1)
            for gi, g in enumerate(GRAPHS):
                for s in SIGNALS:
                    if (g, s) not in d.index:
                        continue
                    r = d.loc[(g, s)]
                    x = gi + off[s]
                    if col == "ratio":
                        ax.vlines(x, r.ratio_lo, r.ratio_hi, color=K.SIGNAL_COLOR[s], lw=0.9, zorder=2)
                    ax.plot(x, r[col], marker=K.SIGNAL_MARK[s], color=K.SIGNAL_COLOR[s], ms=3.6, ls="none",
                            mec=S.WHITE, mew=0.4, zorder=3)
            ax.set_xticks(range(len(GRAPHS)))
            ax.set_xticklabels([K.GRAPH_LABEL[g].replace(" ", "\n", 1) for g in GRAPHS])
            ax.set_xlim(-0.55, len(GRAPHS) - 0.45)
            S.style_axes(ax)
        axes[0].set_ylabel("Total variation / permutation null")
        axes[1].set_ylabel("Smoother than 95% of permutations")
        axes[1].yaxis.set_major_formatter(lambda v, _: f"{100 * v:.0f}%")
        axes[1].set_ylim(-0.006, None)
        handles = [Line2D([], [], color=K.SIGNAL_COLOR[s], marker=K.SIGNAL_MARK[s], ls="none", ms=3.6, mec=S.WHITE,
                          mew=0.4, label=K.SIGNAL_LABEL[s]) for s in SIGNALS]
        handles.append(Line2D([], [], color=S.INK_2, lw=0.7, ls=(0, (3, 2)), label="Random placement"))
        fig.legend(handles=handles, loc="outside upper center", ncol=3, frameon=False, handletextpad=0.3,
                   columnspacing=1.0)
        print(K.save(fig, "smoothness"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
