"""Checker's assertions on design_lattice's own operators (arXiv 2608.01318 definitions).

For each sheaf the team used, built with the team's own code (sheaf.py, q1b_bipartite.py):
  ladder sheaf on the factor lattice and on the kNN graph (R^4 stalks, identity maps, G_i = n_i Sigma^-1,
  G_e = w_e Sigma^-1); main-effects sheaf on both graphs (R^5, maps [[I, -mu_i], [0, 1]]); separable sheaf on the
  bipartite graph (q = 2). The report never states G0 for the last two; we use the metric under which the team's own
  statistics are computed: G_i = n_i F_i^T diag(Sigma^-1, 1) F_i for the main-effects sheaf (the gauge the team uses),
  and G_i = n_i diag(Sigma^-1, 1) (workers), n_i diag(I_q, 1) (set-ups) for the separable sheaf.

Asserted, each recorded in data/check_math.csv:
  1. L = G0^-1 B^T G1 B is G0-self-adjoint (G0 L symmetric) and positive semidefinite.
  2. TV(x) = ||Bx||^2_G1 (team's tv) equals <x, L x>_G0 for the real signal and for random signals.
  3. Scalar stalks, identity maps, G0 = I, G1 = diag(w): L equals the weighted graph Laplacian (networkx), and the
     team's scalar shortcuts (q2 modes, q4 operator) equal G0^-1 B^T G1 B with the count metric.
  4. Kernel dimension: ladder sheaf 4 per component; main-effects sheaf 5 per component; separable sheaf q per
     component for the observed pairings and q + 1 for a separable signal.
  5. The Fourier basis from the team's sft is G0-orthonormal and L U = U Lambda; Parseval and the TV identity hold
     with projectors on distinct frequencies.
  6. Algorithm 1: a literal reference implementation (scalar atoms, C+ by matrix rank, arg max eta of Eq. 61 on
     G0^(1/2) V) chooses the same atoms as the team's greedy; every pick raises rank(Psi_S V) by one (by the stalk's
     new rank for whole-node atoms); at full rank Eq. (55) recovers a bandlimited signal exactly; fewer than b samples
     never reach rank b (Cor. VI.2).
  7. The polynomial filter as the team applies it (sum a_q (L/s)^q x) equals sum_k h(mu_k) P_k x.
  8. The main-effects sheaf's Rayleigh quotient computed directly equals the team's gauge shortcut (q1 sheaf_main).

    uv run --with scipy --with networkx python tmp/spectral/design_lattice/code/check_math.py
"""
from __future__ import annotations

import networkx as nx
import numpy as np
import pandas as pd
import scipy.linalg as sla
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components

import q1_smoothness as Q1
import q1b_bipartite as QB
import q2_sampling as Q2
import q4_filter as Q4
from sheaf import (CUM, DATA, SEED, blockdiag, coboundary, cond_key, count_weights, design_matrix, eigenspaces,
                   greedy, identity_coboundary, knn_edges, ladder_sigma, load_runs, logistic_fit, logistic_predict,
                   recover, sft, split_of, tv)

RES = []


def record(name: str, value: float, ok: bool) -> None:
    RES.append({"check": name, "value": float(value), "pass": bool(ok)})
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {value:.3g}", flush=True)
    assert ok, name


def dense(M):
    return M.toarray() if sp.issparse(M) else np.asarray(M)


def ncomp(edges, N):
    A = sp.csr_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), shape=(N, N))
    return connected_components(A, directed=False)[0]


def mpow(G, p):
    """G^p for a symmetric positive definite matrix, by its eigendecomposition."""
    w, Q = np.linalg.eigh(dense(G))
    return (Q * w ** p) @ Q.T


def operator_checks(tag, B, G0, G1, x, kernel_expected, rng):
    B, G1 = sp.csr_matrix(B), sp.csr_matrix(G1)
    G0 = dense(G0)
    K = dense(B.T @ G1 @ B)
    L = np.linalg.solve(G0, K)
    G0L = G0 @ L
    asym = np.abs(G0L - G0L.T).max() / np.abs(G0L).max()
    record(f"{tag}: G0 L symmetric (G0-self-adjoint), max asymmetry / max entry", asym, asym <= 1e-9)
    lam, U = sft(B, G0, G1)
    Gm = mpow(G0, -0.5)
    w = np.linalg.eigvalsh((Gm @ K @ Gm + (Gm @ K @ Gm).T) / 2)
    record(f"{tag}: smallest eigenvalue of the symmetrised L / largest (PSD)", w.min() / w.max(),
           w.min() >= -1e-9 * w.max())
    xs = [x] + [rng.standard_normal(len(x)) for _ in range(3)]
    err = max(abs(tv(v, B, G1) - v @ G0 @ L @ v) / max(1e-300, abs(v @ G0 @ L @ v)) for v in xs)
    record(f"{tag}: TV(x) = <x, L x>_G0, largest relative error over the signal and 3 random x", err, err < 1e-8)
    orth = np.abs(U.T @ G0 @ U - np.eye(len(lam))).max()
    record(f"{tag}: Fourier basis G0-orthonormal, max |U^T G0 U - I|", orth, orth < 1e-8)
    eig = np.abs(L @ U - U * lam).max() / lam.max()
    record(f"{tag}: L U = U Lambda, max error / largest frequency", eig, eig < 1e-8)
    tol = 1e-9 * lam.max()
    kdim = int(np.sum(lam < tol))
    record(f"{tag}: kernel dimension {kdim} equals the expected {kernel_expected}", kdim, kdim == kernel_expected)
    groups = eigenspaces(lam, tol=1e-9)
    c = U.T @ G0 @ x
    energy = np.array([np.sum(c[g] ** 2) for g in groups])
    mu = np.array([lam[g].mean() for g in groups])
    pars = abs(energy.sum() - x @ G0 @ x) / (x @ G0 @ x)
    record(f"{tag}: Parseval over distinct-frequency projectors", pars, pars < 1e-8)
    tvx = tv(x, B, G1)
    tvid = abs(np.sum(mu * energy) - tvx) / tvx
    record(f"{tag}: TV(x) = sum mu_k ||P_k x||^2_G0", tvid, tvid < 1e-7)
    return L, lam, U


def alg1_reference(V, G0, candidates, budget, full=True):
    """Algorithm 1 as printed: scalar atoms, C+ = atoms whose addition raises rank(Psi_S V) (numpy matrix_rank),
    arg max eta_{i,k} with eta from V~ = G0^(1/2) V (Eq. 61). With full=False the arg max over C+ is found by scanning
    atoms in decreasing eta and stopping at the first that raises the rank (the same atom, faster)."""
    Vt = mpow(G0, 0.5) @ V
    eta = np.sum(Vt ** 2, axis=1)
    b = V.shape[1]
    S, r = [], 0
    order = sorted(candidates, key=lambda a: -eta[a])
    while r < b and len(S) < budget:
        if full:
            plus = [a for a in candidates if a not in S and np.linalg.matrix_rank(V[S + [a]], tol=1e-9) > r]
            best = plus[int(np.argmax(eta[plus]))] if plus else None
        else:
            best = next((a for a in order if a not in S and np.linalg.matrix_rank(V[S + [a]], tol=1e-9) > r), None)
        if best is None:
            break
        S.append(best)
        r += 1
    return S


def main():
    rng = np.random.default_rng(SEED + 99)
    r = load_runs()
    c = pd.read_parquet(DATA / "conditions.parquet")
    N = len(c)
    n_all = c.runs.to_numpy().astype(float)
    lat = pd.read_csv(DATA / "lattice_edges.csv")[["i", "j"]].to_numpy()
    knn = knn_edges(c, r)
    Sigma = ladder_sigma(r)
    Sinv = np.linalg.inv(Sigma)
    Y = c[CUM].to_numpy()

    # ------------------------------------------------------------------ 1, 2, 4, 5 ladder sheaf, both graphs
    for gname, E in (("lattice", lat), ("knn", knn)):
        B = identity_coboundary(E, N, 4)
        G0 = blockdiag([ni * Sinv for ni in n_all])
        G1 = blockdiag([wi * Sinv for wi in count_weights(E, n_all)])
        L, lam, U = operator_checks(f"ladder sheaf, {gname}", B, G0, G1, Y.ravel(), 4 * ncomp(E, N), rng)
        # ladder sheaf = scalar count-weighted Laplacian (x) I_4 in the G0 geometry: frequencies repeat 4 times
        lam1, _, _ = Q2.modes(E, N, n_all)
        d = np.abs(np.sort(lam) - np.sort(np.repeat(np.clip(lam1, 0, None), 4))).max() / lam.max()
        record(f"ladder sheaf, {gname}: frequencies = scalar count-metric ones repeated 4 times", d, d < 1e-9)

    # ------------------------------------------------------------------ 3 scalar stalks, identity maps
    w = rng.uniform(0.5, 2.0, len(lat))
    B1 = coboundary(lat, np.ones(N, int), lambda e: (np.ones((1, 1)), np.ones((1, 1))))
    Lsh = dense(B1.T @ sp.diags(w) @ B1)
    G = nx.Graph()
    G.add_nodes_from(range(N))
    G.add_weighted_edges_from((int(i), int(j), float(x)) for (i, j), x in zip(lat, w))
    Lnx = nx.laplacian_matrix(G, nodelist=range(N), weight="weight").toarray()
    record("scalar stalks, identity maps, G0 = I: L = weighted graph Laplacian (networkx), max error",
           np.abs(Lsh - Lnx).max(), np.abs(Lsh - Lnx).max() < 1e-12)
    Lq4, _ = Q4.operator(lat, N, n_all)
    Bs = identity_coboundary(lat, N, 1)
    Lref = np.diag(1 / n_all) @ dense(Bs.T @ sp.diags(count_weights(lat, n_all)) @ Bs)
    record("q4 operator(): L = G0^-1 B^T G1 B with the count metric, max error", np.abs(Lq4 - Lref).max(),
           np.abs(Lq4 - Lref).max() < 1e-12)
    lamq, Uq, mq = Q2.modes(lat, N, n_all)
    e = np.abs(Lref @ Uq - Uq * lamq).max() / lamq.max()
    o = np.abs(Uq.T @ np.diag(mq) @ Uq - np.eye(N)).max()
    record("q2 modes(): generalised eigenvectors solve L U = U Lambda (count metric)", e, e < 1e-8)
    record("q2 modes(): modes are G0-orthonormal (G0 = diag n)", o, o < 1e-8)

    # ------------------------------------------------------------------ main-effects sheaf, both graphs (q1 set-up)
    tr = split_of(r.run_id, 0)
    Xd, lv = design_matrix(r[tr])
    mu_c = np.stack([logistic_predict(design_matrix(c, lv)[0], logistic_fit(Xd, r.loc[tr, k].to_numpy()))
                     for k in CUM], 1)
    te = r[~tr].copy()
    te["key"] = cond_key(te)
    tg = te.groupby("key")
    keys = c.key.to_numpy()
    has = np.isin(keys, list(tg.groups))
    idx = np.flatnonzero(has)
    remap = -np.ones(N, int)
    remap[idx] = np.arange(len(idx))
    n_te = tg.size().reindex(keys[idx]).to_numpy().astype(float)
    Y_te = tg[CUM].mean().reindex(keys[idx]).to_numpy()
    mu = mu_c[idx]
    q1 = pd.read_csv(DATA / "q1_smoothness.csv")
    Ge = np.eye(5)
    Ge[:4, :4] = Sinv
    for gname, E in (("lattice", lat), ("knn", knn)):
        Es = remap[E[has[E[:, 0]] & has[E[:, 1]]]]
        Fs = []
        for i in range(len(idx)):
            F = np.eye(5)
            F[:4, 4] = -mu[i]
            Fs.append(F)
        BF = coboundary(Es, np.full(len(idx), 5), lambda k: (Fs[Es[k, 0]], Fs[Es[k, 1]]))
        G0F = blockdiag([n_te[i] * Fs[i].T @ Ge @ Fs[i] for i in range(len(idx))])
        G1F = blockdiag([wi * Ge for wi in count_weights(Es, n_te)])
        x = np.hstack([Y_te, np.ones((len(idx), 1))]).ravel()
        L, lam, U = operator_checks(f"main-effects sheaf, {gname}", BF, G0F, G1F, x, 5 * ncomp(Es, len(idx)), rng)
        # 8. the Rayleigh quotient off the kernel, computed directly, equals the team's gauge shortcut
        G0d = dense(G0F)
        kern = U[:, lam < 1e-9 * lam.max()]
        xo = x - kern @ (kern.T @ G0d @ x)
        ray = tv(x, BF, G1F) / (xo @ G0d @ xo)
        team = float(q1[(q1.graph == gname) & (q1.operator == "sheaf_main")].rayleigh.iloc[0])
        record(f"main-effects sheaf, {gname}: direct Rayleigh {ray:.4f} = team's gauge value {team:.4f}",
               abs(ray - team) / team, abs(ray - team) / team < 1e-6)

    # ------------------------------------------------------------------ separable sheaf on the bipartite graph
    rb = QB.prepare()
    SigB = ladder_sigma(rb)
    SinvB = np.linalg.inv(SigB)
    eb, yb, *_ = QB.adjust(rb)
    W, Sn = sorted(eb.w.unique()), sorted(eb.s.unique())
    q = 2
    _, _, a, b, D, names = QB.separable(eb, yb, SinvB, q)
    wi = {k: i for i, k in enumerate(W)}
    si = {k: len(W) + i for i, k in enumerate(Sn)}
    edges = np.array([[wi[u], si[v]] for u, v in zip(eb.w, eb.s)])
    dims = np.array([5] * len(W) + [q + 1] * len(Sn))
    nn = np.bincount(edges.ravel(), weights=np.r_[eb.n, eb.n], minlength=len(W) + len(Sn))
    comps = ncomp(edges, len(W) + len(Sn))
    fit = np.stack([QB.predict_edge(a, b, D, names, u, v) for u, v in zip(eb.w, eb.s)])
    xsep = np.concatenate([np.r_[a[i], 1.0] for i in range(len(W))] + [np.r_[b[i], 1.0] for i in range(len(Sn))])
    for label, ysig, kexp in (("observed pairings", yb, q * comps), ("separable signal", fit, (q + 1) * comps)):
        def maps(k, ysig=ysig):
            Fw = np.eye(5)
            Fw[:4, 4] = -ysig[k]
            Fs_ = np.zeros((5, q + 1))
            Fs_[:4, :q] = -D
            Fs_[4, q] = 1.0
            return Fw, Fs_
        Bsep = coboundary(edges, dims, maps)
        G0s = blockdiag([nn[i] * Ge for i in range(len(W))] + [nn[len(W) + i] * np.eye(q + 1) for i in range(len(Sn))])
        G1s = blockdiag([nk * Ge for nk in eb.n])
        x = xsep if label == "observed pairings" else rng.standard_normal(len(xsep))
        operator_checks(f"separable sheaf q = 2, {label}", Bsep, G0s, G1s, x, kexp, rng)
    record("bipartite graph: connected components", comps, comps >= 1)

    # ------------------------------------------------------------------ 6 Algorithm 1
    lamq = np.clip(lamq, 0, None)
    for b_ in (20, 40):
        V = Uq[:, :b_]
        team = greedy(V, sp.diags(mq), np.ones(N, int), np.arange(N), budget=b_, nodes=False)
        ref = alg1_reference(V, np.diag(mq), list(range(N)), b_)
        record(f"Algorithm 1, lattice count metric, b = {b_}: team's picks equal the literal reference (share)",
               len(set(team) & set(ref)) / b_, team == ref)
        rk = [np.linalg.matrix_rank(V[team[:k]], tol=1e-9) for k in range(1, b_ + 1)]
        record(f"Algorithm 1, b = {b_}: every pick raises rank(Psi_S V) by one", float(np.all(np.diff([0] + rk) == 1)),
               bool(np.all(np.diff([0] + rk) == 1)))
        xb = V @ rng.standard_normal(b_)
        A = V[team]
        cond = np.linalg.cond(A)
        record(f"Algorithm 1, b = {b_}: condition number of Psi_S V (rank is checked, conditioning is not)", cond,
               np.isfinite(cond))
        xr = V @ (np.linalg.pinv(A) @ xb[team])
        err = np.abs(xr - xb).max() / np.abs(xb).max()
        record(f"Eq. (55) with the pseudoinverse, b = {b_}: recovery error within cond x 1e-13", err,
               err < max(1e-10, cond * 1e-13))
        xr = recover(V, np.array(team), xb[team], ridge=0.0)
        err = np.abs(xr - xb).max() / np.abs(xb).max()
        record(f"team's recover() (normal equations), b = {b_}: recovery error within cond^2 x 1e-15", err,
               err < max(1e-10, cond ** 2 * 1e-15))
        short = np.linalg.matrix_rank(V[team[:-1]], tol=1e-9)
        record(f"Cor. VI.2, b = {b_}: b - 1 samples give rank below b", short, short < b_)
    # whole-node atoms on the R^4 ladder sheaf (the team's deviation): each node raises the rank by its stalk's share
    B4 = identity_coboundary(lat, N, 4)
    G04 = blockdiag([ni * Sinv for ni in n_all])
    G14 = blockdiag([wi * Sinv for wi in count_weights(lat, n_all)])
    lam4, U4 = sft(B4, G04, G14)
    V4 = U4[:, :80]
    picks = greedy(V4, G04, np.full(N, 4), np.arange(N), budget=20)
    rows = [np.arange(4 * i, 4 * i + 4) for i in picks]
    rk = [np.linalg.matrix_rank(V4[np.concatenate(rows[:k])], tol=1e-9) for k in range(1, 21)]
    record("Algorithm 1, node atoms on the R^4 sheaf: rank rises by 4 per node (80 = 20 x 4)", rk[-1],
           rk[-1] == 80 and bool(np.all(np.diff([0] + rk) == 4)))
    ref4 = alg1_reference(V4, G04, list(range(4 * N)), 80, full=False)
    record("Algorithm 1, coordinate atoms on the R^4 sheaf reach full rank b = 80 in 80 picks", len(ref4), len(ref4) == 80)
    teamc = greedy(V4, G04, np.full(N, 4), np.arange(N), budget=80, nodes=False)
    record("Algorithm 1, coordinate atoms on the R^4 sheaf: team's picks equal the literal reference (share)",
           len(set(teamc) & set(ref4)) / 80, teamc == ref4)

    # ------------------------------------------------------------------ 7 polynomial filter
    s = lamq.max()
    groups = eigenspaces(lamq, tol=1e-9)
    xh = c.hack_rate.to_numpy()
    for tau in (1.0, 10.0):
        y, _ = Q4.poly_filter(Lref, lamq, xh, tau)
        mu_k = np.array([lamq[g].mean() for g in groups]) / s
        a_ = np.linalg.pinv(np.vander(mu_k, Q4.Q + 1, increasing=True)) @ (1 / (1 + tau * mu_k))
        h = np.polyval(a_[::-1], lamq / s)
        cc = Uq.T @ (mq * xh)
        yref = Uq @ (h * cc)
        err = np.abs(y - yref).max() / np.abs(xh).max()
        record(f"q4 poly_filter, tau = {tau:g}: sum a_q (L/s)^q x = sum_k h(mu_k) P_k x, max error", err, err < 1e-8)

    out = DATA / "check_math.csv"
    pd.DataFrame(RES).to_csv(out, index=False)
    print(f"{len(RES)} checks, {sum(r_['pass'] for r_ in RES)} passed; wrote {out}")


if __name__ == "__main__":
    main()
