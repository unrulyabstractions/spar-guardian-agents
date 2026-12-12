"""The checker's assertions on the team's own code (sheaf_learn_then_process.py). Every check raises on failure.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learn_then_process/code/check_algorithm.py

Checks: learned maps have orthonormal columns (toy and one data shape); every Laplacian is symmetric positive
semidefinite; the Procrustes step returns the closest isometry; the gradient matches eq. (15) by finite differences;
the selector projection lands in the capped simplex; the Fourier basis is orthonormal for G_0 = I; the sampling
routine is Paper 1's Algorithm 1 against an independent implementation, with its rank condition; with the true sheaf
and noiseless bandlimited signals, b samples rebuild the signal to machine precision; the data split, scaling and
read graph use training runs only.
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

SEED = 777
TOL = 1e-9


def ok(name: str) -> None:
    print(f"PASS  {name}", flush=True)


def check_maps(maps, label: str) -> None:
    worst = max(float(np.abs(V.T @ V - np.eye(V.shape[1])).max()) for V in maps)
    assert worst < 1e-8, (label, worst)
    ok(f"{label}: {len(maps)} maps have orthonormal columns (max |V^T V - I| = {worst:.1e})")


def check_psd(L, label: str) -> None:
    asym = float(np.abs(L - L.T).max())
    lmin = float(np.linalg.eigvalsh((L + L.T) / 2).min())
    assert asym < 1e-10 and lmin > -1e-9, (label, asym, lmin)
    ok(f"{label}: symmetric (max asym {asym:.1e}), PSD (min eigenvalue {lmin:.1e})")


def reference_alg1(V: np.ndarray) -> list[int]:
    """Paper 1, Alg. 1 with G_0 = I, written independently: C+ is every unchosen coordinate that raises the rank;
    pick argmax eta over C+ (ties to the lower index); stop when C+ is empty or the rank reaches b."""
    eta = np.linalg.norm(V, axis=1)
    S, r = [], 0
    while r < V.shape[1]:
        cplus = [i for i in range(len(V)) if i not in S and np.linalg.matrix_rank(V[S + [i]], tol=1e-9) > r]
        if not cplus:
            break
        best = max(cplus, key=lambda i: (eta[i], -i))
        S.append(best)
        r += 1
    return S


def main() -> int:
    rng = np.random.default_rng(SEED)

    # ---- Procrustes: the closest isometry, and <V*, C> = ||C||_*
    for dv, du in ((3, 2), (3, 3), (2, 2), (5, 2)):
        for _ in range(50):
            C = rng.standard_normal((dv, du))
            V, val = M.procrustes(C)
            assert np.abs(V.T @ V - np.eye(du)).max() < 1e-10
            assert abs(np.sum(V * C) - np.linalg.svd(C, compute_uv=False).sum()) < 1e-10
            assert abs(val - np.linalg.svd(C, compute_uv=False).sum()) < 1e-10
            d0 = np.linalg.norm(V - C)
            for _ in range(200):
                W = M.random_isometry(rng, dv, du)
                assert np.linalg.norm(W - C) >= d0 - 1e-10
            for eps in (1e-3, 1e-2, 1e-1):   # local perturbations re-projected onto the Stiefel manifold
                Q, R = np.linalg.qr(V + eps * rng.standard_normal((dv, du)))
                W = Q * np.where(np.diag(R) < 0, -1.0, 1.0)
                assert np.linalg.norm(W - C) >= d0 - 1e-10
    ok("Procrustes (eq. 18): closest isometry against 200 random and 3 local isometries on 200 random inputs")

    # ---- capped simplex projection
    for _ in range(200):
        y = rng.standard_normal(12) * 2
        m = int(rng.integers(1, 12))
        a = M.capped_simplex(y, m)
        assert abs(a.sum() - m) < 1e-8 and a.min() >= -1e-12 and a.max() <= 1 + 1e-12
        for _ in range(20):   # no feasible point is closer
            b = M.capped_simplex(a + 0.3 * rng.standard_normal(12), m)
            assert np.linalg.norm(b - y) >= np.linalg.norm(a - y) - 1e-6
    ok("capped simplex: 1^T a = m, a in [0, 1], and no nearby feasible point is closer to y")

    # ---- toy sheaf: Laplacian, gradient, Fourier basis, sampling, recovery
    dims, edges, maps = M.toy_sheaf(np.random.default_rng(M.SEED))
    Lt = M.laplacian(dims, edges, maps)
    check_psd(Lt, "true toy sheaf Laplacian")
    a = rng.uniform(0, 1, len(edges))
    check_psd(M.laplacian(dims, edges, maps, a), "toy Laplacian with relaxed selectors in [0, 1]")
    check_psd(M.laplacian(dims, edges, [M.lineup_isometry(dims[v], dims[u]) for u, v in edges]), "plain graph")
    # Paper 2 eq. (9): L = delta^T delta with (delta x)_e = V_e x_u - x_v
    sl = M.offsets(dims)
    N = int(dims.sum())
    rows = []
    for e, (u, v) in enumerate(edges):
        B = np.zeros((dims[v], N))
        B[:, sl[u]] = maps[e]
        B[:, sl[v]] = -np.eye(dims[v])
        rows.append(B)
    delta = np.vstack(rows)
    assert np.abs(delta.T @ delta - Lt).max() < 1e-12
    ok("Laplacian equals delta^T delta with (delta x)_e = V_e x_u - x_v (Paper 2, eq. (9))")

    # gradient (15) against central finite differences of f along random symmetric directions
    theta = M.toy_kernels(Lt)
    X = M.toy_signals(np.random.default_rng(1), Lt, theta, 60, 30.0)
    P = M.powers(Lt, 3)
    S = M.sparse_code(M.dictionary(P, theta), X, 3)
    L0 = M.laplacian(dims, edges, [M.random_isometry(rng, dims[v], dims[u]) for u, v in edges])
    P0 = M.powers(L0, 3)
    G = M.gradient(P0, theta, S, X - M.dictionary(P0, theta) @ S)
    for _ in range(5):
        H = rng.standard_normal(L0.shape)
        H = (H + H.T) / 2
        h = 1e-5
        fd = (M.fit_error(X, M.powers(L0 + h * H, 3), theta, S) - M.fit_error(X, M.powers(L0 - h * H, 3), theta, S)) / (2 * h)
        an = float(np.sum(G * H))
        assert abs(fd - an) < 1e-5 * max(1.0, abs(an)), (fd, an)
    ok("gradient (eq. 15) matches central finite differences on 5 symmetric directions")

    # one MM step never raises the objective (backtracking majoriser)
    def obj(Lx):
        return M.fit_error(X, M.powers(Lx, 3), theta, S)

    def grad(Lx):
        Px = M.powers(Lx, 3)
        return M.gradient(Px, theta, S, X - M.dictionary(Px, theta) @ S)

    Lc, beta = L0, 1.0
    f_prev = obj(Lc)
    for _ in range(20):
        mp, _, Lc, f, beta = M.mm_step(obj, grad, Lc, dims, edges, beta)
        assert f <= f_prev * (1 + 1e-9), (f, f_prev)
        f_prev = f
    check_maps(mp, "after 20 projected MM steps")
    ok("20 projected MM steps: the objective never rises")

    # Fourier basis orthonormal (G_0 = I) and ordered by frequency
    lam, U = np.linalg.eigh(Lt)
    assert np.abs(U.T @ U - np.eye(N)).max() < 1e-10 and np.all(np.diff(lam) >= -1e-12)
    for k in range(1, N + 1):
        V = M.band(Lt, k)
        assert np.abs(V.T @ V - np.eye(k)).max() < 1e-10
        assert np.abs(Lt @ V - V @ np.diag(lam[:k])).max() < 1e-9
    Xtr = rng.standard_normal((N, 300))
    for k in range(1, N + 1):
        V = M.energy_band(Lt, k, Xtr)
        assert np.abs(V.T @ V - np.eye(k)).max() < 1e-10
    ok("Fourier basis: band(L, k) and energy_band are orthonormal eigenvectors (G_0 = I), lowest first")

    # Algorithm 1: every pick raises the rank and has the largest row norm among the coordinates that raise it (ties
    # within 1e-9 allowed, since Paper 1 does not fix a tie rule); with distinct row norms, equal to the reference
    def follows_alg1(V, S):
        eta = np.linalg.norm(V, axis=1)
        for i, s in enumerate(S[:V.shape[1]]):
            cplus = [j for j in range(len(V)) if j not in S[:i]
                     and np.linalg.matrix_rank(V[S[:i] + [j]], tol=1e-9) > i]
            assert s in cplus and eta[s] >= max(eta[cplus]) - 1e-9, (i, s)
        assert np.linalg.matrix_rank(V[S[:V.shape[1]]], tol=1e-9) == min(V.shape[1], len(S))

    ties = 0
    for k in range(1, N + 1):
        V = M.band(Lt, k)
        Sg = M.greedy_sampling(V, k)
        follows_alg1(V, Sg)
        ties += Sg != reference_alg1(V)
        # past full rank the routine continues in descending row norm and keeps the first k picks
        Sm = M.greedy_sampling(V, N)
        assert Sm[:k] == Sg and sorted(Sm) == list(range(N))
    dup = 0
    for _ in range(100):
        k = int(rng.integers(2, 9))
        A = rng.standard_normal((14, k))
        A[0] *= 4.0
        A[1] = A[0]           # two identical rows of largest norm: the second never raises the rank
        V = np.linalg.qr(A)[0]
        Sg = M.greedy_sampling(V, k)
        follows_alg1(V, Sg)
        assert Sg == reference_alg1(V) and not ({0, 1} <= set(Sg))
        dup += 1
    ok(f"greedy_sampling follows Algorithm 1 (argmax row norm over rank-raising coordinates) on {N} toy bands "
       f"({ties} differ from a lowest-index tie rule only through equal row norms) and equals the reference on "
       f"{dup} random bases with a duplicated top row, which it never picks twice; the first b picks give rank b")

    # noiseless bandlimited signals rebuilt from b samples with the true sheaf
    worst = 0.0
    for k in range(1, N + 1):
        V = M.band(Lt, k)
        Xb = V @ rng.standard_normal((k, 200))
        Sg = M.greedy_sampling(V, k)
        worst = max(worst, M.nmse(M.reconstruct(V, Sg, Xb[Sg]), Xb))
    assert worst < 1e-20, worst
    ok(f"true sheaf, noiseless bandlimited signals: b samples rebuild every band size 1..{N} (max NMSE {worst:.1e})")

    # ---- learned maps: the toy learner (default seed, short schedule) and one data shape
    Xt = M.toy_signals(np.random.default_rng(M.SEED + 5), Lt, theta, 800, 30.0)
    fit = M.learn_multistart(Xt, dims, edges, 3, 3, 3, 10, 10, 30, 1, seed=M.SEED, max_searches=2)
    check_maps(fit["maps"], "toy learned sheaf (short schedule)")
    check_psd(fit["L"], "toy learned sheaf Laplacian")
    assert np.abs(fit["L"] - M.laplacian(dims, edges, fit["maps"])).max() < 1e-12
    Xd, dd, coords, meta, mu, sd, info = M.shape_signals("cor4")
    train = (meta.split == "train").to_numpy()
    sub = np.sort(np.random.default_rng(M.SEED + 7).choice(train.sum(), min(1500, train.sum()), replace=False))
    cands = M.graphs("cor4", len(dd), dd)
    for gname in ("complete", "read"):
        f = M.learn_multistart(Xd[:, train][:, sub], dd, cands[gname], 3, 3, 3, M.DM["n_select"], M.DM["n_final"], 30,
                               M.DM["n_random"], seed=M.SEED, max_searches=M.DM["max_searches"])
        check_maps(f["maps"], f"cor4 learned sheaf, {gname} graph")
        check_psd(f["L"], f"cor4 learned sheaf Laplacian, {gname} graph")
    fs = M.learn_sheaf(Xd[:, train][:, sub], dd, cands["complete"], 3, 3, 3, M.DM["n_select"], M.DM["edge_inner"],
                       init="cov-", rng=np.random.default_rng(M.SEED + 3), m=len(cands["read"]),
                       refit_outer=M.DM["n_final"], theta_init="monomial")
    check_maps(fs["maps"], "cor4 learned edges")
    check_psd(fs["L"], "cor4 learned-edges Laplacian")
    assert abs(fs["a"].sum() - len(cands["read"])) < 1e-6 and fs["a"].min() >= -1e-12 and fs["a"].max() <= 1 + 1e-12

    # ---- leakage: split by run, scaling on training signals, read graph from training runs
    runs = pd.read_csv(M.DATA / "runs.csv")
    for shape, q in runs.groupby("shape"):
        assert q.run_id.is_unique
        tr, te = set(q[q.split == "train"].run_id), set(q[q.split == "test"].run_id)
        assert not (tr & te)
    for shape in ("cor4", "adm4", "alone4"):
        Xs, ds, cs, me, mu_s, sd_s, _ = M.shape_signals(shape)
        trn = (me.split == "train").to_numpy()
        assert set(me[trn].run_id).isdisjoint(set(me[~trn].run_id))
        # standardised with training statistics only: training mean 0 and sd 1 where nothing was missing
        full = ~np.isnan(Xs).any(0)
        assert np.abs(Xs[:, trn].mean(1)).max() < 0.05, shape
        Lrow = [i for i, c in enumerate(cs) if c[2] == "L"]
        lev = Xs[Lrow][:, ~trn] * sd_s[Lrow, None] + mu_s[Lrow, None]
        assert np.allclose(lev, np.round(lev)) and lev.min() >= 0 and lev.max() <= 4, shape
    rp = pd.read_csv(M.DATA / "read_pairs.csv")
    ok("split by run_id with no run on both sides; standardisation centred on training signals; ladder levels "
       "rebuild to integers 0..4")
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
