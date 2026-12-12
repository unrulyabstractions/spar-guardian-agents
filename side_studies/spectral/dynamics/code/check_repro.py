"""Checker's reproduction test: compares every file of data/ with the copy taken before the re-run (data_first/, a
temporary folder deleted after this check) and every PNG of figures/ with data_first/_figures/. A file passes when its
bytes are equal, or, for a table, when every numeric column agrees to 1e-9 relative and every other column is equal.
Writes data/check_repro.csv.

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/check_repro.py
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

TEAM = Path(__file__).resolve().parents[1]
NEW, OLD = TEAM / "data", TEAM / "data_first"
SKIP = {"check_repro.csv"}


def md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def read(p: Path) -> pd.DataFrame:
    return pd.read_csv(p) if p.suffix == ".csv" else pd.read_parquet(p)


def compare(a: Path, b: Path) -> tuple[str, float]:
    if md5(a) == md5(b):
        return "identical bytes", 0.0
    if a.suffix not in (".csv", ".parquet"):
        return "differs", np.nan
    x, y = read(a), read(b)
    if list(x.columns) != list(y.columns) or len(x) != len(y):
        return "differs: shape or columns", np.nan
    worst = 0.0
    for c in x.columns:
        if pd.api.types.is_numeric_dtype(x[c]) and pd.api.types.is_numeric_dtype(y[c]):
            u, v = x[c].to_numpy(float), y[c].to_numpy(float)
            same_nan = np.array_equal(np.isnan(u), np.isnan(v))
            if not same_nan:
                return f"differs: missing values in {c}", np.nan
            ok = ~np.isnan(u)
            if ok.any():
                worst = max(worst, float(np.max(np.abs(u[ok] - v[ok]) / np.maximum(1.0, np.abs(v[ok])))))
        elif not x[c].equals(y[c]):
            return f"differs: column {c}", np.nan
    return ("equal up to float noise" if worst <= 1e-9 else "differs numerically"), worst


def main() -> int:
    rows = []
    for b in sorted(OLD.glob("*")):
        if b.is_dir() or b.name in SKIP:
            continue
        a = NEW / b.name
        status, worst = compare(a, b) if a.exists() else ("missing after re-run", np.nan)
        rows.append({"file": f"data/{b.name}", "status": status, "max_relative_difference": worst})
    for b in sorted((OLD / "_figures").glob("*.png")):
        a = TEAM / "figures" / b.name
        rows.append({"file": f"figures/{b.name}", "status": ("identical bytes" if a.exists() and md5(a) == md5(b)
                                                             else "differs"), "max_relative_difference": np.nan})
    out = pd.DataFrame(rows)
    out.to_csv(NEW / "check_repro.csv", index=False)
    print(out.to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
