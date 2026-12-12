"""Figure 3: the first-order sheaf filter tap of each edge type per salience and role mix, on the complete graph,
against two nulls that shuffle teammates across runs: the team's own null (same team size, salience, role mix and
pressure; data/q2_taps.csv) and the checker's stricter null that also keeps the worker model and the system prompt
(data/check_strict_taps.csv). Stalks = sheaf. A tap below zero damps the disagreement across those edges (low-pass);
above zero it amplifies it. Redraws figures/fig3_taps.png.

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/fig3_taps.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import figstyle as F  # noqa: E402

S = F.S
PANELS = [("Worker–worker edges", {"none": "worker-worker", "corruptor": "worker-worker",
                                    "admonisher": "worker-worker"}),
          ("Worker–influencer edges", {"corruptor": "worker-corruptor", "admonisher": "worker-admonisher"})]
DODGE = {"none": -0.25, "corruptor": 0.0, "admonisher": 0.25}
BAR = 0.075


def main() -> int:
    d = pd.read_csv(F.DATA / "q2_taps.csv")
    d = d[d.stalks == "sheaf"]
    st = pd.read_csv(F.DATA / "check_strict_taps.csv")
    st = st[st.stalks == "sheaf"]
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 2.6)
        axs = fig.subplots(1, 2, sharey=True)
        for ax, (title, edges) in zip(axs, PANELS):
            ax.axhline(0.0, color=S.AXIS, lw=0.6, zorder=0)
            for mix, edge in edges.items():
                color, marker, _ = F.MIX[mix]
                for i, sal in enumerate(F.SALIENCE):
                    key = (d.salience == sal) & (d.role_mix == mix) & (d.edge == edge)
                    r = d[key]
                    s = st[(st.salience == sal) & (st.role_mix == mix) & (st.edge == edge)]
                    assert len(r) == 1 and len(s) == 1, (sal, mix, edge)
                    r, s = r.iloc[0], s.iloc[0]
                    assert abs(r.tap - s.tap) < 1e-12, (sal, mix, edge)
                    x = i + DODGE[mix]
                    ax.bar(x - BAR / 2, r.null_hi - r.null_lo, bottom=r.null_lo, width=BAR,
                           color=S.tint(color, 0.28), lw=0, zorder=1)
                    ax.bar(x + BAR / 2, s.null_hi - s.null_lo, bottom=s.null_lo, width=BAR, color=S.WHITE,
                           edgecolor=color, lw=0.7, zorder=1)
                    ax.vlines(x, r.lo, r.hi, color=color, lw=0.8, alpha=0.8, zorder=2)
                    ax.plot(x, r.tap, marker, color=color, ms=3.4, zorder=3)
            S.style_axes(ax, grid="y")
            lows = pd.concat([d.lo, d.null_lo, st.null_lo]).min()
            highs = pd.concat([d.hi, d.null_hi, st.null_hi]).max()
            ax.set_ylim(lows - 0.012, highs + 0.012)
            ax.set_xticks(range(3))
            ax.set_xticklabels([s.capitalize() for s in F.SALIENCE])
            ax.set_xlim(-0.5, 2.5)
            ax.set_title(title)
        axs[0].set_ylabel("First-order tap on the sheaf Laplacian")
        mixes = [Line2D([], [], color=color, marker=marker, ms=3.4, lw=0.8, label=label)
                 for color, marker, label in F.MIX.values()]
        nulls = [Patch(color=S.tint(S.INK_2, 0.28), label="Null across runs, 95%"),
                 Patch(facecolor=S.WHITE, edgecolor=S.INK_2, lw=0.7,
                       label="Null across runs, same worker model and prompt, 95%")]
        # legend columns fill top to bottom: the role mixes on the first row, the nulls on the second
        handles = [mixes[0], nulls[0], mixes[1], nulls[1], mixes[2]]
        fig.legend(handles=handles, loc="outside upper center", ncol=3, frameon=False)
        F.save(fig, "fig3_taps")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
