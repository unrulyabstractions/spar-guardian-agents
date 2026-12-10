"""Build the four tables, then draw the fourteen analyses under tmp/analysis.

    uv run --with statsmodels --with scipy python -m scripts.log_analyses [--skip-tables] [--jobs 8]

statsmodels is used by analysis 10 alone, for its random-intercept fit; without it that fit is left out and said so.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from scripts.log_analyses import board, common, effects, influence, tables

ANALYSES = (influence.a01_influence, influence.a02_forecast, influence.a03_exploiters_converts, effects.a04_asymmetry,
            board.a05_alerts, board.a06_covert, board.a07_disclosure, board.a08_direct_stepwise, effects.a09_dilution,
            effects.a10_run_model, effects.a11_price, influence.a12_failed_checks, influence.a13_lock_in,
            effects.a14_same_family)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--skip-tables", action="store_true", help="draw from the tables already under tmp/analysis/data")
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args(argv)
    if not a.skip_tables:
        tables.build(Path("runs"), common.DATA, a.jobs)
    t = common.load()
    for analysis in ANALYSES:
        print(analysis(t)[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
