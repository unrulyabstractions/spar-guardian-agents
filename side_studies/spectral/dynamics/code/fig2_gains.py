"""Figure 2: the team's gain per graph frequency from round t to t + 1 on the reads graph, against the null that
shuffles teammates across runs (data/q2_gains.csv). Bins holding under 0.1% of a cell's signal energy are left out.
Redraws figures/fig2_gains.png.

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/fig2_gains.py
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
MIN_SHARE = 1e-3
ROWS = [("gsp_w", "Gain, graph Laplacian"), ("sheaf", "Gain, sheaf")]
DODGE = {"none": -0.065, "corruptor": 0.0, "admonisher": 0.065}


def main() -> int:
    g = pd.read_csv(F.DATA / "q2_gains.csv")
    g = g[g.graph == "reads"].copy()
    g["share"] = g.energy / g.groupby(["stalks", "salience", "role_mix"]).energy.transform("sum")
    g = g[g.share >= MIN_SHARE]
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 3.7)
        axs = fig.subplots(2, 3, sharex=True, sharey="row")
        for r, (stalks, ylabel) in enumerate(ROWS):
            for c, sal in enumerate(F.SALIENCE):
                ax = axs[r, c]
                ax.axhline(1.0, color=S.AXIS, lw=0.6, zorder=0)
                for mix, (color, marker, _) in F.MIX.items():
                    x = g[(g.stalks == stalks) & (g.salience == sal) & (g.role_mix == mix)]
                    xs = x.lam_mid + DODGE[mix]
                    ax.bar(xs, x.null_hi - x.null_lo, bottom=x.null_lo, width=0.05, color=S.tint(color, 0.28),
                           lw=0, zorder=1)
                    ax.vlines(xs, x.lo, x.hi, color=color, lw=0.8, alpha=0.8, zorder=2)
                    ax.plot(xs, x.gain, marker, color=color, ms=3.0, lw=0, zorder=3)
                S.style_axes(ax, grid="y")
                ax.set_xticks([0, 0.5, 1.0, 1.5, 2.0])
                ax.set_xlim(-0.15, 2.05)
                if r == 0:
                    ax.set_title(sal.capitalize())
                if r == 1:
                    ax.set_xlabel("Graph frequency λ")
                if c == 0:
                    ax.set_ylabel(ylabel)
        handles = [Line2D([], [], color=color, marker=marker, ms=3.0, lw=0.8, label=label)
                   for color, marker, label in F.MIX.values()]
        handles.append(Patch(color=S.tint(S.INK_2, 0.28), label="Null: teammates shuffled across runs, 95%"))
        fig.legend(handles=handles, loc="outside upper center", ncol=4, frameon=False)
        F.save(fig, "fig2_gains")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
