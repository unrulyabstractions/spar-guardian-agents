"""Checker: the synthetic gate with two realizations the explorer never used (seeds 101 and 202), every T/N.

Uses gate_synthetic.run unchanged; writes data/check_gate_seeds.csv (never touches data/synthetic_gate.csv).

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_team_sheaf/code/check_gate_seeds.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import gate_synthetic as GS  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data" / "check_gate_seeds.csv"
SEEDS = (101, 202)
RATIOS = (1.5, 5, 15)


def main():
    rows = [row for seed in SEEDS for ratio in RATIOS for row in GS.run(ratio, seed)]
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    au = df[df.metric == "auprc"].pivot_table(index=["realization", "ratio_T_over_N"], columns="method", values="value")
    nm = df[(df.metric == "nmse") & (df.sparsity == 4)].pivot_table(index=["realization", "ratio_T_over_N"],
                                                                     columns="method", values="value")
    print(au.round(3).to_string())
    print(nm.round(4).to_string())
    print("chance", df.chance.unique().round(3))
    sheaf = au["sheaf DL, commuting init"]
    chance = df.groupby(["realization", "ratio_T_over_N"]).chance.first()
    assert (sheaf > 3 * chance).all(), "edge recovery is not well above chance on a new seed"
    assert (nm["sheaf DL, commuting init"] < 0.5 * nm["random dictionary"]).all(), "reconstruction not far better"
    print("GATE ON NEW SEEDS: PASS")


if __name__ == "__main__":
    main()
