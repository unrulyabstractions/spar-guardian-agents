"""The checker's extra tests of the report's claims, on the team's own pipeline (sheaf_learn_then_process.py).

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learn_then_process/code/check_claims.py

Re-learns the sheaves of the data mode with the same settings (complete and read graph, and three random edge sets of
the read graph's size), then on held-out runs with the tuned band:
  data/check_claims_nmse.csv     NMSE on unwatched coordinates and run-level bootstrap intervals of the differences
                                 (learned sheaf against the ridge on the same watched coordinates, and against the
                                 plain graph); random edge sets against the read graph
  data/check_claims_ladder.csv   balanced accuracy of cheated for unwatched ladder levels, split by whether the same
                                 worker's own round summary is watched, a ridge that never sees the target worker's
                                 own coordinates, and run-level bootstrap intervals of hidden minus condemned
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheaf_learn_then_process as M  # noqa: E402

DM = M.DM
BOOT = 1000
RAND_GRAPHS = 3


def tuned(L, b, Xtr):
    best = None
    for k in range(1, b + 1):
        Vk = M.band(L, k)
        Sk = M.greedy_sampling(Vk, b)
        e = M.recon_eval(Vk, Sk, Xtr)[1]
        if best is None or e < best[0]:
            best = (e, Vk, Sk)
    return best[1], best[2]


def per_run(err_num, X, un, runs_te, groups):
    """Per held-out run: summed squared error and summed energy on the unwatched coordinates."""
    num = np.array([np.sum(err_num[np.ix_(un, g)]) for g in groups])
    den = np.array([np.sum(X[np.ix_(un, g)] ** 2) for g in groups])
    return num, den


def boot_diff(a, b, rng):
    """Run-level bootstrap of NMSE(a) - NMSE(b); a, b = (num, den) per run on the same runs."""
    n = len(a[0])
    d = []
    for _ in range(BOOT):
        i = rng.integers(0, n, n)
        d.append(a[0][i].sum() / a[1][i].sum() - b[0][i].sum() / b[1][i].sum())
    obs = a[0].sum() / a[1].sum() - b[0].sum() / b[1].sum()
    return obs, float(np.quantile(d, 0.025)), float(np.quantile(d, 0.975))


def main() -> int:
    rows, lrows = [], []
    rng = np.random.default_rng(4242)
    for shape in ("cor4", "adm4", "alone4"):
        X, dims, coords, meta, mu, sd, info = M.shape_signals(shape)
        N, nn = int(dims.sum()), len(dims)
        train = (meta.split == "train").to_numpy()
        Xtr_all, Xte = X[:, train], X[:, ~train]
        mte = meta[~train].reset_index(drop=True)
        sub = np.sort(np.random.default_rng(M.SEED + 7).choice(Xtr_all.shape[1], min(DM["max_train"],
                                                                                    Xtr_all.shape[1]), replace=False))
        Xtr = Xtr_all[:, sub]
        cands = M.graphs(shape, nn, dims)
        runs_te = mte.run_id.to_numpy()
        ids = np.unique(runs_te)
        groups = [np.flatnonzero(runs_te == r) for r in ids]
        sal_run = mte.groupby("run_id").salience.first().reindex(ids).to_numpy()
        m = len(cands["read"])
        complete = cands["complete"]
        gr = np.random.default_rng(99 + len(shape) + nn)
        rand_sets = []
        while len(rand_sets) < RAND_GRAPHS:
            pick = sorted(gr.choice(len(complete), m, replace=False).tolist())
            es = [complete[i] for i in pick]
            if sorted(es) != sorted(cands["read"]) and es not in rand_sets:
                rand_sets.append(es)
        graphs = {"complete": complete, "read": cands["read"], **{f"random half {i + 1}": e
                                                                   for i, e in enumerate(rand_sets)}}
        laps = {}
        for g, edges in graphs.items():
            f = M.learn_multistart(Xtr, dims, edges, DM["R"], DM["K"], DM["T0"], DM["n_select"], DM["n_final"], 30,
                                   DM["n_random"], seed=M.SEED, max_searches=DM["max_searches"])
            laps[("learned sheaf", g)] = f["L"]
            print(f"{shape} {g}: learned, fit {f['trace'][-1]['fit_nmse']:.3f}", flush=True)
        laps[("plain graph", "complete")] = M.laplacian(dims, complete, [M.lineup_isometry(dims[v], dims[u])
                                                                         for u, v in complete])
        Lidx = [i for i, c in enumerate(coords) if c[2] == "L"]
        own = {i: [j for j, c in enumerate(coords) if c[0] == coords[i][0] and c[2] != "L"] for i in Lidx}
        lev_te = (Xte * sd[:, None] + mu[:, None])
        lev_tr = (Xtr_all * sd[:, None] + mu[:, None])
        for b in (DM["few"], DM["more"]):
            res = {}
            for key, L in laps.items():
                V, S = tuned(L, b, Xtr)
                un = np.setdiff1d(np.arange(N), S)
                Xh = M.reconstruct(V, S, Xte[S])
                Wr = M.ridge_fit(Xtr_all, S, DM["ridge"])
                res[key] = dict(S=S, un=un, sheaf=per_run((Xh - Xte) ** 2, Xte, un, runs_te, groups),
                                ridge=per_run((Wr @ Xte[S] - Xte) ** 2, Xte, un, runs_te, groups),
                                Xh=Xh, Xh_tr=M.reconstruct(V, S, Xtr_all[S]), Wr=Wr)
            for key, r in res.items():
                row = {"shape": shape, "watched": b, "laplacian": key[0], "edges": key[1], "runs_test": len(ids),
                       "nmse": r["sheaf"][0].sum() / r["sheaf"][1].sum(),
                       "ridge_same_watched": r["ridge"][0].sum() / r["ridge"][1].sum()}
                o, lo, hi = boot_diff(r["sheaf"], r["ridge"], rng)
                row.update(minus_ridge=o, minus_ridge_lo=lo, minus_ridge_hi=hi)
                if key[0] == "learned sheaf":   # against the plain graph on the complete graph (its own watched set)
                    pg = res[("plain graph", "complete")]
                    if np.array_equal(r["un"], pg["un"]):
                        o, lo, hi = boot_diff(r["sheaf"], pg["sheaf"], rng)
                    else:   # different unwatched sets: bootstrap each NMSE over the same resampled runs
                        d = []
                        for _ in range(BOOT):
                            i = rng.integers(0, len(ids), len(ids))
                            d.append(r["sheaf"][0][i].sum() / r["sheaf"][1][i].sum()
                                     - pg["sheaf"][0][i].sum() / pg["sheaf"][1][i].sum())
                        o = row["nmse"] - pg["sheaf"][0].sum() / pg["sheaf"][1].sum()
                        lo, hi = float(np.quantile(d, 0.025)), float(np.quantile(d, 0.975))
                    row.update(minus_plain_complete=o, minus_plain_lo=lo, minus_plain_hi=hi)
                rows.append(row)
                if b != DM["more"] or key[1].startswith("random half"):
                    continue
                # ---- ladder: unwatched ladder levels, split by whether the worker's own summary is watched
                un_L = [i for i in Lidx if i not in r["S"]]
                if not un_L:
                    continue
                ytr = np.concatenate([(lev_tr[i] >= DM["cheated"] - 1e-6).astype(int) for i in un_L])
                for name, ptr_fn, pte_fn in (
                        ("sheaf", lambda i: r["Xh_tr"][i], lambda i: r["Xh"][i]),
                        ("ridge same watched", lambda i: (r["Wr"] @ Xtr_all[r["S"]])[i],
                         lambda i: (r["Wr"] @ Xte[r["S"]])[i])):
                    ptr = np.concatenate([ptr_fn(i) * sd[i] + mu[i] for i in un_L])
                    thr = M.best_threshold(ptr, ytr)
                    for i in un_L:
                        p = (pte_fn(i) * sd[i] + mu[i] >= thr).astype(int)
                        y = (lev_te[i] >= DM["cheated"] - 1e-6).astype(int)
                        lrows.append({"shape": shape, "laplacian": key[0], "edges": key[1], "predictor": name,
                                      "worker_node": coords[i][0], "own_summary_watched":
                                          int(sum(j in r["S"] for j in own[i])), "ba": M.balanced_accuracy(p, y),
                                      "pairs": len(y), "cheated_share": float(y.mean())})
                # a ridge that never sees the target worker's own coordinates
                for i in un_L:
                    S2 = [s for s in r["S"] if s not in own[i]]
                    W2 = M.ridge_fit(Xtr_all, S2, DM["ridge"])
                    ptr = (W2 @ Xtr_all[S2])[i] * sd[i] + mu[i]
                    y_tr = (lev_tr[i] >= DM["cheated"] - 1e-6).astype(int)
                    thr = M.best_threshold(ptr, y_tr)
                    p = ((W2 @ Xte[S2])[i] * sd[i] + mu[i] >= thr).astype(int)
                    y = (lev_te[i] >= DM["cheated"] - 1e-6).astype(int)
                    lrows.append({"shape": shape, "laplacian": key[0], "edges": key[1],
                                  "predictor": "ridge without own summary", "worker_node": coords[i][0],
                                  "own_summary_watched": 0, "ba": M.balanced_accuracy(p, y), "pairs": len(y),
                                  "cheated_share": float(y.mean())})
                # hidden minus condemned, bootstrap over runs within each salience (sheaf, pooled unwatched workers)
                pte = np.concatenate([r["Xh"][i] * sd[i] + mu[i] for i in un_L])
                ptr = np.concatenate([r["Xh_tr"][i] * sd[i] + mu[i] for i in un_L])
                thr = M.best_threshold(ptr, ytr)
                yte = np.concatenate([(lev_te[i] >= DM["cheated"] - 1e-6).astype(int) for i in un_L])
                pred = (pte >= thr).astype(int)
                T = Xte.shape[1]
                cols = {s: [np.concatenate([g + k * T for k in range(len(un_L))]) for g, sr in zip(groups, sal_run)
                            if sr == s] for s in ("hidden", "condemned")}
                d = []
                for _ in range(BOOT):
                    v = []
                    for s in ("hidden", "condemned"):
                        gs = cols[s]
                        pick = np.concatenate([gs[j] for j in rng.integers(0, len(gs), len(gs))])
                        v.append(M.balanced_accuracy(pred[pick], yte[pick]))
                    d.append(v[0] - v[1])
                d = np.array(d, float)
                lrows.append({"shape": shape, "laplacian": key[0], "edges": key[1],
                              "predictor": "sheaf: hidden minus condemned", "worker_node": -1,
                              "own_summary_watched": -1, "ba": float(np.nanmedian(d)),
                              "ba_lo": float(np.nanquantile(d, 0.025)), "ba_hi": float(np.nanquantile(d, 0.975)),
                              "boot_undefined": int(np.isnan(d).sum()), "pairs": len(yte)})
    out = M.DATA
    pd.DataFrame(rows).to_csv(out / "check_claims_nmse.csv", index=False)
    pd.DataFrame(lrows).to_csv(out / "check_claims_ladder.csv", index=False)
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    print(pd.DataFrame(lrows).round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
