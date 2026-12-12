"""The checker's assertions on the team's own sheaf dictionary learning code (sheafdl.py), against the definitions of
arXiv 2612.02783. Each check prints its numbers and asserts; a failed check stops the script with its message.

  1. L equals sum_e a_e L_e with L_e built from eq. (9), equals delta' delta built from eq. (1) and (6), and is
     symmetric positive semidefinite.
  2. Every learned restriction map has orthonormal columns: maps of fits on the gate sheaf (with and without a mask),
     of a fit on formation (a), and the maps stored in data/a_maps.csv.
  3. Lemma 1: [L^k]_uv = 0 whenever the hop distance between u and v on the kept edges exceeds k.
  4. The Procrustes step returns the closest isometry (the polar factor) and <V, C> = ||C||_*; the capped-simplex
     projection is the Euclidean projection; the whole projection beats random feasible sheaves on ||L - Z||_F.
  5. The code step reaches the sparsity it claims: every column of S has exactly T0 nonzeros (or fewer only where the
     signal is already fitted).
  6. The fitting error does not rise across outer iterations by more than 2% of its value.
  7. The gradient of eq. (15) matches finite differences; the theta step matches an independent least squares solve.
  8. Entries outside the mask do not change a fit.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/check_algorithm.py
"""
from __future__ import annotations

import sys
from itertools import combinations
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
from scipy.linalg import polar
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).parent))
import sheafdl as sd  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
RNG = np.random.default_rng(20261210)
RESULTS = []


def record(name: str, value: float, limit: float, ok: bool) -> None:
    RESULTS.append({"check": name, "value": value, "limit": limit, "passed": bool(ok)})
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {value:.3g} (limit {limit:.3g})", flush=True)
    assert ok, name


def small_sheaf(rng, n=9, dims=(1, 2, 3)):
    d = rng.choice(dims, n)
    edges = list(combinations(range(n), 2))
    return sd.Sheaf(d, edges)


def coboundary_laplacian(sh, a, V):
    """delta' delta from eq. (1) with eq. (6): (delta x)_e = sqrt(a_e) (V_e x_u - x_v), stalk of e = R^{d_v}."""
    rows = []
    for j, (u, v) in enumerate(sh.edges):
        B = np.zeros((sh.dims[v], sh.N))
        B[:, sh.blk(u)] = V[j]
        B[:, sh.blk(v)] = -np.eye(sh.dims[v])
        rows.append(np.sqrt(a[j]) * B)
    delta = np.vstack(rows)
    return delta.T @ delta


def check_laplacian():
    worst_sum, worst_cob, worst_sym, worst_psd = 0.0, 0.0, 0.0, 0.0
    for _ in range(20):
        sh = small_sheaf(RNG)
        a = RNG.random(len(sh.edges)) * (RNG.random(len(sh.edges)) < 0.5)
        V = sh.random_maps(RNG)
        L = sh.laplacian(a, V)
        Ls = np.zeros_like(L)
        for j, (u, v) in enumerate(sh.edges):
            Eu = np.zeros((sh.N, sh.dims[u]))
            Eu[sh.blk(u)] = np.eye(sh.dims[u])
            Ev = np.zeros((sh.N, sh.dims[v]))
            Ev[sh.blk(v)] = np.eye(sh.dims[v])
            Ls += a[j] * (Eu @ V[j].T - Ev) @ (V[j] @ Eu.T - Ev.T)          # eq. (9)
        worst_sum = max(worst_sum, np.abs(L - Ls).max())
        worst_cob = max(worst_cob, np.abs(L - coboundary_laplacian(sh, a, V)).max())
        worst_sym = max(worst_sym, np.abs(L - L.T).max())
        worst_psd = min(worst_psd, np.linalg.eigvalsh(L)[0])
    record("1a L equals sum_e a_e L_e of eq. (9), max abs difference", worst_sum, 1e-10, worst_sum < 1e-10)
    record("1b L equals delta' delta of eqs. (1), (6), max abs difference", worst_cob, 1e-10, worst_cob < 1e-10)
    record("1c L symmetric, max abs asymmetry", worst_sym, 1e-12, worst_sym < 1e-12)
    record("1d L positive semidefinite, smallest eigenvalue", worst_psd, -1e-10, worst_psd > -1e-10)


def orthonormal_error(V):
    return max(np.abs(M.T @ M - np.eye(M.shape[1])).max() for M in V)


def gate_problem(seed, ratio):
    import gate
    sheaf, truth, V_true, L_true, theta_true, rng = gate.make_truth(seed)
    D_true = sd.dictionary(L_true, theta_true)
    X = gate.signals(D_true, int(round(ratio * sheaf.N)), rng)
    return sheaf, truth, D_true, X, rng


def check_maps_and_history():
    sheaf, truth, D_true, X, rng = gate_problem(424242, 1.5)
    m = int(truth.sum())
    fit = sd.learn(sheaf, X, m, 3, 3, 4, iters=25, seed=1, init="random")
    mask = rng.random(X.shape) < 0.7
    fit_m = sd.learn(sheaf, X * mask, m, 3, 3, 4, mask=mask, iters=15, seed=2, init="random")
    fit_c = sd.learn(sheaf, X, m, 3, 3, 4, iters=10, seed=3, init="commuting")
    err = max(orthonormal_error(fit.V), orthonormal_error(fit_m.V), orthonormal_error(fit_c.V))
    record("2a learned maps on the gate sheaf (random, masked, commuting start): max |V'V - I|", err, 1e-10,
           err < 1e-10)
    dims_ok = all(V.shape == (sheaf.dims[v], sheaf.dims[u]) and sheaf.dims[u] <= sheaf.dims[v]
                  for V, (u, v) in zip(fit.V, sheaf.edges))
    record("2b every edge oriented small to large stalk, map in St(d_v, d_u)", float(dims_ok), 1, dims_ok)
    # the stored maps of formation (a)
    maps = pd.read_csv(DATA / "a_maps.csv")
    stored = []
    for _, g in maps.groupby(["u", "v"]):
        M = np.zeros((g.row.max() + 1, g.col.max() + 1))
        M[g.row, g.col] = g.value
        stored.append(M)
    err_s = orthonormal_error(stored)
    record(f"2c the {len(stored)} maps stored in data/a_maps.csv: max |V'V - I|", err_s, 1e-8, err_s < 1e-8)
    # a fit on formation (a)
    import a_models
    _, _, dims, rows, X_a, M_a = a_models.cells()
    P = a_models.Problem(dims, rows, M_a)
    mu, sdv = a_models.zscore(X_a, M_a, np.arange(X_a.shape[1]))
    Xz = np.where(M_a, (X_a - mu[:, None]) / sdv[:, None], 0.0)
    fit_a = sd.learn(P.sheaf, Xz, 10, a_models.R, a_models.K, 1, mask=M_a, iters=a_models.ITERS, seed=0,
                     init="random")
    err_a = orthonormal_error(fit_a.V)
    record("2d learned maps of a fit on formation (a): max |V'V - I|", err_a, 1e-10, err_a < 1e-10)
    sel_ok = (fit_a.a.min() >= -1e-12) and (fit_a.a.max() <= 1 + 1e-12) and abs(fit_a.a.sum() - 10) < 1e-6
    record("2e selectors of the (a) fit in [0, 1] with sum m = 10, |sum - m|", abs(fit_a.a.sum() - 10), 1e-6, sel_ok)
    # 6: the fitting error across outer iterations
    rises = []
    for name, f in (("gate, random start", fit), ("gate, masked", fit_m), ("gate, commuting start", fit_c),
                    ("formation (a)", fit_a)):
        h = np.array(f.history)
        rel = np.max(np.diff(h) / h[:-1]) if len(h) > 1 else 0.0
        rises.append(rel)
        print(f"      {name}: error first {h[0]:.4g}, last {h[-1]:.4g}, largest rise between iterations "
              f"{100 * rel:.2f}%", flush=True)
    worst = float(np.max(rises))
    record("6 fitting error, largest relative rise between outer iterations", worst, 0.02, worst <= 0.02)
    return sheaf, fit, X, D_true


def hop_distance(sh, a):
    G = nx.Graph()
    G.add_nodes_from(range(len(sh.dims)))
    G.add_edges_from(e for j, e in enumerate(sh.edges) if a[j] > 0)
    return dict(nx.all_pairs_shortest_path_length(G))


def check_lemma1():
    worst, tested = 0.0, 0
    for _ in range(10):
        n = 12
        d = RNG.choice((1, 2, 3), n)
        sh = sd.Sheaf(d, list(combinations(range(n), 2)))
        a = RNG.random(len(sh.edges)) * (RNG.random(len(sh.edges)) < 0.15)
        V = sh.random_maps(RNG)
        L = sh.laplacian(a, V)
        dist = hop_distance(sh, a)
        P = sd.powers(L, 5)
        for k in range(6):
            for u in range(n):
                for v in range(n):
                    rho = dist[u].get(v, np.inf)
                    if rho > k:
                        worst = max(worst, np.abs(P[k][sh.blk(u), sh.blk(v)]).max())
                        tested += 1
    record(f"3 Lemma 1 on {tested} blocks beyond k hops: max |[L^k]_uv|", worst, 1e-12, worst < 1e-12)


def check_projection():
    # Procrustes: the map returned by the team's projection for a given -Z_vu = C
    worst_polar, worst_nuc, worst_beat, worst_close = 0.0, 0.0, -np.inf, -np.inf
    for _ in range(200):
        dv = int(RNG.integers(1, 5))
        du = int(RNG.integers(1, dv + 1))
        sh = sd.Sheaf(np.array([du, dv]), [(0, 1)])
        C = RNG.standard_normal((dv, du))
        Z = np.zeros((sh.N, sh.N))
        Z[sh.blk(1), sh.blk(0)] = -C
        Z[sh.blk(0), sh.blk(1)] = -C.T
        _, V = sh.project(Z, np.array([0.5]), 1.0)
        V = V[0]
        U, _ = polar(C)                      # C = U P, U the closest matrix with orthonormal columns
        worst_polar = max(worst_polar, np.abs(V - U).max())
        worst_nuc = max(worst_nuc, abs((V * C).sum() - np.linalg.svd(C, compute_uv=False).sum()))
        W = [sd.stiefel(dv, du, RNG) for _ in range(200)]
        worst_beat = max(worst_beat, max((w * C).sum() for w in W) - (V * C).sum())
        worst_close = max(worst_close, np.linalg.norm(V - C) - min(np.linalg.norm(w - C) for w in W))
    record("4a Procrustes map equals the polar factor of C (closest isometry), max abs difference", worst_polar,
           1e-10, worst_polar < 1e-10)
    record("4b <V*, C> equals the nuclear norm of C, max abs difference", worst_nuc, 1e-10, worst_nuc < 1e-10)
    record("4c no random isometry has larger <W, C> (best margin found)", worst_beat, 1e-10, worst_beat <= 1e-10)
    record("4d no random isometry is closer to C (best margin found)", worst_close, 1e-10, worst_close <= 1e-10)
    # capped simplex: the Euclidean projection onto {a in [0,1]^E : sum a = m}
    worst_cs = 0.0
    for _ in range(30):
        E = int(RNG.integers(3, 25))
        m = float(RNG.uniform(0.5, E - 0.5))
        y = RNG.normal(0, 2, E)
        a = sd.capped_simplex(y, m)
        res = minimize(lambda x: ((x - y) ** 2).sum(), np.full(E, m / E), jac=lambda x: 2 * (x - y),
                       bounds=[(0, 1)] * E, constraints=[{"type": "eq", "fun": lambda x: x.sum() - m}],
                       method="SLSQP", options={"ftol": 1e-14, "maxiter": 500})
        worst_cs = max(worst_cs, np.abs(a - res.x).max(), abs(a.sum() - m))
    record("4e capped-simplex projection equals an SLSQP solve, max abs difference", worst_cs, 1e-5, worst_cs < 1e-5)
    # the whole projection against random feasible sheaves
    sh = small_sheaf(RNG, n=8)
    m = 6.0
    a0 = sd.capped_simplex(RNG.random(len(sh.edges)), m)
    Lz = sh.laplacian(a0, sh.random_maps(RNG))
    G = RNG.standard_normal(Lz.shape)
    Z = Lz + 0.3 * (G + G.T)
    a, V = sh.project(Z, a0, m, iters=3000)
    best = np.linalg.norm(sh.laplacian(a, V) - Z)
    margin = np.inf
    for _ in range(500):
        ar = sd.capped_simplex(a + 0.05 * RNG.standard_normal(len(a)), m)
        Vr = [v if RNG.random() < 0.7 else sd.stiefel(*v.shape, RNG) for v in V]
        margin = min(margin, np.linalg.norm(sh.laplacian(ar, Vr) - Z) - best)
    record("4f projection: no nearby feasible sheaf is closer to Z (smallest margin)", margin, -1e-8, margin > -1e-8)


def check_codes(sheaf, fit, X, D_true):
    # with the true dictionary a noiseless signal is fitted exactly by its 4 atoms; asking for 6 may stop early
    S = sd.omp(D_true, X, 6)
    nnz = (np.abs(S) > 0).sum(0)
    short = nnz < 6
    resid = np.linalg.norm(X - D_true @ S, axis=0) / np.linalg.norm(X, axis=0)
    worst = float(resid[short].max()) if short.any() else 0.0
    print(f"      true dictionary, k=6: {int(short.sum())} of {len(nnz)} codes stop early", flush=True)
    record("5d codes that stop early are already fitted: largest relative residual", worst, 1e-6, worst < 1e-6)
    D = fit.D
    out = []
    for k in (1, 2, 4, 6, 8):
        S = sd.omp(D, X, k)
        nnz = (np.abs(S) > 0).sum(0)
        out.append((k, float((nnz == k).mean()), int(nnz.max())))
        print(f"      block OMP, k={k}: share of columns with exactly k nonzeros {out[-1][1]:.3f}, "
              f"most nonzeros {out[-1][2]}", flush=True)
    worst_max = max(mx - k for k, _, mx in out)
    record("5a no code has more nonzeros than claimed", worst_max, 0, worst_max <= 0)
    exact = min(s for _, s, _ in out)
    record("5b share of codes with exactly the claimed number of nonzeros (lowest k)", exact, 0.99, exact >= 0.99)
    mask = RNG.random(X.shape) < 0.6
    S = sd.omp(D, X * mask, 4, mask)
    nnz = (np.abs(S) > 0).sum(0)
    record("5c masked OMP, share of codes with exactly 4 nonzeros", float((nnz == 4).mean()), 0.99,
           (nnz == 4).mean() >= 0.99 and nnz.max() <= 4)


def check_gradient_theta():
    sh = small_sheaf(RNG, n=7)
    a = sd.capped_simplex(RNG.random(len(sh.edges)), 5.0)
    V = sh.random_maps(RNG)
    L = sh.laplacian(a, V)
    R, K = 2, 3
    theta = RNG.standard_normal((R, K + 1)) * 0.3
    X = RNG.standard_normal((sh.N, 40))
    S = RNG.standard_normal((R * sh.N, 40)) * (RNG.random((R * sh.N, 40)) < 0.1)
    mask = RNG.random(X.shape) < 0.8
    G = sd.gradient(L, theta, S, X, mask)
    worst = 0.0
    for _ in range(10):
        H = RNG.standard_normal(L.shape)
        H = (H + H.T) / 2
        eps = 1e-6
        fd = (sd.fit_error(L + eps * H, theta, S, X, mask) - sd.fit_error(L - eps * H, theta, S, X, mask)) / (2 * eps)
        worst = max(worst, abs(fd - (G * H).sum()) / max(1.0, abs(fd)))
    record("7a gradient of eq. (15) against central differences, max relative error", worst, 1e-6, worst < 1e-6)
    th = sd.theta_step(L, S, X, mask, R, K, lam=0.0)
    P = sd.powers(L, K)
    F = np.stack([(mask * (P[k] @ S[r * sh.N:(r + 1) * sh.N])).ravel() for r in range(R) for k in range(K + 1)], 1)
    ref = np.linalg.lstsq(F, (mask * X).ravel(), rcond=None)[0].reshape(R, K + 1)
    err = np.abs(th - ref).max() / np.abs(ref).max()
    record("7b theta step (ridge at 0) against numpy least squares, max relative difference", err, 1e-6, err < 1e-6)


def check_mask_independence():
    sheaf, truth, D_true, X, rng = gate_problem(515151, 1.5)
    mask = rng.random(X.shape) < 0.5
    X1 = np.where(mask, X, 0.0)
    X2 = np.where(mask, X, rng.standard_normal(X.shape) * 10)
    out = []
    for init in ("random", "commuting"):
        f1 = sd.learn(sheaf, X1, int(truth.sum()), 3, 3, 4, mask=mask, iters=5, seed=9, init=init)
        f2 = sd.learn(sheaf, X2, int(truth.sum()), 3, 3, 4, mask=mask, iters=5, seed=9, init=init)
        out.append(max(np.abs(f1.a - f2.a).max(), np.abs(f1.theta - f2.theta).max(), np.abs(f1.L - f2.L).max()))
    worst = max(out)
    record("8 masked entries replaced by noise: max change of selectors, taps and L", worst, 1e-9, worst < 1e-9)


def main() -> int:
    check_laplacian()
    check_lemma1()
    check_projection()
    check_gradient_theta()
    sheaf, fit, X, D_true = check_maps_and_history()
    check_codes(sheaf, fit, X, D_true)
    check_mask_independence()
    print(f"all {len(RESULTS)} checks passed", flush=True)
    pd.DataFrame(RESULTS).to_csv(DATA / "check_algorithm.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
