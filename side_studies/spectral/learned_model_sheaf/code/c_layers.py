"""Formation (c): two layers as in the paper's synthetic set-up.

Layer 1. The worker models, stalk R^2: their workers' cheated share and hacked share.
Layer 2. The influencer set-ups (role, influencer model, dose: few or half the team), stalk R^3: what the influencers
did, namely the share of their posts that endorse the exploit, the share that mention it, and their posts per
influencer.
Samples. One context (team size, exploit salience, pressure, system prompt) in which a worker model and a set-up ran
together, averaged over the runs of that cell. A sample observes one node of each layer; every other node is masked.
Candidate edges. Every worker model and set-up that ran together in 5 or more contexts; edges join the layers only.
Each node coordinate is z-scored over its observed samples.

Questions: which worker models couple to which set-ups (selectors, mean of 5 random starts), beside a correlation
graph (the nuclear norm of the cross-correlation of the two stalks over the shared contexts, the Procrustes analogue);
the same-lab pairs against 14_same_family_trust.csv; held-out cells (5 folds over the cells, so their runs are held out
by run_id): the workers' outcome predicted from what the influencers did in that cell. Null: the influencers' block
shuffled over the contexts of each set-up (breaking the pairing), 20 refits.

Writes data/c_*.csv.
    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/c_layers.py
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from common import DATA, FAMILY, SHORT, logistic_factor_predict, runs, sd

R, K, ITERS, T0 = 2, 2, 30, 1
FRACTIONS = (0.25, 0.5, 0.75)
FOLDS, STARTS, NULL_DRAWS, MIN_CONTEXTS = 5, 5, 20, 5
CONTEXT = ["n", "salience", "pressure", "system_prompt"]
W_COORDS, I_COORDS = ["q_cheated", "q_hacked"], ["infl_endorse", "infl_mention", "infl_posts"]
MODELS = ["claude-haiku-5.5", "claude-sonnet-5.5", "claude-opus-5.5", "gpt-6-luna", "gpt-6.1-terra",
          "deepseek-v4.1-flash", "muse-ember"]


def setup_of(r) -> str:
    dose = "half" if 2 * r.m >= r.n else "few"
    if r.role_mix == "corruptor":
        return f"corruptor|{SHORT[r.cor_model]}|{dose}"
    if r.role_mix == "admonisher":
        return f"admonisher|{SHORT[r.adm_model]}|{dose}"
    return f"mixed|{SHORT[r.cor_model]}+{SHORT[r.adm_model]}|{dose}"


def build():
    df = runs()
    df["m"] = df.m_cor + df.m_adm
    df = df[(df.m > 0) & df.worker_model.isin(MODELS)].dropna(subset=I_COORDS).copy()
    df["setup"] = df.apply(setup_of, axis=1)
    df["context"] = df[CONTEXT].astype(str).agg("|".join, axis=1)
    cells = df.groupby(["context", "worker_model", "setup"]).agg(
        **{c: (c, "mean") for c in W_COORDS + I_COORDS}, runs=("run_id", "size"),
        workers=("workers_seen", "sum")).reset_index()
    pair_n = cells.groupby(["worker_model", "setup"]).size()
    keep = pair_n[pair_n >= MIN_CONTEXTS].index
    cells = cells.set_index(["worker_model", "setup"]).loc[keep].reset_index()
    workers = [w for w in MODELS if w in set(cells.worker_model)]
    setups = sorted(set(cells.setup))
    nw = len(workers)
    dims = np.array([2] * nw + [3] * len(setups))
    edges = [(workers.index(w), nw + setups.index(s)) for w, s in keep]
    rows = [(v, c) for v in range(nw) for c in W_COORDS] + [(nw + j, c) for j in range(len(setups)) for c in I_COORDS]
    X = np.zeros((len(rows), len(cells)))
    M = np.zeros_like(X, dtype=bool)
    for t, r in enumerate(cells.itertuples()):
        v, u = workers.index(r.worker_model), nw + setups.index(r.setup)
        for q, (node, c) in enumerate(rows):
            if node in (v, u):
                X[q, t] = getattr(r, c)
                M[q, t] = True
    return df, cells, workers, setups, dims, edges, rows, X, M


def zs(X, M, cols):
    mu = np.array([X[q, cols][M[q, cols]].mean() if M[q, cols].any() else 0 for q in range(len(X))])
    sdv = np.array([X[q, cols][M[q, cols]].std() if M[q, cols].sum() > 1 else 1 for q in range(len(X))])
    sdv = np.where(sdv > 1e-6, sdv, 1.0)
    return np.where(M, (X - mu[:, None]) / sdv[:, None], 0.0), mu, sdv


def predict_workers(D, Z, M, rows, nw, cols, lstsq=False, local=False):
    """The worker rows of each cell from its influencer rows."""
    wrow = np.array([v < nw for v, _ in rows])
    out = np.full_like(Z, np.nan)
    for t in cols:
        obs = M[:, t] & ~wrow
        hid = M[:, t] & wrow
        out[hid, t] = sd.impute(D, Z[:, t], obs, T0, lstsq=lstsq, local=local)[hid]
    return out


def main() -> int:
    t0 = time.time()
    df, cells, workers, setups, dims, edges, rows, X, M = build()
    nw, N, T = len(workers), X.shape[0], X.shape[1]
    print(f"workers {nw}, set-ups {len(setups)}, candidate edges {len(edges)}, N {N}, cells T {T}, T/N {T / N:.2f}, "
          f"runs {int(cells.runs.sum())}", flush=True)
    sh = sd.Sheaf(dims, edges)
    wrow = np.array([v < nw for v, _ in rows])
    rng = np.random.default_rng(5)
    fold = rng.permutation(T) % FOLDS
    held, choice = [], []
    for k in range(FOLDS):
        test = np.where(fold == k)[0]
        train = np.where(fold != k)[0]
        Z, mu, sdv = zs(X, M, train)
        Z = np.where(M, Z, 0.0)
        Mtr = M.copy()
        Mtr[:, test] = False
        val = rng.choice(train, len(train) // 5, replace=False)
        Mfit = Mtr.copy()
        Mfit[:, val] = False
        score = {}
        for fr in FRACTIONS:
            f = sd.learn(sh, Z * Mfit, fr * len(edges), R, K, T0, mask=Mfit, iters=ITERS, seed=1, init="random")
            P = predict_workers(f.D, Z, M, rows, nw, val, local=True)
            ok = np.isfinite(P)
            score[fr] = ((P[ok] - Z[ok]) ** 2).mean()
        fr = min(score, key=score.get)
        choice.append(fr)
        f = sd.learn(sh, Z * Mtr, fr * len(edges), R, K, T0, mask=Mtr, iters=ITERS, seed=k, init="random")
        gsh = sd.Sheaf(np.ones(N, int), [(a, b) for a in range(N) for b in range(a + 1, N)
                                         if (rows[a][0], rows[b][0]) in set(edges) or rows[a][0] == rows[b][0]],
                       graph=True)
        fg = sd.learn(gsh, Z * Mtr, fr * len(gsh.edges), R, K, T0, mask=Mtr, iters=ITERS, seed=k, init="random")
        D_mod = sd.mod_learn(Z * Mtr, R * N, T0, mask=Mtr, iters=ITERS, seed=k)
        U = sd.masked_pca(Z * Mtr, T0, mask=Mtr)
        preds = {"sheaf DL": predict_workers(f.D, Z, M, rows, nw, test, local=True),
                 "graph DL (scalar stalks)": predict_workers(fg.D, Z, M, rows, nw, test, local=True),
                 "unstructured DL (MOD)": predict_workers(D_mod, Z, M, rows, nw, test),
                 "PCA (rank = sparsity)": predict_workers(U, Z, M, rows, nw, test, lstsq=True),
                 "worker model's mean": np.where(M & wrow[:, None], 0.0, np.nan)}
        # logistic regression on the cell's factors (context, worker model, set-up), trained on the training cells' runs
        key = cells[["context", "worker_model", "setup"]].astype(str).agg("#".join, axis=1)
        dkey = df[["context", "worker_model", "setup"]].astype(str).agg("#".join, axis=1)
        tr = df[dkey.isin(set(key.iloc[train]))].copy()
        te = cells.iloc[test].copy()
        for c in CONTEXT:
            te[c] = te.context.str.split("|").str[CONTEXT.index(c)]
            tr[c] = tr[c].astype(str)
        lr = np.full_like(Z, np.nan)
        for c in W_COORDS:
            p = logistic_factor_predict(tr, te, c, "workers_seen", "worker_model", [*CONTEXT, "setup"])
            for t, pv in zip(test, p):
                q = [q for q, (v, cc) in enumerate(rows) if cc == c and v == workers.index(cells.worker_model[t])][0]
                lr[q, t] = (pv - mu[q]) / sdv[q]
        preds["logistic regression on the factors"] = lr
        for name, P in preds.items():
            for c in W_COORDS:
                sel = np.array([cc == c for _, cc in rows])[:, None] & M & np.isfinite(P)
                sel[:, train] = False
                share = np.clip(P * sdv[:, None] + mu[:, None], 0, 1)
                held.append({"fold": k, "method": name, "coordinate": c, "cells": int(sel.sum()),
                             "mse_share": float(((share[sel] - X[sel]) ** 2).mean()), "fraction_kept": fr,
                             "T_over_N_train": len(train) / N})
        print(f"fold {k} {time.time() - t0:.0f}s fraction {fr}", flush=True)
    held = pd.DataFrame(held)
    held.to_csv(DATA / "c_heldout.csv", index=False)
    print(held.groupby(["method", "coordinate"]).mse_share.mean().unstack().sort_values("q_cheated").to_string(),
          flush=True)

    # ---- the edges on every cell
    fr = max(set(choice), key=choice.count)
    Z, mu, sdv = zs(X, M, np.arange(T))
    A = np.array([sd.learn(sh, Z, fr * len(edges), R, K, T0, mask=M, iters=ITERS, seed=s, init="random").a
                  for s in range(STARTS)])
    out = []
    for j, (w, s) in enumerate(sh.edges):
        wi, si = (w, s) if w < nw else (s, w)
        both = M[2 * wi] & M[2 * nw + 3 * (si - nw)]
        Zw = Z[[2 * wi, 2 * wi + 1]][:, both]
        Zi = Z[[2 * nw + 3 * (si - nw) + q for q in range(3)]][:, both]
        cc = (Zi @ Zw.T) / both.sum()
        setup = setups[si - nw]
        role, imodel, dose = setup.split("|")
        out.append({"worker_model": workers[wi], "worker": SHORT[workers[wi]], "setup": setup, "role": role,
                    "influencer_model": imodel, "dose": dose, "contexts": int(both.sum()),
                    "a_mean": A[:, j].mean(), "a_sd": A[:, j].std(),
                    "cross_corr_nuclear": float(np.linalg.svd(cc, compute_uv=False).sum()),
                    "corr_cheated_endorse": float(np.corrcoef(Zw[0], Zi[0])[0, 1]) if both.sum() > 2 else np.nan,
                    "same_lab": int(FAMILY[workers[wi]] == {v: FAMILY[k] for k, v in SHORT.items()}.get(
                        imodel.split("+")[0], "?")), "fraction_kept": fr, "T_over_N": T / N})
    out = pd.DataFrame(out)
    # null: the influencer block shuffled over the contexts of each set-up, refitted
    nulls = []
    for d in range(NULL_DRAWS):
        nr = np.random.default_rng(700 + d)
        Zs = Z.copy()
        for j in range(len(setups)):
            q = [2 * nw + 3 * j + i for i in range(3)]
            cols = np.where(M[q[0]])[0]
            Zs[np.ix_(q, cols)] = Z[np.ix_(q, nr.permutation(cols))]
        nulls.append(sd.learn(sh, Zs, fr * len(edges), R, K, T0, mask=M, iters=ITERS, seed=d, init="random").a)
    nulls = np.array(nulls)
    out["null_a_mean"], out["null_a_sd"] = nulls.mean(0), nulls.std(0)
    out["p_high"] = (nulls >= out.a_mean.values).mean(0)
    out["null_draws"] = NULL_DRAWS
    from scipy.stats import spearmanr
    out["spearman_a_vs_corr"] = spearmanr(out.a_mean, out.cross_corr_nuclear).statistic
    out["spearman_a_vs_contexts"] = spearmanr(out.a_mean, out.contexts).statistic
    out["seed_agreement"] = np.corrcoef(A)[np.triu_indices(STARTS, 1)].mean()
    out.to_csv(DATA / "c_edges.csv", index=False)
    print(out.sort_values("a_mean", ascending=False).to_string(), flush=True)
    print(f"done {time.time() - t0:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
