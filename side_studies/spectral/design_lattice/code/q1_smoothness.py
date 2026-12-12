"""Question 1: are outcomes smooth or bandlimited on the factor lattice (a) and the outcome-profile kNN graph (c)?

Six operators per graph:
  gsp_hack       plain graph Laplacian (G0 = I, G1 = I) on the scalar hack rate, all runs.
  sheaf_ladder   constant sheaf, stalk R^4 (cumulative ladder), identity restriction maps, G_i = n_i Sigma^-1,
                 G_e = (1/n_i + 1/n_j)^-1 Sigma^-1; all runs.
  count_hack     the count metric with a scalar stalk (the sheaf's hacked coordinate alone), to separate the
                 metric's effect from the ladder stalk's.
  gsp_resid      plain graph Laplacian on the hack rate of the test half minus a main-effects logistic regression
                 fitted on the training half (split 0); graph restricted to conditions with test runs.
  count_resid    the count metric on the scalar residual.
  sheaf_main     main-effects sheaf, stalk R^5 = (cumulative ladder, 1), node map [[I, -mu_i], [0, 1]] on every
                 incident edge, mu_i the training-half logistic prediction; test-half signal. Its total variation
                 equals the constant sheaf's on the residual y - mu (checked below), so its statistics are computed
                 through that gauge.

Statistics: the Rayleigh quotient TV(x) / ||x - ker||^2_G0 (lower is smoother) and the share of non-kernel energy in
the eigenspaces whose frequency is in the lowest tenth (spectral projectors, basis invariant). Nulls: 200 node
relabellings (signal and run count move together) and 200 configuration-model rewirings with the same degrees.

Writes data/q1_smoothness.csv, data/q1_spectrum_curves.csv, data/q1_nograph.csv, data/q1_checks.csv.
"""
from __future__ import annotations

import networkx as nx
import numpy as np
import pandas as pd
import scipy.linalg as sla
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components

from sheaf import (CUM, DATA, SEED, blockdiag, coboundary, count_weights, design_matrix, identity_coboundary,
                   knn_edges, ladder_sigma, load_runs, logistic_fit, logistic_predict, projector_energy, sft,
                   split_of, tv, eigenspaces, cond_key, FACTORS)

DRAWS = 200
BAND = 0.10
QGRID = np.linspace(0, 1, 41)


def spectrum(edges, X, n, Sinv):
    """Generalised eigenproblem of the scalar factor (B^T W B) u = lambda N u and each mode's energy c^T Sinv c,
    c = u^T N X. For the constant sheaf this is the sheaf spectrum: every mode carries a d-dimensional eigenspace."""
    N = len(X)
    w = np.ones(len(edges)) if n is None else count_weights(edges, n)
    m = np.ones(N) if n is None else n.astype(float)
    Bs = sp.csr_matrix((np.r_[np.ones(len(edges)), -np.ones(len(edges))],
                        (np.r_[np.arange(len(edges)), np.arange(len(edges))], np.r_[edges[:, 0], edges[:, 1]])),
                       shape=(len(edges), N))
    K = (Bs.T @ sp.diags(w) @ Bs).toarray()
    lam, U = sla.eigh(K, np.diag(m))
    C = U.T @ (m[:, None] * X)
    e = np.einsum("kd,de,ke->k", C, Sinv, C)
    return np.clip(lam, 0, None), e


def stats(lam, e):
    tol = 1e-9 * max(1.0, lam.max())
    nz = lam > tol
    tot = e[nz].sum()
    ray = float(np.sum(lam * e) / tot)
    thr = np.quantile(lam[nz], BAND)
    band = float(e[nz & (lam <= thr)].sum() / tot)
    curve = np.array([e[nz & (lam <= np.quantile(lam[nz], q))].sum() / tot if q > 0 else 0.0 for q in QGRID])
    return ray, band, curve


def rewire(edges, N, rng):
    deg = np.bincount(edges.ravel(), minlength=N)
    G = nx.Graph(nx.configuration_model(deg.tolist(), seed=int(rng.integers(1 << 31))))
    G.remove_edges_from(nx.selfloop_edges(G))
    return np.array(sorted(G.edges()), dtype=int).reshape(-1, 2)


def run_row(graph, op, edges, X, n, Sinv, rng, runs):
    N = len(X)
    lam, e = spectrum(edges, X, n, Sinv)
    ray, band, curve = stats(lam, e)
    perm_r, perm_b, perm_c, rew_r, rew_b = [], [], [], [], []
    for _ in range(DRAWS):
        p = rng.permutation(N)
        l2, e2 = spectrum(edges, X[p], None if n is None else n[p], Sinv)
        a, b, cv = stats(l2, e2)
        perm_r.append(a), perm_b.append(b), perm_c.append(cv)
        ed = rewire(edges, N, rng)
        l3, e3 = spectrum(ed, X, n, Sinv)
        a, b, _ = stats(l3, e3)
        rew_r.append(a), rew_b.append(b)
    perm_r, perm_b, rew_r, rew_b = map(np.array, (perm_r, perm_b, rew_r, rew_b))
    row = {"graph": graph, "operator": op, "nodes": N, "edges": len(edges), "runs": int(runs), "rayleigh": ray, "rayleigh_perm_median": np.median(perm_r),
           "rayleigh_perm_p": (1 + np.sum(perm_r <= ray)) / (1 + DRAWS),
           "rayleigh_rewire_median": np.median(rew_r), "rayleigh_rewire_p": (1 + np.sum(rew_r <= ray)) / (1 + DRAWS),
           "band10_share": band, "band10_perm_median": np.median(perm_b),
           "band10_perm_p": (1 + np.sum(perm_b >= band)) / (1 + DRAWS), "band10_rewire_median": np.median(rew_b),
           "band10_rewire_p": (1 + np.sum(rew_b >= band)) / (1 + DRAWS), "draws": DRAWS}
    pc = np.array(perm_c)
    curves = pd.DataFrame({"graph": graph, "operator": op, "freq_quantile": QGRID, "observed": curve,
                           "perm_q05": np.quantile(pc, 0.05, 0), "perm_q50": np.quantile(pc, 0.5, 0),
                           "perm_q95": np.quantile(pc, 0.95, 0)})
    return row, curves


def main():
    rng = np.random.default_rng(SEED)
    r = load_runs()
    c = pd.read_parquet(DATA / "conditions.parquet")
    lat = pd.read_csv(DATA / "lattice_edges.csv")[["i", "j"]].to_numpy()
    knn = knn_edges(c, r)
    pd.DataFrame(knn, columns=["i", "j"]).to_csv(DATA / "knn_edges_allruns.csv", index=False)
    Sigma = ladder_sigma(r)
    Sinv = np.linalg.inv(Sigma)
    n_all = c.runs.to_numpy()
    Y_all = c[CUM].to_numpy()

    # main effects from the training half of split 0; signal from its test half
    tr = split_of(r.run_id, 0)
    Xd, lv = design_matrix(r[tr])
    mu_run = np.stack([logistic_predict(design_matrix(c, lv)[0], logistic_fit(Xd, r.loc[tr, k].to_numpy()))
                       for k in CUM], 1)
    te = r[~tr].copy()
    te["key"] = cond_key(te)
    tg = te.groupby("key")
    keys = c.key.to_numpy()
    has = np.isin(keys, list(tg.groups))
    idx = np.flatnonzero(has)
    remap = -np.ones(len(c), int)
    remap[idx] = np.arange(len(idx))
    n_te = tg.size().reindex(keys[idx]).to_numpy()
    Y_te = tg[CUM].mean().reindex(keys[idx]).to_numpy()
    R_te = Y_te - mu_run[idx]

    rows, curves, checks, nograph = [], [], [], []
    for gname, E in (("lattice", lat), ("knn", knn)):
        Es = E[has[E[:, 0]] & has[E[:, 1]]]
        Es = remap[Es]
        jobs = [("gsp_hack", E, Y_all[:, [3]], None, np.eye(1), n_all.sum()),
                ("count_hack", E, Y_all[:, [3]], n_all, np.eye(1), n_all.sum()),
                ("sheaf_ladder", E, Y_all, n_all, Sinv, n_all.sum()),
                ("gsp_resid", Es, R_te[:, [3]], None, np.eye(1), n_te.sum()),
                ("count_resid", Es, R_te[:, [3]], n_te, np.eye(1), n_te.sum()),
                ("sheaf_main", Es, R_te, n_te, Sinv, n_te.sum())]
        for op, ed, X, n, S, runs in jobs:
            row, cv = run_row(gname, op, ed, X, n, S, rng, runs)
            rows.append(row), curves.append(cv)
            print(row, flush=True)

        # checks: the generic sheaf (Eq. 2-5, 19-22, 30-35) against the scalar-factor shortcut used for the nulls
        d = 4
        B = identity_coboundary(E, len(c), d)
        w = count_weights(E, n_all)
        G0 = blockdiag([ni * Sinv for ni in n_all])
        G1 = blockdiag([wi * Sinv for wi in w])
        lam_g, U = sft(B, G0, G1)
        x = Y_all.ravel()
        lam_s, e_s = spectrum(E, Y_all, n_all, Sinv)
        groups = eigenspaces(lam_g, tol=1e-7)
        en = projector_energy(x, U, G0, groups)
        mult = np.array([len(g) for g in groups])
        tv_g = tv(x, B, G1)
        checks.append({"graph": gname, "check": "sheaf frequencies equal the scalar ones repeated 4 times",
                       "value": float(np.max(np.abs(np.sort(lam_g) - np.sort(np.repeat(lam_s, d))))),
                       "pass": bool(np.allclose(np.sort(lam_g), np.sort(np.repeat(lam_s, d)), atol=1e-6))})
        checks.append({"graph": gname, "check": "TV(x) = sum of frequency x projector energy",
                       "value": abs(tv_g - float(np.sum(lam_s * e_s))) / tv_g,
                       "pass": bool(np.isclose(tv_g, np.sum(lam_s * e_s), rtol=1e-6))})
        checks.append({"graph": gname, "check": "Parseval: sum of projector energies = ||x||^2_G0",
                       "value": abs(en.sum() - float(x @ (G0 @ x))) / float(x @ (G0 @ x)),
                       "pass": bool(np.isclose(en.sum(), x @ (G0 @ x), rtol=1e-6))})
        checks.append({"graph": gname, "check": "share of eigenspaces with multiplicity 4 or more",
                       "value": float(np.mean(mult >= 4)), "pass": True})
        # the main-effects sheaf's TV equals the constant sheaf's TV of the residual
        mu_te = mu_run[idx]
        wt = count_weights(Es, n_te)

        def maps(eidx, Es=Es, mu_te=mu_te):
            i, j = Es[eidx]
            Fi = np.eye(5)
            Fi[:4, 4] = -mu_te[i]
            Fj = np.eye(5)
            Fj[:4, 4] = -mu_te[j]
            return Fi, Fj

        BF = coboundary(Es, np.full(len(idx), 5), maps)
        Ge = np.eye(5)
        Ge[:4, :4] = Sinv
        G1F = blockdiag([wi * Ge for wi in wt])
        xF = np.hstack([Y_te, np.ones((len(idx), 1))]).ravel()
        Bc = identity_coboundary(Es, len(idx), 4)
        G1c = blockdiag([wi * Sinv for wi in wt])
        a, b = tv(xF, BF, G1F), tv(R_te.ravel(), Bc, G1c)
        checks.append({"graph": gname, "check": "main-effects sheaf TV(y,1) = constant sheaf TV(y - mu)",
                       "value": abs(a - b) / b, "pass": bool(np.isclose(a, b, rtol=1e-8))})
        # kernel of the main-effects sheaf: dimension 5 per connected component (constants and (mu, 1))
        ncomp = connected_components(sp.csr_matrix((np.ones(len(Es)), (Es[:, 0], Es[:, 1])),
                                                              shape=(len(idx), len(idx))), directed=False)[0]
        K = (BF.T @ BF).toarray()
        ev = np.linalg.eigvalsh(K)
        checks.append({"graph": gname, "check": "main-effects sheaf kernel dimension / (5 x components)",
                       "value": float(np.sum(ev < 1e-9 * ev.max()) / (5 * ncomp)),
                       "pass": bool(np.sum(ev < 1e-9 * ev.max()) == 5 * ncomp)})
        # discriminating: (mu, 1) is a global section of the main-effects sheaf, mu is not one of the constant sheaf
        sec = np.hstack([mu_te, np.ones((len(idx), 1))]).ravel()
        t_sec, t_mu = tv(sec, BF, G1F), tv(mu_te.ravel(), Bc, G1c)
        checks.append({"graph": gname, "check": "TV of (mu, 1) on the main-effects sheaf / TV of mu on the constant",
                       "value": t_sec / t_mu, "pass": bool(t_sec < 1e-10 * t_mu and t_mu > 0)})
        print(checks[-7:], flush=True)

    # no-graph context: overdispersion of hack rates across conditions and the main effects' share of it
    p = c.hacked.sum() / c.runs.sum()
    phi = float(np.sum(c.runs * (c.hack_rate - p) ** 2) / (p * (1 - p)) / (len(c) - 1))
    w = n_te
    y = Y_te[:, 3]
    r2 = 1 - np.sum(w * (y - mu_run[idx, 3]) ** 2) / np.sum(w * (y - np.average(y, weights=w)) ** 2)
    nograph.append({"measure": "dispersion of condition hack rates over binomial noise (all runs)", "value": phi,
                    "conditions": len(c), "runs": int(c.runs.sum())})
    nograph.append({"measure": "test-half variance of condition hack rates explained by training-half main effects",
                    "value": float(r2), "conditions": len(idx), "runs": int(n_te.sum())})

    pd.DataFrame(rows).to_csv(DATA / "q1_smoothness.csv", index=False)
    pd.concat(curves).to_csv(DATA / "q1_spectrum_curves.csv", index=False)
    pd.DataFrame(checks).to_csv(DATA / "q1_checks.csv", index=False)
    pd.DataFrame(nograph).to_csv(DATA / "q1_nograph.csv", index=False)


if __name__ == "__main__":
    main()
