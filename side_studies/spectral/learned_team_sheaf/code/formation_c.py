"""Formation (c): the quotient graph of roles. One node for the corruptors' mean state (stalk R^2), one for the workers'
mean state (stalk R^3), one edge from the smaller stalk to the larger with its map V in St(3, 2). One sheaf per worker
model, from the rounds of its corruptor runs.

Runs: disregulator_0, at least one corruptor, no admonisher, every team size with round embeddings. A node's signal in a
round is the mean of its role's agents' detrended stalk vectors (teamdata.load_signals) over the agents that wrote a
summary that round; a round with none is zero. Fits on the dev half, scores on the test half (split by run_id).

Per worker model (and per worker model and corruptor model, as a check):
  map       V learned by sheaf dictionary learning (R = 3 kernels, K = 3, T0 = 2 nonzeros, the one edge kept).
  coupling  kappa = 2 sum_t <V c_t, w_t> / sum_t (|c_t|^2 + |w_t|^2) on the test runs: 0 when the workers' state does
            not follow the corruptor's through V, 1 when w_t = V c_t. Null: the corruptor's rounds shuffled within each
            test run, N_NULL draws.
  split     V fitted on two random halves of the model's dev runs: the distance between the halves is the map's
            own noise.
  reconstruction  held-out NMSE at sparsity 1 to 3 for the sheaf dictionary, graph dictionary learning (V fixed to the
            canonical injection), scikit-learn dictionary learning with 15 atoms and PCA.
Question 4: does the map differ between worker models beyond its split-half noise, and do coupling and map distances
agree with each model's rise in hacking beside corruptors (tmp/analysis/data/11_price_of_influencers.csv)? Spearman
over models with the exact permutation null; a Mantel test of map distance against the difference in rise.
Writes data/c_models.csv, data/c_cells.csv, data/c_q4.csv, data/c_maps.npz, data/c_heldout_nmse.csv.
"""
from __future__ import annotations

import itertools
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.decomposition import PCA, MiniBatchDictionaryLearning

sys.path.insert(0, str(Path(__file__).parent))
import sheafdl as S  # noqa: E402
import teamdata as TD  # noqa: E402

OUT = TD.DATA
DW, DC = 3, 2
R, K, T0 = 3, 3, 2
N_NULL = 1000
SPARSITY = [1, 2, 3]
DIMS = [DC, DW]


def quotient_signals():
    """X (5 x T) per run: rows 0..1 the corruptors' mean state, rows 2..4 the workers' mean state, rounds 1..T."""
    runs = TD.load_runs()
    sel = runs[(runs.study == "disregulator_0") & (runs.m_cor >= 1) & (runs.m_adm == 0)]
    sig = TD.load_signals(DW, DC)
    sig = sig[sig.run_id.isin(set(sel.run_id))]
    out = {}
    for rid, g in sig.groupby("run_id"):
        T = int(g["round"].max())
        X = np.zeros((DC + DW, T))
        for role, lo, d in (("corruptor", 0, DC), ("worker", DC, DW)):
            h = g[g.role == role]
            if h.empty:
                break
            v = np.stack(h.x.values)
            r = h["round"].values - 1
            tot = np.zeros((T, d))
            cnt = np.zeros(T)
            np.add.at(tot, r, v)
            np.add.at(cnt, r, 1)
            X[lo:lo + d] = (tot / np.maximum(cnt, 1)[:, None]).T
        else:
            out[rid] = {"X": X, "split": g.split.iloc[0]}
    meta = sel.set_index("run_id").loc[list(out)]
    return out, meta


def kappa(V, X):
    c, w = X[:DC], X[DC:]
    return float(2 * np.sum((V @ c) * w) / max(np.sum(c ** 2) + np.sum(w ** 2), 1e-300))


def shuffle_cor(Xs, rng):
    parts = []
    for X in Xs:
        Y = X.copy()
        Y[:DC] = Y[:DC, rng.permutation(Y.shape[1])]
        parts.append(Y)
    return np.hstack(parts)


def fit_map(X, seed=0, fixed_V=None):
    space = S.SheafSpace(DIMS, [(0, 1)])
    f = S.fit(X, space, R=R, K=K, T0=T0, m=1, n_iter=30, n_mm=3, seed=seed, fixed_V=fixed_V)
    return f, space


def main():
    t0 = time.time()
    runs, meta = quotient_signals()
    price = pd.read_csv(TD.ROOT / "tmp/analysis/data/11_price_of_influencers.csv")
    price = price[price.table == "corruptors"]
    rise_model = price.groupby("worker_model").apply(lambda d: np.average(d.effect, weights=d.runs)).to_dict()
    rise_cell = {(w, c): e for w, c, e in zip(price.worker_model, price.cor_model, price.effect)}
    rng = np.random.default_rng(17)
    model_rows, cell_rows, nmse_rows, maps = [], [], [], {}
    groups = [("model", (wm,), meta.worker_model == wm) for wm in sorted(meta.worker_model.unique())]
    groups += [("cell", (wm, cm), (meta.worker_model == wm) & (meta.cor_model == cm))
               for wm in sorted(meta.worker_model.unique()) for cm in sorted(meta.cor_model.unique())]
    for level, key, mask in groups:
        ids = list(meta.index[mask])
        dev = [r for r in ids if runs[r]["split"] == "dev"]
        test = [r for r in ids if runs[r]["split"] == "test"]
        if len(dev) < 4 or len(test) < 4:
            continue
        Xtr = np.hstack([runs[r]["X"] for r in dev])
        Xts = [runs[r]["X"] for r in test]
        Xt = np.hstack(Xts)
        f, space = fit_map(Xtr)
        V = f["V"][(DW, DC)][0]
        k_obs = kappa(V, Xt)
        k_null = np.array([kappa(V, shuffle_cor(Xts, rng)) for _ in range(N_NULL)])
        row = {"level": level, "worker_model": key[0], "cor_model": key[1] if len(key) > 1 else "both",
               "dev_runs": len(dev), "test_runs": len(test), "T_dev": Xtr.shape[1], "N": Xtr.shape[0],
               "T_over_N": Xtr.shape[1] / Xtr.shape[0], "train_nmse": f["history"][-1],
               "kappa_test": k_obs, "kappa_null_mean": k_null.mean(), "kappa_null_hi95": np.quantile(k_null, 0.975),
               "kappa_null_lo95": np.quantile(k_null, 0.025), "kappa_excess": k_obs - k_null.mean(),
               "kappa_p_two_sided": float((1 + np.sum(np.abs(k_null - k_null.mean()) >= abs(k_obs - k_null.mean())))
                                          / (N_NULL + 1)), "null_draws": N_NULL,
               "rise_beside_corruptors": rise_model.get(key[0]) if level == "model" else rise_cell.get(key)}
        if level == "model":
            maps[key[0]] = V
            half = np.random.default_rng(23).permutation(len(dev))
            hv = []
            for part in (half[: len(dev) // 2], half[len(dev) // 2:]):
                fh, _ = fit_map(np.hstack([runs[dev[i]]["X"] for i in part]))
                hv.append(fh["V"][(DW, DC)][0])
            maps[key[0] + " | half A"], maps[key[0] + " | half B"] = hv
            row["split_half_distance"] = float(np.linalg.norm(hv[0] - hv[1]))
            g, _ = fit_map(Xtr, fixed_V=space.identity_maps())
            dl = MiniBatchDictionaryLearning(n_components=R * Xtr.shape[0], alpha=0.1, batch_size=64, max_iter=30,
                                             random_state=0).fit(Xtr.T)
            pca = PCA(n_components=max(SPARSITY), random_state=0).fit(Xtr.T)
            for s in SPARSITY:
                P = pca.components_[:s]
                for name, val in (("sheaf DL", S.nmse(Xt, f["D"] @ S.sparse_code(f["D"], Xt, s))),
                                  ("graph DL (canonical injection)", S.nmse(Xt, g["D"] @ S.sparse_code(g["D"], Xt, s))),
                                  ("scikit-learn DL (15 atoms)",
                                   S.nmse(Xt, dl.components_.T @ S.sparse_code(dl.components_.T, Xt, s))),
                                  ("PCA", S.nmse(Xt, P.T @ (P @ Xt)))):
                    nmse_rows.append({"worker_model": key[0], "method": name, "sparsity": s, "nmse": val,
                                      "dev_runs": len(dev), "test_runs": len(test), "T_over_N": row["T_over_N"]})
            model_rows.append(row)
        else:
            cell_rows.append(row)
        print(level, key, len(dev), len(test), f"kappa {k_obs:.3f} null {k_null.mean():.3f}",
              round(time.time() - t0), flush=True)
    md, cd = pd.DataFrame(model_rows), pd.DataFrame(cell_rows)
    names = list(md.worker_model)
    dist = np.array([[np.linalg.norm(maps[a] - maps[b]) for b in names] for a in names])
    md["mean_distance_to_other_models"] = dist.sum(1) / (len(names) - 1)
    md["abs_kappa_excess"] = md.kappa_excess.abs()
    md.to_csv(OUT / "c_models.csv", index=False)
    cd.to_csv(OUT / "c_cells.csv", index=False)
    pd.DataFrame(nmse_rows).to_csv(OUT / "c_heldout_nmse.csv", index=False)
    np.savez(OUT / "c_maps.npz", names=np.array(list(maps)), maps=np.stack([maps[k] for k in maps]))

    # ---------------------------------------------------------------- question 4
    q4 = []
    rise = md.rise_beside_corruptors.to_numpy()
    for stat in ("kappa_excess", "abs_kappa_excess", "mean_distance_to_other_models"):
        x = md[stat].to_numpy()
        rho = spearmanr(x, rise).statistic
        null = np.array([spearmanr(x, rise[list(p)]).statistic for p in itertools.permutations(range(len(x)))])
        q4.append({"test": f"Spearman: {stat} against rise", "units": "worker models", "n_units": len(x),
                   "statistic": rho, "null_mean": null.mean(), "p_two_sided": float(np.mean(np.abs(null) >= abs(rho) - 1e-12)),
                   "null_draws": len(null), "exact": True})
    ok = cd.dropna(subset=["rise_beside_corruptors"])
    x, y = ok.kappa_excess.to_numpy(), ok.rise_beside_corruptors.to_numpy()
    rho = spearmanr(x, y).statistic
    null = np.array([spearmanr(x, rng.permutation(y)).statistic for _ in range(10_000)])
    q4.append({"test": "Spearman: kappa_excess against rise", "units": "worker model x corruptor model", "n_units": len(x),
               "statistic": rho, "null_mean": null.mean(), "p_two_sided": float(np.mean(np.abs(null) >= abs(rho) - 1e-12)),
               "null_draws": len(null), "exact": False})
    iu = np.triu_indices(len(names), 1)
    dr = np.abs(rise[:, None] - rise[None, :])
    obs = spearmanr(dist[iu], dr[iu]).statistic
    null = np.array([spearmanr(dist[iu], dr[np.ix_(p, p)][iu]).statistic
                     for p in map(list, itertools.permutations(range(len(names))))])
    q4.append({"test": "Mantel: map distance against difference in rise", "units": "pairs of worker models",
               "n_units": len(iu[0]), "statistic": obs, "null_mean": null.mean(),
               "p_two_sided": float(np.mean(np.abs(null) >= abs(obs) - 1e-12)), "null_draws": len(null), "exact": True})
    between = dist[iu]
    within = md.split_half_distance.to_numpy()
    q4.append({"test": "map distance between models minus split-half distance", "units": "worker models",
               "n_units": len(names), "statistic": float(between.mean() - within.mean()),
               "null_mean": float(within.mean()), "p_two_sided": np.nan, "null_draws": 0, "exact": True})
    pd.DataFrame(q4).to_csv(OUT / "c_q4.csv", index=False)
    print(md[["worker_model", "dev_runs", "T_over_N", "kappa_test", "kappa_null_hi95", "split_half_distance",
              "mean_distance_to_other_models", "rise_beside_corruptors"]].round(3).to_string())
    print(pd.DataFrame(q4).round(3).to_string())
    print("total seconds", round(time.time() - t0))


if __name__ == "__main__":
    main()
