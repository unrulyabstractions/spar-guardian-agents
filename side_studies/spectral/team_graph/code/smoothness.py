"""Is the team's state smooth on each graph? The test behind questions 1 to 3: a graph or a sheaf can only carry
information about the team when the state varies less across its edges than across random pairs of agents.

Reads data/features.parquet (spectra.py, held-out runs). For each graph and signal, over every run and round:
  ntv            the normalized total variation TV(x) / (lambda_max |x|^2_G0)
  null           its mean under 200 permutations of the states over the agents (same graph, same sheaf)
  ratio          mean ntv over mean null ntv: below 1 when the state is smoother on the graph than at random
  z              (ntv - null mean) / null sd, averaged over run-rounds with a null sd above 0
  smooth_share   share of run-rounds where ntv sits at or below the 5% tail of its own null (ntv_p <= 0.05);
                 about 0.05 or less when the graph carries nothing (ties make the test conservative)
  above_null_share   share of run-rounds where ntv sits above its null mean (rougher than random)
Interval: 1000 bootstrap draws of runs for ratio and z.
The graph "none" (every pair, weight 1) is the no-graph baseline; on it the ladder's permutations change nothing.
Writes data/smooth.csv.

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/smoothness.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"
BOOT = 1000
SEED = 20261210


def main() -> int:
    f = pd.read_parquet(DATA / "features.parquet", columns=["run_id", "round", "graph", "signal", "ntv",
                                                             "ntv_null_mean", "ntv_null_sd", "ntv_p"])
    f = f[f.ntv.notna() & f.ntv_null_mean.notna()]
    rng = np.random.default_rng(SEED)
    rows = []
    for (graph, signal), g in f.groupby(["graph", "signal"], sort=False):
        u, inv = np.unique(g.run_id.to_numpy(), return_inverse=True)
        obs = np.bincount(inv, g.ntv.to_numpy(), len(u))
        nul = np.bincount(inv, g.ntv_null_mean.to_numpy(), len(u))
        cnt = np.bincount(inv, minlength=len(u)).astype(float)
        ok = g.ntv_null_sd.to_numpy() > 1e-9
        zv = np.where(ok, (g.ntv - g.ntv_null_mean).to_numpy() / np.where(ok, g.ntv_null_sd.to_numpy(), 1), 0.0)
        zs = np.bincount(inv, zv, len(u))
        zc = np.bincount(inv, ok.astype(float), len(u))
        ratio_b, z_b = [], []
        for _ in range(BOOT):
            k = rng.integers(0, len(u), len(u))
            ratio_b.append(obs[k].sum() / nul[k].sum())
            z_b.append(zs[k].sum() / max(zc[k].sum(), 1))
        rows.append({"graph": graph, "signal": signal, "runs": len(u), "run_rounds": len(g),
                     "ntv": g.ntv.mean(), "null": g.ntv_null_mean.mean(), "ratio": obs.sum() / nul.sum(),
                     "ratio_lo": np.quantile(ratio_b, 0.025), "ratio_hi": np.quantile(ratio_b, 0.975),
                     "z": zs.sum() / max(zc.sum(), 1), "z_lo": np.quantile(z_b, 0.025),
                     "z_hi": np.quantile(z_b, 0.975), "smooth_share": float((g.ntv_p <= 0.05).mean()),
                     "above_null_share": float((g.ntv > g.ntv_null_mean + 1e-12).mean())})
    out = pd.DataFrame(rows).sort_values(["signal", "graph"])
    out.to_csv(DATA / "smooth.csv", index=False)
    pd.set_option("display.width", 220)
    print(out.round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
