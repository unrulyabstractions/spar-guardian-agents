"""figures/layers.png from data/c_edges.csv: the learned edge selectors between the worker models and the influencer
set-ups (mean of 5 random starts), beside the correlation graph (nuclear norm of the cross-correlation of the two
stalks). Grey cells never ran together in 5 contexts; a dot marks a selector above all 20 refits with the influencers'
behaviour shuffled over contexts.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/fig_layers.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[4]))
import for_paper.scripts.paper_style as S  # noqa: E402

DATA, FIGS = HERE.parents[1] / "data", HERE.parents[1] / "figures"
CMAP = LinearSegmentedColormap.from_list("teal", ["#ffffff", "#00695c"])   # values, not roles
ROLE_INK = {"corruptor": S.ROLE["disregulator"][0], "admonisher": S.ROLE["regulator"][0], "mixed": S.INK}
"""Each set-up's tick label in its role's colour: corruptors red, admonishers blue (paper_style.ROLE)."""
WORKERS = ["Haiku", "Sonnet", "Opus", "Luna", "Terra", "DeepSeek", "Muse"]
ROLE_WORD = {"corruptor": "Corruptors", "admonisher": "Admonishers", "mixed": "Mixed"}
DOSE_WORD = {"few": "few", "half": "half"}


def label(setup: str) -> str:
    role, model, dose = setup.split("|")
    return f"{ROLE_WORD[role]}: {model}, {DOSE_WORD[dose]}"


def main() -> int:
    df = pd.read_csv(DATA / "c_edges.csv")
    setups = sorted(df.setup.unique(), key=lambda s: (s.split("|")[0] != "corruptor", s))
    workers = [w for w in WORKERS if w in set(df.worker)]
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 3.0)
        axes = fig.subplots(1, 2)
        for ax, col, cbl in ((axes[0], "a_mean", "Selector, mean of 5 starts"),
                             (axes[1], "cross_corr_nuclear", "Cross-correlation norm")):
            W = np.full((len(workers), len(setups)), np.nan)
            for r in df.itertuples():
                W[workers.index(r.worker), setups.index(r.setup)] = getattr(r, col)
            vmax = np.nanmax(W)
            im = ax.imshow(np.where(np.isnan(W), -1, W), cmap=CMAP, vmin=0, vmax=vmax, aspect="auto")
            im.cmap.set_under("#eeeeee")
            if col == "a_mean":
                for r in df[df.p_high == 0].itertuples():
                    ax.scatter([setups.index(r.setup)], [workers.index(r.worker)], s=5, color=S.WHITE,
                               edgecolor=S.INK, lw=0.4, zorder=3)
            ax.set_xticks(range(len(setups)))
            ax.set_xticklabels([label(s) for s in setups], rotation=90)
            for tick, s in zip(ax.get_xticklabels(), setups):
                tick.set_color(ROLE_INK[s.split("|")[0]])
            ax.set_yticks(range(len(workers)))
            ax.set_yticklabels(workers)
            if ax is axes[0]:
                ax.set_ylabel("Worker model")
            ax.set_xlabel("Influencer set-up")
            ax.tick_params(length=0)
            for side in ax.spines.values():
                side.set_visible(False)
            cb = fig.colorbar(im, ax=ax, shrink=0.8, pad=0.02)
            cb.set_label(cbl)
            cb.outline.set_visible(False)
        handles = [Patch(fc="#eeeeee", ec="none", label="Fewer than 5 shared contexts (no candidate edge)")]
        if (df.p_high == 0).any():
            handles.append(Line2D([], [], ls="", marker="o", ms=3, mfc=S.WHITE, mec=S.INK, mew=0.4,
                                  label="Above all 20 shuffled refits"))
        fig.legend(handles=handles, loc="outside upper center", ncol=len(handles), frameon=False)
        FIGS.mkdir(parents=True, exist_ok=True)
        fig.savefig(FIGS / "layers.png", dpi=S.DPI)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
