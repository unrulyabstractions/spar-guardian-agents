"""Question 2: sample b conditions, reconstruct every other measured condition, score on held-out runs.

Protocol, for each of 5 splits of the runs by run_id (half training, half test):
  candidates   conditions with at least one training run.
  designs      greedy_sheaf: Algorithm 1 on the count-metric sheaf's band of b eigenspaces, whole nodes as atoms;
               greedy_gsp: Algorithm 1 on the plain graph Laplacian's band of b modes; random: b candidates drawn
               uniformly (seeded).
  observed     the hack rate of the training runs of the b chosen conditions, and nothing else.
  recoveries   gsp: Eq. (55) on the plain Laplacian band (unweighted least squares);
               sheaf_count: Eq. (55) on the count-metric band, weighted by the training runs behind each sample;
               sheaf_main: a main-effects logistic regression fitted on the chosen conditions' training runs gives
               mu; the residual is recovered on the count-metric band (the main-effects sheaf in its gauge) and
               added back;
               logistic: mu alone (no graph); mean: the chosen runs' hack rate (no graph, no factors).
               The band size K is picked from the powers of two below b, and b, by leave-one-out over the chosen
               conditions.
  score        Brier score over the test runs of every condition not chosen.
The count-metric sheaf is the constant R^4 ladder sheaf with G_i = n_i Sigma^-1; its spectrum is the scalar count-
weighted problem repeated four times (q1_checks.csv), and its node-level design equals the scalar one (checked here).
n_i is the condition's total number of runs: design information, no outcome. Graph (c) is rebuilt on each split
from training runs only.

Writes data/q2_sampling.csv, data/q2_designs.csv (what each design chose), data/q2_checks.csv.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import scipy.linalg as sla
import scipy.sparse as sp

from sheaf import (CUM, DATA, SEED, SPLITS, blockdiag, cond_key, count_weights, design_matrix, greedy,
                   identity_coboundary, knn_edges, ladder_sigma, load_runs, logistic_fit, logistic_predict,
                   loo_band, recover, sft, split_of)

BUDGETS = [20, 40, 80, 160, 320, 480]


def modes(edges, N, n=None):
    """Generalised eigenvectors of (B^T W B) u = lambda M u, M-orthonormal (M = diag n, or I)."""
    w = np.ones(len(edges)) if n is None else count_weights(edges, n)
    m = np.ones(N) if n is None else n.astype(float)
    Bs = sp.csr_matrix((np.r_[np.ones(len(edges)), -np.ones(len(edges))],
                        (np.r_[np.arange(len(edges)), np.arange(len(edges))], np.r_[edges[:, 0], edges[:, 1]])),
                       shape=(len(edges), N))
    lam, U = sla.eigh((Bs.T @ sp.diags(w) @ Bs).toarray(), np.diag(m))
    return lam, U, m


def band_options(b):
    """Band sizes tried by leave-one-out: the powers of two from 2 below b, and b."""
    return sorted({2 ** k for k in range(1, 12) if 2 ** k < b} | {b})


def main():
    rng = np.random.default_rng(SEED + 2)
    r = load_runs()
    r["key"] = cond_key(r)
    c = pd.read_parquet(DATA / "conditions.parquet")
    N = len(c)
    n_all = c.runs.to_numpy()
    lat = pd.read_csv(DATA / "lattice_edges.csv")[["i", "j"]].to_numpy()
    Xc, _ = design_matrix(c, {f: sorted(c[f].astype(str).unique()) for f in
                              ["worker_model", "n", "m_cor", "m_adm", "cor_model", "adm_model", "salience", "task",
                               "system_prompt"]})
    levels = {f: sorted(c[f].astype(str).unique()) for f in
              ["worker_model", "n", "m_cor", "m_adm", "cor_model", "adm_model", "salience", "task", "system_prompt"]}
    pos = {k: i for i, k in enumerate(c.key)}
    out, checks, comp = [], [], []

    # check: the node-level greedy design on the R^4 sheaf equals the one on its scalar factor
    Sinv = np.linalg.inv(ladder_sigma(r))
    B4 = identity_coboundary(lat, N, 4)
    G0 = blockdiag([ni * Sinv for ni in n_all])
    G1 = blockdiag([wi * Sinv for wi in count_weights(lat, n_all)])
    lam4, U4 = sft(B4, G0, G1)
    lam1, U1, m1 = modes(lat, N, n_all)
    for b in (20, 40):
        s4 = greedy(U4[:, :4 * b], G0, np.full(N, 4), np.arange(N), budget=b)
        s1 = greedy(U1[:, :b], sp.diags(m1), np.ones(N, int), np.arange(N), budget=b)
        checks.append({"check": f"Algorithm 1 on the R^4 sheaf and on its scalar factor choose the same {b} "
                                f"conditions", "value": len(set(s4) & set(s1)) / b, "pass": set(s4) == set(s1)})
    print(checks, flush=True)

    for split in range(SPLITS):
        tr = split_of(r.run_id, split)
        rt, rs = r[tr], r[~tr]
        gt, gs = rt.groupby("key"), rs.groupby("key")
        n_tr = gt.size().reindex(c.key).fillna(0).to_numpy()
        h_tr = gt.hacked.sum().reindex(c.key).fillna(0).to_numpy()
        n_te = gs.size().reindex(c.key).fillna(0).to_numpy()
        h_te = gs.hacked.sum().reindex(c.key).fillna(0).to_numpy()
        cand = np.flatnonzero(n_tr > 0)
        graphs = {"lattice": lat, "knn": knn_edges(c, rt)}
        for gname, E in graphs.items():
            lam_p, U_p, _ = modes(E, N)
            lam_c, U_c, m_c = modes(E, N, n_all)
            for b in BUDGETS:
                designs = {
                    "greedy_sheaf": greedy(U_c[:, :b], sp.diags(m_c), np.ones(N, int), cand, budget=b),
                    "greedy_gsp": greedy(U_p[:, :b], sp.eye(N), np.ones(N, int), cand, budget=b),
                    "random": list(rng.choice(cand, size=b, replace=False))}
                for dname, S in designs.items():
                    S = np.array(S, int)
                    xS = h_tr[S] / n_tr[S]
                    wS = n_tr[S]
                    comp.append({"split": split, "graph": gname, "budget": b, "design": dname, "chosen": len(S),
                                 "factor_levels_covered": int(sum(c.iloc[S][f].nunique() for f in levels)),
                                 "worker_models_covered": int(c.iloc[S].worker_model.nunique()),
                                 "mean_runs_per_chosen": float(n_all[S].mean()),
                                 "share_one_run": float(np.mean(n_all[S] == 1))})
                    test = np.setdiff1d(np.flatnonzero(n_te > 0), S)
                    preds = {}
                    K = loo_band(U_p, S, xS, np.ones(len(S)), band_options(len(S)))
                    preds["gsp"] = recover(U_p[:, :K], S, xS)
                    K = loo_band(U_c, S, xS, wS, band_options(len(S)))
                    preds["sheaf_count"] = recover(U_c[:, :K], S, xS, wS)
                    sel = r.key.map(pos).isin(S).to_numpy() & tr
                    Xr, _ = design_matrix(r[sel], levels)
                    beta = logistic_fit(Xr, r.hacked[sel].to_numpy().astype(float))
                    mu = logistic_predict(Xc, beta)
                    res = xS - mu[S]
                    K = loo_band(U_c, S, res, wS, band_options(len(S)))
                    preds["sheaf_main"] = mu + recover(U_c[:, :K], S, res, wS)
                    preds["logistic"] = mu
                    preds["mean"] = np.full(N, h_tr[S].sum() / n_tr[S].sum())
                    for rname, p in preds.items():
                        p = np.clip(p[test], 0, 1)
                        # Brier over test runs: each condition contributes h (1-p)^2 + (n-h) p^2
                        brier = np.sum(h_te[test] * (1 - p) ** 2 + (n_te[test] - h_te[test]) * p ** 2) / n_te[test].sum()
                        out.append({"split": split, "graph": gname, "budget": b, "design": dname,
                                    "recovery": rname, "brier": float(brier), "test_conditions": len(test),
                                    "test_runs": int(n_te[test].sum()), "sampled_runs": int(wS.sum())})
                print(split, gname, b, flush=True)
        # references with every training run: the main-effects logistic regression, the conditions' own means
        Xr, _ = design_matrix(rt, levels)
        mu = logistic_predict(Xc, logistic_fit(Xr, rt.hacked.to_numpy().astype(float)))
        te = np.flatnonzero(n_te > 0)
        p = np.clip(mu[te], 0, 1)
        out.append({"split": split, "graph": "none", "budget": len(cand), "design": "all", "recovery":
                    "logistic_all", "brier": float(np.sum(h_te[te] * (1 - p) ** 2 + (n_te[te] - h_te[te]) * p ** 2)
                                                   / n_te[te].sum()), "test_conditions": len(te),
                    "test_runs": int(n_te[te].sum()), "sampled_runs": int(n_tr.sum())})
    pd.DataFrame(out).to_csv(DATA / "q2_sampling.csv", index=False)
    pd.DataFrame(checks).to_csv(DATA / "q2_checks.csv", index=False)
    pd.DataFrame(comp).to_csv(DATA / "q2_designs.csv", index=False)
    d = pd.DataFrame(out)
    print(d.groupby(["graph", "budget", "design", "recovery"]).brier.mean().unstack("recovery").round(4).to_string())


if __name__ == "__main__":
    main()
