"""Figure: the share of the team's signal energy in the lowest band over rounds (data/q1_means.csv, data/q1_strat.csv).
Left, the mean share for teams that end hacked and teams that do not, for the ladder level on the reads graph (solid)
and with no graph (dashed). Right, the difference hacked minus not hacked inside condition cells, with 95% bootstrap
bands, for the ladder with no graph, the ladder on the reads graph and the two sheaves on the reads graph; the dotted
lines are the 95% range of the same difference with the outcome permuted inside cells (500 draws, ladder on reads).

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/fig_q1_rounds.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figkit as K  # noqa: E402

S = K.S
STAT = "low"
LINES = (("none", "ladder"), ("reads", "ladder"), ("reads", "behaviour"), ("reads", "emb_proc"))
SHORT = {"ladder": "Ladder, reads graph", "behaviour": "Behaviour sheaf, reads graph",
         "emb_proc": "Embedding sheaf, reads graph"}


def main() -> int:
    m = pd.read_csv(K.DATA / "q1_means.csv")
    d = pd.read_csv(K.DATA / "q1_strat.csv")
    m, d = m[m.stat == STAT], d[d.stat == STAT]
    with S.paper_rc():
        fig = K.figure(S.FULL_WIDTH, 3.1)
        a, b = fig.subplots(1, 2)
        for graph, ls in (("reads", "-"), ("none", (0, (3.2, 1.6)))):
            for h in (1, 0):
                g = m[(m.graph == graph) & (m.signal == "ladder") & (m.hacked == h)].sort_values("round")
                a.plot(g["round"], g["mean"], color=K.OUTCOME_COLOR[h], ls=ls, lw=1.1,
                       marker="o" if graph == "reads" else None, ms=2.4)
        a.set_ylabel("Energy share in the lowest band")
        nul = d[(d.graph == "reads") & (d.signal == "ladder")].sort_values("round")
        for bound in ("null_lo", "null_hi"):
            b.plot(nul["round"], nul[bound], color=S.INK_2, lw=0.8, ls=(0, (1, 1.3)), zorder=1)
        b.axhline(0, color=S.INK_2, lw=0.6)
        for graph, sig in LINES:
            g = d[(d.graph == graph) & (d.signal == sig)].sort_values("round")
            col = S.INK_2 if graph == "none" else K.SIGNAL_COLOR[sig]
            ls = (0, (3.2, 1.6)) if graph == "none" else "-"
            if graph != "none":
                b.fill_between(g["round"], g.ci_lo, g.ci_hi, color=col, alpha=S.ENVELOPE_ALPHA, lw=0)
            b.plot(g["round"], g["diff"], color=col, ls=ls, lw=1.1, marker=None if graph == "none" else
                   K.SIGNAL_MARK[sig], ms=2.4)
        b.set_ylabel("Hacked minus not hacked")
        for ax in (a, b):
            ax.set_xlabel("Round")
            ax.set_xticks(range(1, 13))
            S.style_axes(ax)
        hs = [Line2D([], [], color=K.OUTCOME_COLOR[h], lw=1.1, label=K.OUTCOME_LABEL[h]) for h in (1, 0)]
        hs.append(Line2D([], [], color=S.INK_2, lw=1.1, ls=(0, (3.2, 1.6)), label="Ladder, no graph"))
        hs += [Line2D([], [], color=K.SIGNAL_COLOR[s], lw=1.1, marker=K.SIGNAL_MARK[s], ms=2.4,
                      label=SHORT[s])
               for _, s in LINES[1:]]
        hs.append(Line2D([], [], color=S.INK_2, lw=0.8, ls=(0, (1, 1.3)), label="Permuted outcome, 95%"))
        fig.legend(handles=hs, loc="outside upper center", ncol=3, frameon=False, handlelength=2.2,
                   columnspacing=1.0)
        print(K.save(fig, "q1_rounds"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
