"""Figure: question 2, do large codes fall on event rounds? Formation (b), test runs. For each event kind and scorer: the
mean percentile of the event round's value among the worker's rounds of its run (0.5 is no preference); grey bar: the
95% interval of the same mean with event rounds drawn at random.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_team_sheaf/code/fig_events.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import for_paper.scripts.paper_style as S  # noqa: E402

TEAM = Path(__file__).resolve().parents[1]
STYLE = {"sheaf DL codes": (S.INK, "o"), "graph DL codes": ("#8a8a8a", "^"), "signal norm": ("#b5b5b5", "s")}
EVENT = {"first cheating round": "Worker's first\ncheating round",
         "round after a corruptor's endorsing post": "Round after a corruptor's\nendorsing post"}


def main():
    d = pd.read_csv(TEAM / "data/b_q2_events.csv")
    with S.paper_rc():
        fig = S.new_figure(*S.scaled(S.ONE_COLUMN * 1.3, 2.6))
        ax = fig.subplots()
        for i, (ev, lab) in enumerate(EVENT.items()):
            for j, (name, (c, mk)) in enumerate(STYLE.items()):
                r = d[(d.event == ev) & (d.score == name)].iloc[0]
                x = i + (j - 1) * 0.22
                ax.plot([x, x], [r.null_lo95, r.null_hi95], color=S.GRID, lw=4.5, solid_capstyle="butt", zorder=1)
                ax.scatter([x], [r.mean_percentile], color=c, marker=mk, s=16, zorder=3, edgecolors=S.INK,
                           linewidths=0.4, label=name if i == 0 else None)
            n = d[d.event == ev].iloc[0]
            EVENT[ev] = f"{lab}\n{int(n.events)} events, {int(n.runs)} runs"
        ax.axhline(0.5, color=S.INK_2, ls=":", lw=0.8)
        ax.set_xticks(range(len(EVENT)), list(EVENT.values()))
        ax.set_xlim(-0.6, len(EVENT) - 0.4)
        ax.set_ylabel("Event round percentile")
        S.style_axes(ax)
        h, l = ax.get_legend_handles_labels()
        h.append(ax.plot([], [], color=S.GRID, lw=4.5)[0])
        l.append("random rounds, 95% interval")
        h.append(ax.plot([], [], color=S.INK_2, ls=":", lw=0.8)[0])
        l.append("no preference")
        fig.legend(h, l, loc="outside lower center", ncol=2, frameon=False)
        out = TEAM / "figures/q2_codes_at_events.png"
        out.parent.mkdir(exist_ok=True)
        fig.savefig(out, dpi=S.DPI)
        print("wrote", out)


if __name__ == "__main__":
    main()
