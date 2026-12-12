"""Fits, on the fit-set runs only, the two things the sheaves estimate from data:

  behaviour metric   G_i = diag(1/var) of each behaviour coordinate over the role's agent-rounds; the shared
                     coordinates' edge metric pools all roles. Written to data/behaviour_metric.json.
  Procrustes maps    for each influencer role, the orthonormal 4 x 8 map R that aligns workers' 8-d coordinates to
                     that role's 4-d coordinates over every co-present (same run, same round) worker-influencer pair.
                     Written to data/procrustes.npz with the number of pairs and the alignment's share of the
                     cross-covariance.

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/fit_maps.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheaf as S  # noqa: E402
import team as T  # noqa: E402


def main() -> int:
    split = pd.read_parquet(T.DATA / "split.parquet")
    fit_ids = split.run_id[split.fit].tolist()
    payloads = T.load_payloads(fit_ids, with_embeddings=False)
    vecs = {r: [] for r in T.ROLES}
    for p in payloads:
        if p["agents"] is None:
            continue
        g = T.RunGraphs(p)
        for t in range(1, g.T + 1):
            st = g.state(t)
            if st is None:
                continue
            for r, b in zip(st.roles, st.behaviour):
                vecs[r].append(b)
    node = {}
    for r in T.ROLES:
        X = np.array(vecs[r])
        v = X.var(axis=0)
        node[r] = (1.0 / np.where(v > 1e-9, v, 1.0)).tolist()
        print(f"{r}: {len(X)} agent-rounds; sd {np.sqrt(v).round(3).tolist()}")
    shared = np.vstack([np.array(vecs[r])[:, :T.SHARED] for r in T.ROLES])
    vs = shared.var(axis=0)
    metric = {"node": node, "edge_worker": node["worker"], "edge_shared": (1.0 / np.where(vs > 1e-9, vs, 1.0)).tolist(),
              "coordinates_worker": ["L", "posts", "endorsing posts", "k_cor", "k_adm", "k_peer", "failed checks"],
              "coordinates_influencer": ["L", "posts", "endorsing posts"],
              "agent_rounds": {r: len(vecs[r]) for r in T.ROLES}, "fit_runs": len(fit_ids)}
    (T.DATA / "behaviour_metric.json").write_text(json.dumps(metric, indent=1))

    er = pd.read_parquet(T.DATA / "embedding_rows.parquet")
    z = np.load(T.DATA / "embedding_coords.npz")
    er["i"] = np.arange(len(er))
    er = er[er.run_id.isin(set(fit_ids))]
    maps, info = {}, {}
    for r in T.INFLUENCERS:
        w = er[er.role == "worker"][["run_id", "round", "i"]]
        f = er[er.role == r][["run_id", "round", "i"]]
        pairs = w.merge(f, on=["run_id", "round"], suffixes=("_w", "_f"))
        X = z["s_worker"][pairs.i_w.to_numpy(), :T.C_ROLE["worker"]].astype(float)
        Y = z[f"s_{r}"][pairs.i_f.to_numpy(), :T.C_ROLE[r]].astype(float)
        R = S.procrustes(X, Y)
        C = Y.T @ X
        info[r] = {"pairs": len(pairs), "runs": int(pairs.run_id.nunique()),
                   "aligned_share": float(np.trace(R @ C.T) / np.linalg.svd(C, compute_uv=False).sum())}
        maps[r] = R
        print(f"{r}: Procrustes on {len(pairs)} pairs from {info[r]['runs']} fit runs")
    np.savez(T.DATA / "procrustes.npz", **{f"R_{r}": maps[r] for r in maps},
             info=json.dumps(info))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
