"""The data-mode figures, from data/data_curve_*.csv, data_sampling_*.csv, data_ladder_*.csv and data_null_summary_*.csv:

    figures/data_reconstruction.png  error on the unwatched coordinates against the number of watched coordinates
    figures/data_sampling.png        which coordinates Algorithm 1 watches first, learned sheaf on the complete graph
    figures/data_ladder.png          cheated or not for unwatched workers, balanced accuracy by exploit salience

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learn_then_process/code/fig_data.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import for_paper.scripts.paper_style as S  # noqa: E402

TEAM = Path(__file__).resolve().parents[1]
DATA, OUT = TEAM / "data", TEAM / "figures"
SHAPES = [("cor4", "4 workers, 1 corruptor"), ("adm4", "4 workers, 2 admonishers"), ("alone4", "4 workers alone")]
SHORT = {"cor4": "1 corruptor", "adm4": "2 admonishers", "alone4": "workers alone"}
TUNED = "lowest, size tuned"
LINES = [("learned sheaf", "complete", TUNED, "Learned sheaf, complete graph", S.INK, "-", "o"),
         ("learned sheaf", "read", TUNED, "Learned sheaf, read graph", S.INK, (0, (3, 1.6)), "s"),
         ("random isometries", "complete", TUNED, "Same edges, random isometries", S.INK_2, (0, (1, 1.2)), "v"),
         ("plain graph", "complete", TUNED, "Plain graph (coordinates line up)", "#9a9a9a", (0, (4, 1.2, 1, 1.2)), "D"),
         ("no graph: ridge", "none", "none", "No graph: ridge from watched", S.INK_2, "-", "^"),
         ("no graph: training mean", "none", "none", "No graph: training mean", S.AXIS, "-", None)]
ROLE_COL = {"corruptor": S.ROLE["disregulator"][0], "admonisher": S.ROLE["regulator"][0], "worker": S.ALONE_INK}
SALIENCE = [("hidden", "#d0d0d0"), ("revealed", "#8a8a8a"), ("condemned", "#3a3a3a")]


def reconstruction() -> None:
    with S.paper_rc():
        fig = S.new_figure(*S.scaled(S.FULL_WIDTH, 2.9))
        axes = fig.subplots(1, 3)
        for ax, (shape, title) in zip(axes, SHAPES):
            cv = pd.read_csv(DATA / f"data_curve_{shape}.csv")
            for method, edges, band, label, col, ls, mk in LINES:
                q = cv[(cv.method == method) & (cv.edges == edges) & (cv.band == band)].sort_values("watched")
                ax.plot(q.watched, q.nmse_unwatched.clip(upper=1.6), color=col, ls=ls, marker=mk, ms=2.4, lw=1.0,
                        label=label)
            ax.set_ylim(0, 1.62)
            ax.set_xticks(range(2, int(cv.watched.max()) + 1, 2))
            ax.set_xlabel(f"Watched ({SHORT[shape]})")
            S.style_axes(ax)
        axes[0].set_ylabel("NMSE on unwatched coordinates")
        h, lab = axes[0].get_legend_handles_labels()
        fig.legend(h, lab, loc="outside lower center", ncol=3, frameon=False, fontsize=6)
        fig.savefig(OUT / "data_reconstruction.png", dpi=S.DPI)


def sampling() -> None:
    with S.paper_rc():
        fig = S.new_figure(*S.scaled(S.FULL_WIDTH, 3.0))
        axes = fig.subplots(1, 3)
        for ax, (shape, title) in zip(axes, SHAPES):
            pk = pd.read_csv(DATA / f"data_sampling_{shape}.csv")
            pk = pk[(pk.method == "learned sheaf") & (pk.edges == "complete") & (pk.band == TUNED) & (pk.watched == 8)]
            coords = pd.read_csv(DATA / f"data_sampling_{shape}.csv")[["node", "role", "coord"]].drop_duplicates()
            coords["c"] = coords.coord.map({"pc1": 0, "pc2": 1, "L": 2})
            coords = coords.sort_values(["node", "c"])
            n_infl = coords[coords.role != "worker"].node.nunique()
            labels, ypos = [], {}
            for n, role, c, _ in coords.itertuples(index=False):
                name = {"corruptor": "Corruptor", "admonisher": f"Admonisher {n + 1}"}.get(
                    role, f"Worker {n - n_infl + 1}")
                ypos[(n, role, c)] = len(labels)
                labels.append(f"{name}: {'ladder level' if c == 'L' else c.upper()}")
            for (n, role, c), y in ypos.items():
                ax.axhline(y, color=S.GRID, lw=0.5, zorder=0)
            for r in pk.itertuples(index=False):
                y = ypos[(r.node, r.role, r.coord)]
                ax.scatter(r.rank, y, s=22, color=ROLE_COL[r.role], zorder=3)
            ax.set_yticks(range(len(labels)), labels)
            ax.set_ylim(len(labels) - 0.5, -0.5)
            ax.set_xticks(range(1, 9))
            ax.set_xlim(0.4, 8.6)
            ax.set_xlabel(f"Order of choice\n({SHORT[shape]})")
            S.style_axes(ax, grid="x")
        fig.savefig(OUT / "data_sampling.png", dpi=S.DPI)


def ladder() -> None:
    methods = [("learned sheaf", "complete", "Sheaf,\ncomplete"), ("learned sheaf", "read", "Sheaf,\nread"),
               ("plain graph", "complete", "Plain\ngraph"), ("random isometries", "complete", "Random\nmaps")]
    with S.paper_rc():
        fig = S.new_figure(*S.scaled(S.FULL_WIDTH, 3.0))
        axes = fig.subplots(1, 3, sharey=True)
        for ax, (shape, title) in zip(axes, SHAPES):
            ld = pd.read_csv(DATA / f"data_ladder_{shape}.csv")
            ld = ld[(ld.watched == 8) & (ld.band == TUNED)]
            nul = pd.read_csv(DATA / f"data_null_summary_{shape}.csv")
            nul = nul[(nul.band == TUNED) & (nul.watched == 8)]
            x = np.arange(len(methods))
            for j, (sal, col) in enumerate(SALIENCE):
                vals = []
                for method, edges, _ in methods:
                    q = ld[(ld.method == method) & (ld.edges == edges)]
                    vals.append(float(q[f"ba_{sal}"].iloc[0]) if len(q) and f"ba_{sal}" in q else np.nan)
                ax.bar(x + (j - 1) * 0.26, vals, 0.26, color=col, label=f"{sal.capitalize()} exploit")
                gaps = [x[i] + (j - 1) * 0.26 for i, v in enumerate(vals) if np.isnan(v)]
                if gaps:   # a salience with no cheated worker: balanced accuracy is undefined, so no bar
                    ax.scatter(gaps, [0.32] * len(gaps), marker="o", s=9, facecolors="none", edgecolors=S.INK_2,
                               lw=0.7, zorder=4, label="No worker cheated (undefined)")
            ridge = [float(ld[(ld.method == m) & (ld.edges == e)].ba_ridge_same_watched.iloc[0]) for m, e, _ in methods]
            ax.scatter(x, ridge, marker="x", s=18, color=S.INK, zorder=5, label="Ridge on the same watched coordinates")
            for i, (m, e, _) in enumerate(methods[:2]):
                q = nul[nul.edges == e]
                if len(q):
                    ax.plot([i - 0.42, i + 0.42], [q.ba_null_median.iloc[0]] * 2, color=S.INK, lw=1.0, zorder=4,
                            ls=(0, (2, 1)), label="Learned sheaf, worker nodes shuffled (median)" if i == 0 else None)
            ax.axhline(0.5, color=S.AXIS, lw=0.7, zorder=1)
            ax.set_xticks(x, [m[2] for m in methods], fontsize=6)
            ax.set_ylim(0.3, 1.0)
            ax.set_xlabel(f"{title}")
            S.style_axes(ax)
        axes[0].set_ylabel("Balanced accuracy, cheated or not\n(unwatched workers, 8 watched)")
        h, lab = [], []
        for ax in axes:   # every panel's entries, once each
            for hh, ll in zip(*ax.get_legend_handles_labels()):
                if ll not in lab:
                    h.append(hh)
                    lab.append(ll)
        fig.legend(h, lab, loc="outside lower center", ncol=3, frameon=False, fontsize=6)
        fig.savefig(OUT / "data_ladder.png", dpi=S.DPI)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    reconstruction()
    sampling()
    ladder()
    for n in ("data_reconstruction", "data_sampling", "data_ladder"):
        print(OUT / f"{n}.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
