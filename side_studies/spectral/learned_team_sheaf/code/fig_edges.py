"""Figure: question 1, edge recovery of the read graph. One group per fit: formation (a) at 4, 8 and 16 workers (mean
AUPRC over test runs) and formation (b) (one pooled fit). Marker: observed AUPRC; grey bar: the null's 95% interval
(node labels of the read graph permuted); short tick: chance (the share of positive pairs).

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_team_sheaf/code/fig_edges.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import for_paper.scripts.paper_style as S  # noqa: E402

TEAM = Path(__file__).resolve().parents[1]
STYLE = {"sheaf DL selectors": (S.INK, "o"), "graph DL selectors": ("#8a8a8a", "^"),
         "correlation threshold": ("#b5b5b5", "P")}


def main():
    a = pd.concat([pd.read_csv(p) for p in sorted(TEAM.glob("data/a_q1_edges_n*.csv"))])
    a = a.rename(columns={"mean_auprc": "auprc", "mean_chance": "chance"})
    a["group"] = [f"(a) per run\n{n} workers\n{r} runs" for n, r in zip(a.n, a.runs)]
    b = pd.read_csv(TEAM / "data/b_q1_edges.csv")
    b["group"] = f"(b) pooled\n4 workers\n{int(b.read_share_from_test_runs.iloc[0])} test runs"
    d = pd.concat([a.sort_values("n"), b], ignore_index=True)
    groups = list(dict.fromkeys(d.group))
    with S.paper_rc():
        fig = S.new_figure(*S.scaled(S.ONE_COLUMN * 1.45, 2.7))
        ax = fig.subplots()
        for i, g in enumerate(groups):
            for j, (name, (c, mk)) in enumerate(STYLE.items()):
                r = d[(d.group == g) & (d.score == name)]
                if r.empty:
                    continue
                r = r.iloc[0]
                x = i + (j - 1) * 0.24
                ax.plot([x, x], [r.null_lo95, r.null_hi95], color=S.GRID, lw=4.5, solid_capstyle="butt", zorder=1)
                ax.plot([x - 0.08, x + 0.08], [r.chance] * 2, color=S.INK_2, lw=0.8, zorder=2)
                ax.scatter([x], [r.auprc], color=c, marker=mk, s=16, zorder=3, edgecolors=S.INK, linewidths=0.4,
                           label=name if i == 0 else None)
        ax.set_xticks(range(len(groups)), groups)
        ax.set_ylabel("AUPRC, read graph")
        ax.set_ylim(0.3, 1.03)
        S.style_axes(ax)
        h, l = ax.get_legend_handles_labels()
        h += [ax.plot([], [], color=S.GRID, lw=4.5)[0], ax.plot([], [], color=S.INK_2, lw=0.8)[0]]
        l += ["null 95% interval", "chance"]
        fig.legend(h, l, loc="outside lower center", ncol=3, frameon=False)
        out = TEAM / "figures/q1_edges_vs_reads.png"
        out.parent.mkdir(exist_ok=True)
        fig.savefig(out, dpi=S.DPI)
        print("wrote", out)


if __name__ == "__main__":
    main()
