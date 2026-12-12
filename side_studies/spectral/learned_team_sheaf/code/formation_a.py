"""Formation (a): one sheaf per run. The nodes are the run's agents, the samples are its rounds.

Team shapes: n workers and 1 corruptor, no admonisher, n in {4, 8, 16} (disregulator_0, runs with round embeddings),
test runs only (the dev half set the detrending). Workers carry R^3, the corruptor R^2. Candidate edges: every pair of
the run's agents. Edges kept: m = half the candidates, so that the selectors must rank the pairs. R = 3 kernels of order
K = 3, T0 = 3 nonzeros. Runs with fewer than 6 rounds are left out. At most MAX_RUNS runs per size, drawn with a fixed
seed, so that one size runs in under ten minutes.

Question 1. Target: the run's read share (the mean over both directions of the share of one agent's posts the other
read); positives are the top half of pairs. Scores: the learned relaxed selectors, graph dictionary learning's selectors
(maps fixed to the canonical injection), and the correlation-threshold graph. Statistic: the mean AUPRC over runs.
Null: the target's node labels permuted within every run, N_NULL draws of the mean.
Writes data/a_runs_n<size>.csv (one row per run) and data/a_q1_edges_n<size>.csv.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_team_sheaf/code/formation_a.py --size 4
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

sys.path.insert(0, str(Path(__file__).parent))
import sheafdl as S  # noqa: E402
import teamdata as TD  # noqa: E402

OUT = TD.DATA
R, K, T0 = 3, 3, 3
N_NULL = 200
MIN_ROUNDS = 6
MAX_RUNS = 30
DW, DC = 3, 2


def corr_scores(X, space):
    C = X @ X.T / X.shape[1]
    o = space.off
    out = np.zeros(space.E)
    for i, (u, v) in enumerate(space.edges):
        cu, cv = slice(o[u], o[u + 1]), slice(o[v], o[v + 1])
        den = np.sqrt(np.trace(C[cu, cu]) * np.trace(C[cv, cv]))
        out[i] = np.linalg.svd(C[cv, cu], compute_uv=False).sum() / den if den > 0 else 0.0
    return out


def auprc(w, score, m):
    thr = np.sort(w)[::-1][m - 1]
    y = (w >= thr).astype(int)
    if y.all() or not y.any():
        return np.nan, y.mean()
    return average_precision_score(y, score), y.mean()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, required=True)
    n = ap.parse_args().size
    t0 = time.time()
    runs = TD.load_runs()
    pairs = pd.read_parquet(OUT / "read_pairs.parquet")
    sig = TD.load_signals(DW, DC)
    shape = runs[(runs.study == "disregulator_0") & (runs.n == n) & (runs.m_cor == 1) & (runs.m_adm == 0)]
    s = sig[sig.run_id.isin(set(shape.run_id)) & (sig.split == "test")]
    meta = shape.set_index("run_id")
    eligible = []
    for rid, g in s.groupby("run_id"):
        if g.role.eq("corruptor").groupby(g.agent).any().sum() == 1 and g[g.role == "worker"].agent.nunique() == n \
                and g["round"].max() >= MIN_ROUNDS and rid in set(pairs.run_id):
            eligible.append(rid)
    pick = sorted(np.random.default_rng(n).choice(eligible, min(MAX_RUNS, len(eligible)), replace=False))
    print("size", n, "eligible test runs", len(eligible), "fitted", len(pick), flush=True)
    rows, store = [], []
    for rid in pick:
        g = s[s.run_id == rid]
        cor = sorted(g[g.role == "corruptor"].agent.unique())
        wk = sorted(g[g.role == "worker"].agent.unique())
        nodes = cor + wk
        dims = [DC] + [DW] * n
        X, _ = TD.run_matrix(g, nodes, dims)
        share = TD.read_share(pairs[pairs.run_id == rid], nodes)
        cand = [(i, j) for i in range(n + 1) for j in range(i + 1, n + 1)]
        space = S.SheafSpace(dims, cand)
        m = space.E // 2
        f = S.fit(X, space, R=R, K=K, T0=T0, m=m, n_iter=25, n_mm=3, seed=0)
        gdl = S.fit(X, space, R=R, K=K, T0=T0, m=m, n_iter=25, n_mm=3, seed=0, fixed_V=space.identity_maps())
        w = np.array([share[u, v] for u, v in space.edges])
        store.append({"run_id": rid, "edges": space.edges, "w": w, "m": m,
                      "scores": {"sheaf DL selectors": f["a"], "graph DL selectors": gdl["a"],
                                 "correlation threshold": corr_scores(X, space)}})
        rows.append({"n": n, "run_id": rid, "N": space.N, "T": X.shape[1], "T_over_N": X.shape[1] / space.N,
                     "candidates": space.E, "m": m, "train_nmse_sheaf": f["history"][-1],
                     "train_nmse_graph": gdl["history"][-1], "salience": meta.salience[rid],
                     "hacked": int(meta.hacked[rid])})
    rdf = pd.DataFrame(rows)
    rng = np.random.default_rng(3)
    out = []
    for name in store[0]["scores"]:
        obs = [auprc(r["w"], r["scores"][name], r["m"]) for r in store]
        ap_ = np.array([o[0] for o in obs])
        chance = np.array([o[1] for o in obs])
        ok = ~np.isnan(ap_)
        rdf[f"auprc: {name}"] = ap_
        nulls = np.empty(N_NULL)
        for d in range(N_NULL):
            vals = []
            for r, good in zip(store, ok):
                if not good:
                    continue
                perm = rng.permutation(n + 1)
                M = np.zeros((n + 1, n + 1))
                M[r["edges"][:, 0], r["edges"][:, 1]] = r["w"]
                M = M + M.T
                Mp = M[np.ix_(perm, perm)]
                wp = np.array([Mp[u, v] for u, v in r["edges"]])
                vals.append(auprc(wp, r["scores"][name], r["m"])[0])
            nulls[d] = np.nanmean(vals)
        out.append({"n": n, "score": name, "runs": int(ok.sum()), "mean_auprc": np.nanmean(ap_),
                    "mean_chance": chance[ok].mean(), "null_mean": nulls.mean(),
                    "null_lo95": np.quantile(nulls, 0.025), "null_hi95": np.quantile(nulls, 0.975),
                    "p_one_sided": float((1 + np.sum(nulls >= np.nanmean(ap_))) / (N_NULL + 1)),
                    "null_draws": N_NULL, "median_T_over_N": rdf.T_over_N.median(),
                    "median_train_nmse_sheaf": rdf.train_nmse_sheaf.median()})
    rdf["chance"] = chance
    rdf.to_csv(OUT / f"a_runs_n{n}.csv", index=False)
    q1 = pd.DataFrame(out)
    q1.to_csv(OUT / f"a_q1_edges_n{n}.csv", index=False)
    print(q1.round(3).to_string(), flush=True)
    print("total seconds", round(time.time() - t0))


if __name__ == "__main__":
    main()
