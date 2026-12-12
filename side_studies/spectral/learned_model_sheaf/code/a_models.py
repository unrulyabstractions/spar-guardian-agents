"""Formation (a): the worker models are the nodes, one sample is one condition.

Nodes. The ten worker models. A node's stalk holds its workers' cumulative ladder distribution in a condition (the
share at looked or above, tempted or above, cheated, hacked), averaged over the model's runs of that condition. A model
run in fewer than 10 conditions carries only its cheated share (stalk R^1): its conditions cannot estimate more.
Samples. The conditions (n, m_cor, m_adm, corruptor model, admonisher model, salience, pressure, system prompt). A
model that never ran a condition is masked there: the loss, the codes and the covariance use observed entries only.
Each stalk coordinate is z-scored over the model's own training conditions.
Edges. The candidates are the pairs of models that ran together in 10 or more conditions (a fact of the design, not of
the outcomes): an edge to a model with fewer shared conditions carries no data and drew the edge budget in a first fit.
The number kept, m, and the sparsity T0 are chosen on a validation split inside each training fold. R = 3 kernels of
order K = 2. Each fit keeps the best of several random starts by its training error.

Q1 (family): the selectors of a fit on every condition, averaged over 20 random starts and from the best start, against
the models' labs, under 10,000 shuffles of the lab labels over the models, beside a correlation graph (the cheated
share's correlation over shared conditions). The agreement of the selectors between starts says whether the edges are
identified at all.
Q3 (held-out conditions): 5 folds over the conditions that two or more models ran (all runs of a condition in one
fold, so the test runs are held out by run_id). In a test condition each observed model is hidden in turn and predicted
from the codes of the observed models (atoms centred at observed nodes only). Null: the same fit on training data whose
conditions are shuffled within each model (10 draws per fold). Smoothness: the held-out conditions' total variation on
the learned sheaf, on the same edges with identity maps, and with conditions shuffled (200 draws per fold).

Writes data/a_*.csv.
    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/a_models.py
"""
from __future__ import annotations

import time
from itertools import combinations

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from common import COND, DATA, FAMILY, LADDER, SHORT, logistic_factor_predict, runs, sd, zscore

R, K, ITERS = 3, 2, 30
M_GRID, T0_GRID, MG_GRID = (3, 5, 10), (1, 2), (20, 50, 100)
FOLDS, STARTS_CV, STARTS_FULL, NULL_DRAWS, LABEL_DRAWS = 5, 3, 20, 10, 10000
MIN_COND, MIN_SHARED = 10, 10
ORDER = ["claude-haiku-5.5", "claude-sonnet-5.5", "claude-opus-5.5", "gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol",
         "deepseek-v4.1-flash", "muse-ember", "qwen3.8-flash", "glm-5.3-flash"]


def cells():
    df = runs()
    df["cond"] = df[COND].astype(str).agg("|".join, axis=1)
    conds = sorted(df.cond.unique())
    cidx = {c: i for i, c in enumerate(conds)}
    mean = df.groupby(["worker_model", "cond"])[LADDER].mean()
    n_cond = df.groupby("worker_model").cond.nunique()
    dims = np.array([4 if n_cond[m] >= MIN_COND else 1 for m in ORDER])
    sheaf_rows = [(v, c) for v in range(len(ORDER)) for c in (LADDER if dims[v] == 4 else ["q_cheated"])]
    X = np.zeros((len(sheaf_rows), len(conds)))
    M = np.zeros_like(X, dtype=bool)
    for (mname, cond), vals in mean.iterrows():
        v = ORDER.index(mname)
        for i, (vv, c) in enumerate(sheaf_rows):
            if vv == v:
                X[i, cidx[cond]] = vals[c]
                M[i, cidx[cond]] = True
    return df, conds, dims, sheaf_rows, X, M


class Problem:
    def __init__(self, dims, sheaf_rows, M):
        self.dims, self.sheaf_rows = dims, sheaf_rows
        node = np.array([v for v, _ in sheaf_rows])
        self.rows_of = {v: np.where(node == v)[0] for v in range(len(dims))}
        self.shared = {(u, v): int((M[self.rows_of[u][0]] & M[self.rows_of[v][0]]).sum())
                       for u, v in combinations(range(len(dims)), 2)}
        self.cand = [e for e, c in self.shared.items() if c >= MIN_SHARED]
        self.sheaf = sd.Sheaf(dims, self.cand)
        g_edges = [(a, b) for a, b in combinations(range(len(sheaf_rows)), 2)
                   if node[a] == node[b] or tuple(sorted((node[a], node[b]))) in set(self.cand)]
        self.graph = sd.Sheaf(np.ones(len(sheaf_rows), int), g_edges, graph=True)

    def fit(self, Xz, M, m, T0, seed, starts=1, graph=False):
        sh = self.graph if graph else self.sheaf
        best, err = None, np.inf
        for s in range(starts):
            f = sd.learn(sh, Xz * M, m, R, K, T0, mask=M, iters=ITERS, seed=seed * 100 + s, init="random")
            e = sd.fit_error(f.L, f.theta, f.S, Xz * M, M)
            if e < err:
                best, err = f, e
        return best


def impute_cells(D, Xz, M, cols, rows_of, T0, lstsq=False, local=False):
    """For each test column and each observed model: hide the model's rows, code the others, predict its rows."""
    out = []
    for t in cols:
        present = [v for v, rr in rows_of.items() if M[rr, t].all()]
        if len(present) < 2:
            continue
        for v in present:
            obs = M[:, t].copy()
            obs[rows_of[v]] = False
            pred = sd.impute(D, Xz[:, t], obs, T0, lstsq=lstsq, local=local)
            out.append((t, v, pred[rows_of[v]]))
    return out


def others_mean(Xz, M, cols, rows_of, sheaf_rows):
    out = []
    coord = [c for _, c in sheaf_rows]
    for t in cols:
        present = [v for v, rr in rows_of.items() if M[rr, t].all()]
        if len(present) < 2:
            continue
        for v in present:
            pred = []
            for r in rows_of[v]:
                same = [i for i in range(len(coord)) if coord[i] == coord[r] and M[i, t] and sheaf_rows[i][0] != v]
                pred.append(Xz[same, t].mean() if same else 0.0)
            out.append((t, v, np.array(pred)))
    return out


def rayleigh(sh, a, V, x, present, rows_of):
    """Total variation over the edges among the observed models, over the signal's energy (TV(x) / ||x||^2)."""
    num = 0.0
    for j, (u, v) in enumerate(sh.edges):
        if u in present and v in present:
            num += a[j] * ((V[j] @ x[rows_of[u]] - x[rows_of[v]]) ** 2).sum()
    den = sum((x[rows_of[u]] ** 2).sum() for u in present)
    return num / den if den > 0 else np.nan


def smoothness(sh, fit, Xz, M, test_cols, rows_of, sheaf_rows, fold, draws=200):
    """The held-out conditions' total variation on the learned sheaf, on the same edges with identity maps (the cheated
    coordinate for a one-dimensional stalk), and on the learned sheaf with each model's held-out conditions shuffled."""
    ident = []
    for u, v in sh.edges:
        du, dv = len(rows_of[u]), len(rows_of[v])
        if du == dv:
            ident.append(np.eye(dv))
        else:
            e = np.zeros((dv, du))
            e[[i for i, r in enumerate(rows_of[v]) if sheaf_rows[r][1] == "q_cheated"][0], 0] = 1.0
            ident.append(e)
    cols = [t for t in test_cols if sum(M[rr, t].all() for rr in rows_of.values()) >= 2]
    pres = {t: [v for v, rr in rows_of.items() if M[rr, t].all()] for t in cols}
    learned = np.nanmean([rayleigh(sh, fit.a, fit.V, Xz[:, t], pres[t], rows_of) for t in cols])
    identity = np.nanmean([rayleigh(sh, fit.a, ident, Xz[:, t], pres[t], rows_of) for t in cols])
    rng = np.random.default_rng(300 + fold)
    null = []
    for _ in range(draws):
        Xs = Xz.copy()
        for v, rr in rows_of.items():
            own = [t for t in cols if v in pres[t]]
            Xs[np.ix_(rr, own)] = Xz[np.ix_(rr, list(rng.permutation(own)))]
        null.append(np.nanmean([rayleigh(sh, fit.a, fit.V, Xs[:, t], pres[t], rows_of) for t in cols]))
    null = np.array(null)
    return {"fold": fold, "test_conditions": len(cols), "tv_learned_maps": learned, "tv_identity_maps": identity,
            "tv_shuffled_mean": null.mean(), "tv_shuffled_sd": null.std(), "p_low": float((null <= learned).mean()),
            "draws": draws}


def validate(P, Xz, M, train_cols, rng):
    """Choose (m, T0) for the sheaf and for the graph on a validation split of the training conditions."""
    testable = [t for t in train_cols if sum(M[rr, t].all() for rr in P.rows_of.values()) >= 2]
    val = np.array(sorted(rng.choice(testable, max(1, len(testable) // 5), replace=False)))
    Mf = M.copy()
    Mf[:, [t for t in range(M.shape[1]) if t not in set(train_cols)]] = False
    Mf[:, val] = False
    best = {}
    for graph, grid in ((False, M_GRID), (True, MG_GRID)):
        scores = {}
        for m in grid:
            for T0 in T0_GRID:
                f = P.fit(Xz, Mf, m, T0, seed=1, graph=graph)
                pr = impute_cells(f.D, Xz, M, val, P.rows_of, T0, local=True)
                scores[(m, T0)] = np.mean([((p - Xz[P.rows_of[v], t]) ** 2).mean() for t, v, p in pr])
        best["graph" if graph else "sheaf"] = min(scores, key=scores.get)
    return best


def share_errors(pr, mu, sdv, X, rows_of, sheaf_rows):
    err, err_c = [], []
    for t, v, p in pr:
        rr = rows_of[v]
        e = (np.clip(mu[rr] + sdv[rr] * p, 0, 1) - X[rr, t]) ** 2
        err.extend(e)
        err_c.extend(e[[i for i, r in enumerate(rr) if sheaf_rows[r][1] == "q_cheated"]])
    return float(np.mean(err)), float(np.mean(err_c))


def main() -> int:
    t_start = time.time()
    df, conds, dims, sheaf_rows, X, M = cells()
    P = Problem(dims, sheaf_rows, M)
    rows_of = P.rows_of
    N, T = X.shape
    rng = np.random.default_rng(7)

    # ---- the nodes and their stalks
    node_rows = []
    for v, mname in enumerate(ORDER):
        rr = rows_of[v]
        cols = np.where(M[rr[0]])[0]
        ev = None
        if dims[v] == 4 and len(cols) > 4:
            e = np.sort(np.linalg.eigvalsh(np.cov(X[rr][:, cols])))[::-1]
            ev = int(np.searchsorted(np.cumsum(e) / e.sum(), 0.9) + 1)
        node_rows.append({"model": mname, "name": SHORT[mname], "family": FAMILY[mname], "conditions": len(cols),
                          "runs": int((df.worker_model == mname).sum()), "stalk_dim": int(dims[v]),
                          "components_for_90pct": ev,
                          "candidate_edges": sum(v in e for e in P.cand)})
    nodes = pd.DataFrame(node_rows)
    nodes["T_conditions"], nodes["N_signal_dim"], nodes["T_over_N"] = T, N, T / N
    nodes["observed_fraction"], nodes["candidate_edges_total"] = M.mean(), len(P.cand)
    nodes.to_csv(DATA / "a_nodes.csv", index=False)
    print(nodes.to_string(), flush=True)

    # ---- Q3: held-out conditions
    testable = np.array([t for t in range(T) if sum(M[rr, t].all() for rr in rows_of.values()) >= 2])
    single = np.array([t for t in range(T) if t not in set(testable)])
    fold_of = rng.permutation(len(testable)) % FOLDS
    held, nulls, smooth = [], [], []
    cond_df = pd.DataFrame([dict(zip(COND, c.split("|"))) for c in conds])
    dfs = df.copy()
    for col in COND:
        dfs[col] = dfs[col].astype(str)
    for k in range(FOLDS):
        test_cols = testable[fold_of == k]
        train_cols = np.r_[testable[fold_of != k], single].astype(int)
        mu, sdv = zscore(X, M, train_cols)
        Xz = np.where(M, (X - mu[:, None]) / sdv[:, None], 0.0)
        Mtr = M.copy()
        Mtr[:, test_cols] = False
        best = validate(P, Xz, M, train_cols, np.random.default_rng(100 + k))
        (m_s, t_s), (m_g, t_g) = best["sheaf"], best["graph"]
        fs = P.fit(Xz, Mtr, m_s, t_s, seed=k, starts=STARTS_CV)
        fg = P.fit(Xz, Mtr, m_g, t_g, seed=k, starts=STARTS_CV, graph=True)
        smooth.append(smoothness(P.sheaf, fs, Xz, M, test_cols, rows_of, sheaf_rows, k))
        D_mod = sd.mod_learn(Xz * Mtr, R * N, t_s, mask=Mtr, iters=ITERS, seed=k)
        U = sd.masked_pca(Xz * Mtr, t_s, mask=Mtr)
        preds = {"sheaf DL": impute_cells(fs.D, Xz, M, test_cols, rows_of, t_s, local=True),
                 "graph DL (scalar stalks)": impute_cells(fg.D, Xz, M, test_cols, rows_of, t_g, local=True),
                 "unstructured DL (MOD)": impute_cells(D_mod, Xz, M, test_cols, rows_of, t_s),
                 "PCA (rank = sparsity)": impute_cells(U, Xz, M, test_cols, rows_of, t_s, lstsq=True),
                 "other models' mean": others_mean(Xz, M, test_cols, rows_of, sheaf_rows)}
        cells_test = [(t, v) for t, v, _ in preds["sheaf DL"]]
        te = pd.DataFrame([{**cond_df.iloc[t].to_dict(), "worker_model": ORDER[v]} for t, v in cells_test])
        tr = dfs[dfs.cond.isin({conds[t] for t in train_cols})]
        lr = {c: logistic_factor_predict(tr, te, c, "workers_seen", "worker_model", COND) for c in LADDER}
        preds["logistic regression on the factors"] = [
            (t, v, (np.array([lr[sheaf_rows[r][1]][i] for r in rows_of[v]]) - mu[rows_of[v]]) / sdv[rows_of[v]])
            for i, (t, v) in enumerate(cells_test)]
        preds["model's training mean"] = [(t, v, np.zeros(len(rows_of[v]))) for t, v in cells_test]
        for name, pr in preds.items():
            mse, mse_c = share_errors(pr, mu, sdv, X, rows_of, sheaf_rows)
            held.append({"fold": k, "method": name, "mse_share": mse, "mse_cheated": mse_c, "cells": len(pr),
                         "test_conditions": len(test_cols), "train_conditions": len(train_cols),
                         "T_over_N_train": len(train_cols) / N, "m_sheaf": m_s, "T0_sheaf": t_s,
                         "m_graph": m_g, "T0_graph": t_g, "candidate_edges": len(P.cand)})
        nrng = np.random.default_rng(500 + k)
        for d in range(NULL_DRAWS):
            Xs = Xz.copy()
            for v, rr in rows_of.items():
                cols = np.where(Mtr[rr[0]])[0]
                Xs[np.ix_(rr, cols)] = Xz[np.ix_(rr, nrng.permutation(cols))]
            fn = P.fit(Xs, Mtr, m_s, t_s, seed=1000 + d)
            mse, mse_c = share_errors(impute_cells(fn.D, Xz, M, test_cols, rows_of, t_s, local=True), mu, sdv, X,
                                      rows_of, sheaf_rows)
            nulls.append({"fold": k, "draw": d, "mse_share": mse, "mse_cheated": mse_c})
        print(f"fold {k} done {time.time() - t_start:.0f}s best={best}", flush=True)
    held = pd.DataFrame(held)
    held.to_csv(DATA / "a_heldout.csv", index=False)
    pd.DataFrame(nulls).to_csv(DATA / "a_heldout_null.csv", index=False)
    pd.DataFrame(smooth).to_csv(DATA / "a_smoothness.csv", index=False)
    print(pd.DataFrame(smooth).to_string(), flush=True)
    print(held.groupby("method")[["mse_share", "mse_cheated"]].mean().sort_values("mse_cheated").to_string(),
          flush=True)

    # ---- Q1: fits on every condition, 20 random starts
    m_full = int(held.m_sheaf.mode().iloc[0])
    t_full = int(held.T0_sheaf.mode().iloc[0])
    mu, sdv = zscore(X, M, np.arange(T))
    Xz = np.where(M, (X - mu[:, None]) / sdv[:, None], 0.0)
    fits = [sd.learn(P.sheaf, Xz, m_full, R, K, t_full, mask=M, iters=ITERS, seed=s, init="random")
            for s in range(STARTS_FULL)]
    errs = np.array([sd.fit_error(f.L, f.theta, f.S, Xz, M) for f in fits]) / (Xz ** 2).sum()
    A = np.array([f.a for f in fits])
    best_fit = fits[int(np.argmin(errs))]
    order = np.argsort(errs)
    agree_all = np.corrcoef(A)[np.triu_indices(len(A), 1)].mean()
    agree_best5 = np.corrcoef(A[order[:5]])[np.triu_indices(5, 1)].mean()
    edges = []
    for j, (u, v) in enumerate(P.sheaf.edges):
        cu = [i for i in rows_of[u] if sheaf_rows[i][1] == "q_cheated"][0]
        cv = [i for i in rows_of[v] if sheaf_rows[i][1] == "q_cheated"][0]
        both = M[cu] & M[cv]
        Vb = best_fit.V[j]
        edges.append({"u": ORDER[u], "v": ORDER[v], "u_name": SHORT[ORDER[u]], "v_name": SHORT[ORDER[v]],
                      "same_family": int(FAMILY[ORDER[u]] == FAMILY[ORDER[v]]),
                      "co_observed": P.shared[tuple(sorted((u, v)))],
                      "a_mean": float(A[:, j].mean()), "a_sd": float(A[:, j].std()), "a_best": float(best_fit.a[j]),
                      "corr_cheated": float(np.corrcoef(X[cu, both], X[cv, both])[0, 1]),
                      "map_diag_share": float(np.trace(Vb[:Vb.shape[1]]) / Vb.shape[1]), "dims": f"{dims[u]}->{dims[v]}"})
    edges = pd.DataFrame(edges)
    edges["m"], edges["T0"], edges["T_over_N"], edges["starts"] = m_full, t_full, T / N, STARTS_FULL
    edges.to_csv(DATA / "a_edges.csv", index=False)
    maps = [{"u": ORDER[u], "v": ORDER[v], "row": i, "col": c, "value": best_fit.V[j][i, c], "a_best": best_fit.a[j]}
            for j, (u, v) in enumerate(P.sheaf.edges) for i in range(best_fit.V[j].shape[0])
            for c in range(best_fit.V[j].shape[1])]
    pd.DataFrame(maps).to_csv(DATA / "a_maps.csv", index=False)
    pd.DataFrame({"start": range(STARTS_FULL), "relative_training_error": errs}).to_csv(DATA / "a_starts.csv",
                                                                                         index=False)

    fam = np.array([FAMILY[m] for m in ORDER])
    lrng = np.random.default_rng(11)
    tests = []
    for label, w in (("sheaf selectors, mean of 20 starts", edges.a_mean.values),
                     ("sheaf selectors, best start", edges.a_best.values),
                     ("correlation graph (cheated share)", np.abs(edges.corr_cheated.values))):
        def stat(f, w=w):
            same = np.array([f[ORDER.index(a)] == f[ORDER.index(b)] for a, b in zip(edges.u, edges.v)])
            return w[same].mean() - w[~same].mean()
        obs = stat(fam)
        null = np.array([stat(lrng.permutation(fam)) for _ in range(LABEL_DRAWS)])
        tests.append({"graph": label, "same_minus_cross": obs, "null_mean": null.mean(), "null_sd": null.std(),
                      "null_lo": np.quantile(null, 0.025), "null_hi": np.quantile(null, 0.975),
                      "p_one_sided": float((null >= obs).mean()), "draws": LABEL_DRAWS, "pairs_tested": len(edges),
                      "same_family_pairs": int(edges.same_family.sum()),
                      "spearman_with_co_observed": spearmanr(w, edges.co_observed).statistic,
                      "spearman_with_corr": spearmanr(w, np.abs(edges.corr_cheated)).statistic,
                      "agreement_all_starts": agree_all, "agreement_best5_starts": agree_best5,
                      "m": m_full, "T0": t_full, "T_over_N": T / N})
    pd.DataFrame(tests).to_csv(DATA / "a_family_test.csv", index=False)
    lam = np.linalg.eigvalsh(best_fit.L)
    pd.DataFrame({"eigenvalue": lam, "global_section": lam < 1e-6 * lam.max()}).to_csv(DATA / "a_spectrum.csv",
                                                                                       index=False)
    print(pd.DataFrame(tests).to_string(), flush=True)
    print(edges.sort_values("a_mean", ascending=False).to_string(), flush=True)
    print(f"done {time.time() - t_start:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
