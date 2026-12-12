"""The toy gate: recovery error against the number of samples for each Laplacian, and the map error of each learning
scheme over the rounds. Reads data/toy_curve.csv and data/toy_learning.csv; writes figures/toy_gate.png.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learn_then_process/code/fig_toy_gate.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
import for_paper.scripts.paper_style as S  # noqa: E402

TEAM = Path(__file__).resolve().parents[1]
OUT = TEAM / "figures"

LAPS = [("True sheaf", "True sheaf", S.AXIS, "-", "o"),
        ("Learned sheaf", "Learned sheaf (multi-start, local search)", S.INK, "-", "s"),
        ("Learned sheaf, one random start", "Learned sheaf, one random start", S.INK, (0, (2, 1.4)), "^"),
        ("Correct edges, random maps", "Correct edges, random maps", S.INK_2, (0, (3, 1.6)), "v"),
        ("Coordinates assumed to line up (plain GSP)", "Coordinates line up (plain graph)", "#9a9a9a", ":", "D")]
VARIANTS = [("random init, 1 map step per round", "Random start, 1 map step per round", "#9a9a9a", ":"),
            ("random init, 30 map steps per round", "Random start, 30 map steps per round", S.INK_2, (0, (3, 1.6))),
            ("commuting init, 30 map steps per round", "Commuting start, 30 map steps per round", S.INK_2,
             (0, (1, 1.2))),
            ("multi-start, local search (ours)", "Multi-start, then local search", S.INK, "-")]


def main() -> int:
    curve = pd.read_csv(TEAM / "data/toy_curve.csv")
    learn = pd.read_csv(TEAM / "data/toy_learning.csv")
    OUT.mkdir(parents=True, exist_ok=True)
    with S.paper_rc():
        fig = S.new_figure(*S.scaled(S.FULL_WIDTH, 3.3))
        (a, b), (la, lb) = fig.subplots(2, 2, gridspec_kw={"height_ratios": [1, 0.45]})
        la.axis("off")
        lb.axis("off")
        for key, label, col, ls, mk in LAPS:
            q = curve[curve.laplacian == key].sort_values("samples")
            a.plot(q.samples, q.nmse.clip(lower=1e-6), color=col, ls=ls, marker=mk, ms=2.6,
                   lw=2.2 if key == "True sheaf" else 1.0, label=label)
        a.axvline(5, color=S.AXIS, lw=0.6)
        a.set_yscale("log")
        a.set_ylim(1e-6, 20)
        a.set_xlabel("Watched coordinates (band of 5 modes)")
        a.set_ylabel("Recovery error, NMSE (floor 1e-6)")
        la.legend(*a.get_legend_handles_labels(), frameon=False, loc="center", ncol=1, fontsize=5.6)
        a.minorticks_off()
        S.style_axes(a)
        for key, label, col, ls in VARIANTS:
            q = learn[learn.variant == key].sort_values("outer")
            b.plot(q.outer, q.map_error, color=col, ls=ls, lw=1.1, label=label)
        b.set_xlabel("Outer round of the alternating fit")
        b.set_ylabel("Map error against the true sheaf")
        b.set_ylim(0, 1.7)
        lb.legend(*b.get_legend_handles_labels(), frameon=False, loc="center", ncol=1, fontsize=5.6)
        S.style_axes(b)
        fig.savefig(OUT / "toy_gate.png", dpi=S.DPI)
    print(OUT / "toy_gate.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
