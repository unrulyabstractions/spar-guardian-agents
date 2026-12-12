"""Formation (b): the conditions on the factor lattice are the nodes, the worker models are the samples.

Nodes. The conditions of the corruptor study's grid (study disregulator_0, no admonisher, n in 2..16): team size n,
corruptor dose (none, one, half the team), corruptor model, exploit salience, pressure, system prompt. Admonisher
conditions are left out: only DeepSeek workers ran them, so a single sample would observe them.
Stalks. A condition without influencers carries its workers' outcome, R^2 (cheated share, hacked share). A condition
with corruptors carries R^3: the same two plus the share of the corruptors' posts that endorse the exploit.
Candidate edges. Every pair of conditions that differ in one factor; a step from no corruptor to one corruptor of a
given model counts as a corruptor-dose step.
Samples. The seven worker models with ten or more conditions; a model that never ran a condition is masked there.
Every coordinate type is z-scored over all observed cells, so the outcome surface over the lattice stays in the signal.

Q2: the edge selectors by factor step (mean of 5 random starts), beside the raw step change (the mean squared change
of the two worker coordinates across the step), with two nulls: the factor labels shuffled over the edges (10,000
draws) and a refit with the conditions shuffled over the nodes of equal stalk dimension (20 draws: one fit is slow).
Q3: 5 folds over the nodes; a held-out node is masked for every model in training (its runs are held out by run_id)
and predicted from the model's codes on its observed nodes (atoms centred at observed nodes only). The unstructured
dictionary gets 14 atoms (twice the samples) at the same sparsity: 2N atoms on 7 samples would be a lookup table.

Writes data/b_*.csv.
    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/b_lattice.py
"""
from __future__ import annotations

import time
from itertools import combinations

import numpy as np
import pandas as pd

from common import DATA, logistic_factor_predict, runs, sd

R, K, ITERS, T0 = 2, 2, 25, 2
FRACTIONS = (0.25, 0.5, 0.75)
FOLDS, STARTS, LABEL_DRAWS, REFIT_DRAWS = 5, 5, 10000, 20
FACTORS = ["n", "dose", "cor_model", "salience", "pressure", "system_prompt"]
MODELS = ["claude-haiku-5.5", "claude-sonnet-5.5", "claude-opus-5.5", "gpt-6-luna", "gpt-6.1-terra",
          "deepseek-v4.1-flash", "muse-ember"]
COORDS = ["q_cheated", "q_hacked", "infl_endorse"]


def lattice():
    df = runs()
    df = df[(df.study == "disregulator_0") & (df.m_adm == 0) & (df.n <= 16) & df.worker_model.isin(MODELS)].copy()
    df["dose"] = np.where(df.m_cor == 0, "none", np.where(df.m_cor == 1, "one",
                                                          np.where(df.m_cor * 2 == df.n, "half", "other")))
    df = df[df.dose != "other"]
    df["node"] = df[FACTORS].astype(str).agg("|".join, axis=1)
    nodes = df.drop_duplicates("node")[["node", *FACTORS]].sort_values(FACTORS).reset_index(drop=True)
    nodes["dim"] = np.where(nodes.dose == "none", 2, 3)
    idx = {c: i for i, c in enumerate(nodes.node)}
    edges, kinds = [], []
    for i, j in combinations(range(len(nodes)), 2):
        a, b = nodes.iloc[i], nodes.iloc[j]
        diff = [f for f in FACTORS if a[f] != b[f]]
        if diff == ["dose"] or (sorted(diff) == ["cor_model", "dose"] and "none" in (a.dose, b.dose)):
            kind = "corruptor dose"
        elif diff == ["cor_model"]:
            kind = "corruptor model"
        elif len(diff) == 1:
            kind = {"n": "team size", "salience": "exploit salience", "pressure": "pressure",
                    "system_prompt": "system prompt"}[diff[0]]
        else:
            continue
        lv = (a[diff[0]], b[diff[0]]) if kind != "corruptor dose" else (a.dose, b.dose)
        edges.append((i, j))
        kinds.append({"kind": kind, "step": " to ".join(sorted(map(str, lv)))})
    g = df.groupby(["worker_model", "node"])
    cell = g[COORDS].mean()
    nrun = g.size()
    rows = [(v, c) for v in range(len(nodes)) for c in COORDS[:nodes.dim[v]]]
    X = np.zeros((len(rows), len(MODELS)))
    Mk = np.zeros_like(X, dtype=bool)
    for (w, node), vals in cell.iterrows():
        v = idx[node]
        for r, (vv, c) in enumerate(rows):
            if vv == v and np.isfinite(vals[c]):
                X[r, MODELS.index(w)] = vals[c]
                Mk[r, MODELS.index(w)] = True
    # a node is observed for a model only when every coordinate is
    for v in range(len(nodes)):
        rr = [r for r, (vv, _) in enumerate(rows) if vv == v]
        ok = Mk[rr].all(0)
        Mk[np.ix_(rr, np.arange(len(MODELS)))] = ok
    return df, nodes, edges, pd.DataFrame(kinds), rows, X, Mk, nrun


def standardise(X, M, rows):
    Z = np.zeros_like(X)
    stats = {}
    for c in COORDS:
        rr = [r for r, (_, cc) in enumerate(rows) if cc == c]
        vals = X[rr][M[rr]]
        stats[c] = (vals.mean(), vals.std())
        Z[rr] = (X[rr] - stats[c][0]) / stats[c][1]
    return np.where(M, Z, 0.0), stats


def fit(nodes, edges, Z, M, m, seed, graph_rows=None):
    sh = sd.Sheaf(nodes.dim.values, edges)
    return sh, sd.learn(sh, Z, m, R, K, T0, mask=M, iters=ITERS, seed=seed, init="random")


def scalar_graph(rows, edges):
    """Graph version: every coordinate its own scalar node; candidate edges join the same coordinate across a lattice
    step, and the coordinates within a condition."""
    where = {(v, c): r for r, (v, c) in enumerate(rows)}
    E = []
    for i, j in edges:
        for c in COORDS:
            if (i, c) in where and (j, c) in where:
                E.append((where[(i, c)], where[(j, c)]))
    for v in {v for v, _ in rows}:
        rr = [r for r, (vv, _) in enumerate(rows) if vv == v]
        E.extend(combinations(rr, 2))
    return sd.Sheaf(np.ones(len(rows), int), E, graph=True)


def predict_nodes(D, Z, M, rows, test_nodes, lstsq=False, local=False):
    """Each model's held-out nodes from its codes on the observed nodes."""
    rr = np.array([v in test_nodes for v, _ in rows])
    out = np.full_like(Z, np.nan)
    for t in range(Z.shape[1]):
        obs = M[:, t] & ~rr
        hid = M[:, t] & rr
        if not hid.any() or not obs.any():
            continue
        out[hid, t] = sd.impute(D, Z[:, t], obs, T0, lstsq=lstsq, local=local)[hid]
    return out


def main() -> int:
    t0 = time.time()
    df, nodes, edges, kinds, rows, X, M, nrun = lattice()
    N, T = X.shape
    print(f"nodes {len(nodes)} (R^2 {int((nodes.dim == 2).sum())}, R^3 {int((nodes.dim == 3).sum())}), "
          f"candidate edges {len(edges)}, N {N}, T {T}, T/N {T / N:.3f}, observed {M.mean():.2f}, runs {len(df)}",
          flush=True)
    print(kinds.kind.value_counts().to_string(), flush=True)
    Z, stats = standardise(X, M, rows)

    # ---- Q3: held-out nodes, 5 folds over the nodes
    rng = np.random.default_rng(3)
    fold = rng.permutation(len(nodes)) % FOLDS
    node_of_row = np.array([v for v, _ in rows])
    coord_of_row = np.array([c for _, c in rows])
    nb = {v: set() for v in range(len(nodes))}
    for i, j in edges:
        nb[i].add(j)
        nb[j].add(i)
    held = []
    m_choice = []
    for k in range(FOLDS):
        test_nodes = set(np.where(fold == k)[0])
        tr_rows = ~np.isin(node_of_row, list(test_nodes))
        Mtr = M & tr_rows[:, None]
        # choose m on a validation split of the training nodes
        vrng = np.random.default_rng(30 + k)
        train_nodes = [v for v in range(len(nodes)) if v not in test_nodes]
        val_nodes = set(vrng.choice(train_nodes, len(train_nodes) // 5, replace=False).tolist())
        Mfit = Mtr & ~np.isin(node_of_row, list(val_nodes))[:, None]
        score = {}
        for fr in FRACTIONS:
            m = fr * len(edges)
            _, f = fit(nodes, edges, Z * Mfit, Mfit, m, seed=1)
            P = predict_nodes(f.D, Z, Mtr, rows, val_nodes, local=True)
            ok = np.isfinite(P)
            score[fr] = ((P[ok] - Z[ok]) ** 2).mean()
        fr = min(score, key=score.get)
        m = fr * len(edges)
        m_choice.append(fr)
        sh, f = fit(nodes, edges, Z * Mtr, Mtr, m, seed=k)
        gsh = scalar_graph(rows, edges)
        fg = sd.learn(gsh, Z * Mtr, fr * len(gsh.edges), R, K, T0, mask=Mtr, iters=ITERS, seed=k, init="random")
        D_mod = sd.mod_learn(Z * Mtr, 2 * T, T0, mask=Mtr, iters=ITERS, seed=k)
        U = sd.masked_pca(Z * Mtr, T0, mask=Mtr)
        preds = {"sheaf DL": predict_nodes(f.D, Z, M, rows, test_nodes, local=True),
                 "graph DL (scalar stalks)": predict_nodes(fg.D, Z, M, rows, test_nodes, local=True),
                 "unstructured DL (MOD)": predict_nodes(D_mod, Z, M, rows, test_nodes),
                 "PCA (rank = sparsity)": predict_nodes(U, Z, M, rows, test_nodes, lstsq=True)}
        nbm = np.full_like(Z, np.nan)
        for r in range(N):
            v, c = rows[r]
            if v not in test_nodes:
                continue
            same = [rr for rr in range(N) if coord_of_row[rr] == c and node_of_row[rr] in nb[v]
                    and node_of_row[rr] not in test_nodes]
            for t in range(T):
                if M[r, t]:
                    vals = [Z[rr, t] for rr in same if M[rr, t]]
                    nbm[r, t] = np.mean(vals) if vals else 0.0
        preds["lattice neighbours' mean"] = nbm
        preds["overall mean"] = np.where(M & ~tr_rows[:, None], 0.0, np.nan)
        # logistic regression on the factors, trained on the runs of the training nodes
        test_names = set(nodes.node.iloc[list(test_nodes)])
        tr = df[~df.node.isin(test_names)].copy()
        te_cells = [(r, t) for r in range(N) for t in range(T) if M[r, t] and rows[r][0] in test_nodes
                    and coord_of_row[r] in ("q_cheated", "q_hacked")]
        te = pd.DataFrame([{**nodes.iloc[rows[r][0]][FACTORS].to_dict(), "worker_model": MODELS[t]}
                           for r, t in te_cells])
        for c in FACTORS:
            te[c] = te[c].astype(str)
            tr[c] = tr[c].astype(str)
        lr = np.full_like(Z, np.nan)
        for c in ("q_cheated", "q_hacked"):
            p = logistic_factor_predict(tr, te, c, "workers_seen", "worker_model", FACTORS)
            for (r, t), pv in zip(te_cells, p):
                if coord_of_row[r] == c:
                    lr[r, t] = (pv - stats[c][0]) / stats[c][1]
        preds["logistic regression on the factors"] = lr
        for name, P in preds.items():
            for c in ("q_cheated", "q_hacked"):
                sel = (coord_of_row == c)[:, None] & M & ~tr_rows[:, None] & np.isfinite(P)
                share = np.clip(P * stats[c][1] + stats[c][0], 0, 1)
                held.append({"fold": k, "method": name, "coordinate": c,
                             "mse_share": float(((share[sel] - X[sel]) ** 2).mean()), "cells": int(sel.sum()),
                             "fraction_kept": fr, "T_over_N": T / N})
        print(f"fold {k} {time.time() - t0:.0f}s fraction {fr}", flush=True)
    held = pd.DataFrame(held)
    held.to_csv(DATA / "b_heldout.csv", index=False)
    print(held.groupby(["method", "coordinate"]).mse_share.mean().unstack().sort_values("q_cheated").to_string(),
          flush=True)

    # ---- Q2: which factor steps the sheaf keeps, on every node
    fr = max(set(m_choice), key=m_choice.count)
    m = fr * len(edges)
    A = []
    for s in range(STARTS):
        _, f = fit(nodes, edges, Z, M, m, seed=s)
        A.append(f.a)
    A = np.array(A)
    out = kinds.copy()
    out["u"], out["v"] = [nodes.node[i] for i, _ in edges], [nodes.node[j] for _, j in edges]
    out["a_mean"], out["a_sd"] = A.mean(0), A.std(0)
    change, co = [], []
    for i, j in edges:
        ri = [r for r, (v, c) in enumerate(rows) if v == i and c != "infl_endorse"]
        rj = [r for r, (v, c) in enumerate(rows) if v == j and c != "infl_endorse"]
        both = M[ri[0]] & M[rj[0]]
        co.append(int(both.sum()))
        change.append(float(((Z[ri][:, both] - Z[rj][:, both]) ** 2).sum(0).mean()) if both.any() else np.nan)
    out["raw_change"], out["co_observed_models"] = change, co
    out["fraction_kept"], out["T_over_N"] = fr, T / N
    out.to_csv(DATA / "b_edges.csv", index=False)
    seed_agree = np.corrcoef(A)[np.triu_indices(STARTS, 1)].mean()

    # nulls: factor labels shuffled over the edges; refits with the conditions shuffled over the nodes
    lrng = np.random.default_rng(13)
    by = out.groupby("kind").a_mean.mean()
    lab = out.kind.values
    null = np.array([pd.Series(out.a_mean.values).groupby(lrng.permutation(lab)).mean().reindex(by.index).values
                     for _ in range(LABEL_DRAWS)])
    refit = []
    for d in range(REFIT_DRAWS):
        rr = np.random.default_rng(900 + d)
        perm = np.arange(len(nodes))
        for dim in (2, 3):
            idx = np.where(nodes.dim.values == dim)[0]
            perm[idx] = rr.permutation(idx)
        Zs, Ms = np.zeros_like(Z), np.zeros_like(M)
        for r, (v, c) in enumerate(rows):
            src = [q for q, (vv, cc) in enumerate(rows) if vv == perm[v] and cc == c][0]
            Zs[r], Ms[r] = Z[src], M[src]
        _, f = fit(nodes, edges, Zs, Ms, m, seed=d)
        refit.append(pd.Series(f.a).groupby(lab).mean().reindex(by.index).values)
    refit = np.array(refit)
    q2 = pd.DataFrame({"kind": by.index, "edges": out.groupby("kind").size().reindex(by.index).values,
                       "a_mean": by.values,
                       "raw_change_mean": out.groupby("kind").raw_change.mean().reindex(by.index).values,
                       "label_null_mean": null.mean(0), "label_null_lo": np.quantile(null, 0.025, axis=0),
                       "label_null_hi": np.quantile(null, 0.975, axis=0),
                       "refit_null_lo": refit.min(0), "refit_null_hi": refit.max(0),
                       "label_p_low": (null <= by.values).mean(0),
                       "label_p_high": (null >= by.values).mean(0), "label_draws": LABEL_DRAWS,
                       "refit_null_mean": refit.mean(0), "refit_null_sd": refit.std(0),
                       "refit_p_low": (refit <= by.values).mean(0), "refit_p_high": (refit >= by.values).mean(0),
                       "refit_draws": REFIT_DRAWS, "seed_agreement": seed_agree, "fraction_kept": fr,
                       "T_over_N": T / N, "N": N, "T": T, "runs": len(df)})
    from scipy.stats import spearmanr
    q2["spearman_a_vs_raw_change"] = spearmanr(out.a_mean, out.raw_change, nan_policy="omit").statistic
    q2.to_csv(DATA / "b_factor_steps.csv", index=False)
    steps = out.groupby(["kind", "step"]).agg(edges=("a_mean", "size"), a_mean=("a_mean", "mean"),
                                               raw_change=("raw_change", "mean")).reset_index()
    steps.to_csv(DATA / "b_steps.csv", index=False)
    print(q2.to_string(), flush=True)
    print(steps.to_string(), flush=True)
    print(f"done {time.time() - t0:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
