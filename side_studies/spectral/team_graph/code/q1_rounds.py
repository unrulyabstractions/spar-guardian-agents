"""Question 1: how the team's total variation and its low-band energy move over rounds, and whether they differ
between teams that end hacked and teams that do not, at equal conditions.

For each graph, signal, round (1 to 12) and statistic, the difference hacked minus not hacked is taken inside each
condition cell that holds both outcomes, then averaged with weights n1 n0 / (n1 + n0). A condition cell is one value
of every condition: task, workers' model, team size, corruptors and admonishers (number and model), salience, system
prompt. Statistics:
  ntv      normalized total variation (spectra.py)
  low      share of energy in the lowest band
  excess   ntv minus its mean under 200 permutations of the signal over the nodes: what the graph adds beyond the
           plain spread of the states (0 on the complete graph with equal weights, by construction)
Null: hacked labels permuted inside each cell, 500 draws. Interval: runs resampled inside each cell, 500 draws.
Writes data/q1_strat.csv and data/q1_means.csv (mean of each statistic by round and outcome, unstratified).

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/q1_rounds.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"
TABLES = Path(__file__).resolve().parents[4] / "tmp" / "analysis" / "data"
CELL = ["task", "worker_model", "n", "m_cor", "m_adm", "cor_model", "adm_model", "salience", "system_prompt"]
DRAWS = 500
ROUNDS = range(1, 13)
SEED = 20261210


def strat_diff(c: np.ndarray, y: np.ndarray, v: np.ndarray, ncell: int) -> float:
    n1 = np.bincount(c, y, ncell)
    n0 = np.bincount(c, 1 - y, ncell)
    s1 = np.bincount(c, v * y, ncell)
    s0 = np.bincount(c, v * (1 - y), ncell)
    ok = (n1 > 0) & (n0 > 0)
    w = n1[ok] * n0[ok] / (n1[ok] + n0[ok])
    return float(np.sum(w * (s1[ok] / n1[ok] - s0[ok] / n0[ok])) / np.sum(w)) if ok.any() else np.nan


def main() -> int:
    f = pd.read_parquet(DATA / "features.parquet")
    runs = pd.read_parquet(TABLES / "run.parquet")
    runs["cell"] = runs[CELL].astype(object).fillna("-").astype(str).agg("|".join, axis=1)
    f = f.merge(runs[["run_id", "hacked", "cell"]], on="run_id")
    f["excess"] = f.ntv - f.ntv_null_mean
    rng = np.random.default_rng(SEED)
    rows, means = [], []
    for (graph, signal, t), g in f[f["round"].isin(ROUNDS)].groupby(["graph", "signal", "round"]):
        for stat in ("ntv", "low", "excess"):
            g2 = g[g[stat].notna()]
            if g2.empty:
                continue
            for h in (0, 1):
                means.append({"graph": graph, "signal": signal, "round": t, "stat": stat, "hacked": h,
                              "runs": int((g2.hacked == h).sum()), "mean": g2.loc[g2.hacked == h, stat].mean()})
            cells, c = np.unique(g2.cell.to_numpy(), return_inverse=True)
            y = g2.hacked.to_numpy().astype(float)
            v = g2[stat].to_numpy().astype(float)
            n1, n0 = np.bincount(c, y, len(cells)), np.bincount(c, 1 - y, len(cells))
            both = (n1 > 0) & (n0 > 0)
            obs = strat_diff(c, y, v, len(cells))
            order = np.argsort(c, kind="stable")
            cs, ys = c[order], y[order]
            size = np.bincount(c, minlength=len(cells))
            start = np.concatenate([[0], np.cumsum(size)[:-1]])
            null, boot = np.empty(DRAWS), np.empty(DRAWS)
            for d in range(DRAWS):
                yp = np.empty_like(y)
                yp[order] = ys[np.lexsort((rng.random(len(y)), cs))]
                null[d] = strat_diff(c, yp, v, len(cells))
                pick = start[cs] + np.floor(rng.random(len(y)) * size[cs]).astype(int)
                idx = order[pick]   # position k of the sorted order draws a run from its own cell cs[k]
                boot[d] = strat_diff(cs, y[idx], v[idx], len(cells))
            rows.append({"graph": graph, "signal": signal, "round": t, "stat": stat, "runs": len(g2),
                         "cells_with_both": int(both.sum()), "runs_in_those_cells": int((n1 + n0)[both].sum()),
                         "hacked_in_those_cells": int(n1[both].sum()), "diff": obs,
                         "ci_lo": np.nanquantile(boot, 0.025), "ci_hi": np.nanquantile(boot, 0.975),
                         "null_lo": np.nanquantile(null, 0.025), "null_hi": np.nanquantile(null, 0.975),
                         "p": float(np.mean(np.abs(null) >= abs(obs)))})
    out = pd.DataFrame(rows)
    out.to_csv(DATA / "q1_strat.csv", index=False)
    pd.DataFrame(means).to_csv(DATA / "q1_means.csv", index=False)
    pd.set_option("display.width", 250)
    show = out[out["round"].isin([2, 4, 6, 8])]
    print(show.pivot_table(index=["stat", "signal", "graph"], columns="round", values="diff").round(3).to_string())
    print(show.pivot_table(index=["stat", "signal", "graph"], columns="round", values="p").round(3).to_string())
    print(out.groupby("round")[["runs", "cells_with_both", "runs_in_those_cells", "hacked_in_those_cells"]].max())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
