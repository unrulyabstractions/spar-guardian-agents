"""Paper 2 learns a sheaf from signals; Paper 1 then filters and samples with the learned sheaf.

Paper 2: Di Nino, Marinucci, D'Acunto, Barbarossa, Di Lorenzo, "Sheaf Dictionary Learning for Heterogeneous Network
Signals", arXiv 2612.02783. Paper 1: D'Acunto, Di Nino, Di Lorenzo, Barbarossa, "Sheaf-theoretic Signal Processing on
Graphs: Spectral Theory, Filtering, and Sampling", arXiv 2608.01318.

    toy   the gate: a known sheaf, Paper 2's signal model, the learned sheaf against the true one (data/toy_*.csv)
    data  our runs: one learned sheaf per team shape, held-out rounds rebuilt from a few watched coordinates
          (data/data_*.csv)

    uv run --with scipy --with networkx --with scikit-learn python \
        tmp/spectral/learn_then_process/code/sheaf_learn_then_process.py toy
    uv run --with scipy --with networkx --with scikit-learn python \
        tmp/spectral/learn_then_process/code/sheaf_learn_then_process.py data

What we implement, by equation:
  Paper 2, eq. (6) and (9)-(10): an edge e = (u, v) with d_u <= d_v has F_{v<e} = I and F_{u<e} = V_e in St(d_v, d_u);
    L = sum_e a_e L_e, with blocks [[I, -V_e^T], [-V_e, I]].
  Paper 2, eq. (8): R sub-dictionaries D_r = sum_k theta_rk L^k.
  Paper 2, Sub-problem 1: theta by least squares with a small ridge. Simplification: no tight-frame constraints.
  Paper 2, Sub-problem 2: OMP on the column-normalised dictionary. Simplification: a fixed number T0 of nonzeros.
  Paper 2, Sub-problem 3, eq. (14)-(18): a majorisation-minimisation step on L with the gradient (15), projected onto
    the feasible set by one Procrustes fit per edge (18). We take n_inner such steps per outer round and double beta
    until the majoriser holds (backtracking).
  Paper 2, eq. (19): edge selectors by projected gradient on the convex relaxation {a in [0,1]^E, 1^T a = m}.
  Paper 2, eq. (21): the commuting initialisation, minimised by the same projected MM steps.
  Simplification: no discrete local search (Paper 2, Sec. IV-E).
  Paper 1, Sec. VI and Alg. 1: identity metric tensors (G_0 = I); the band is the b lowest-frequency eigenvectors;
    greedy sampling picks, among the coordinates that raise rank(Psi_S V), the one of largest row norm (61);
    recovery x = V (Psi_S V)^+ x_S (55). With more samples than the band, Alg. 1 stops at full rank and we add the
    remaining coordinates in descending row norm.
  Paper 1, Sec. V and VII-A: low-pass filtering is the projection onto the band, V V^T y.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")   # small matrices; other teams share this Mac
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import orthogonal_mp_gram

ROOT = Path(__file__).resolve().parents[4]
TEAM = Path(__file__).resolve().parents[1]
DATA = TEAM / "data"
SEED = 20261210


# ============================================================================================ sheaf algebra (Paper 2)
def offsets(dims) -> list[slice]:
    o = np.concatenate([[0], np.cumsum(dims)]).astype(int)
    return [slice(o[i], o[i + 1]) for i in range(len(dims))]


def orient(edges, dims) -> list[tuple[int, int]]:
    """Each edge as (u, v) with d_u <= d_v (Paper 2, Sec. II)."""
    return [(u, v) if dims[u] <= dims[v] else (v, u) for u, v in edges]


def random_isometry(rng, dv: int, du: int) -> np.ndarray:
    """A Haar-random element of St(dv, du): orthonormal columns."""
    q, r = np.linalg.qr(rng.standard_normal((dv, du)))
    return q * np.where(np.diag(r) < 0, -1.0, 1.0)


def lineup_isometry(dv: int, du: int) -> np.ndarray:
    """Coordinates assumed to line up: the first du coordinates of the larger stalk."""
    return np.eye(dv, du)


def laplacian(dims, edges, maps, a=None) -> np.ndarray:
    """Paper 2, eq. (9)-(10): L = sum_e a_e L_e."""
    sl = offsets(dims)
    n = int(sum(dims))
    L = np.zeros((n, n))
    for e, (u, v) in enumerate(edges):
        w = 1.0 if a is None else float(a[e])
        V = maps[e]
        L[sl[u], sl[u]] += w * np.eye(dims[u])
        L[sl[v], sl[v]] += w * np.eye(dims[v])
        L[sl[v], sl[u]] -= w * V
        L[sl[u], sl[v]] -= w * V.T
    return L


def powers(L: np.ndarray, K: int) -> list[np.ndarray]:
    P = [np.eye(len(L))]
    for _ in range(K):
        P.append(P[-1] @ L)
    return P


def dictionary(P, theta) -> np.ndarray:
    """Paper 2, eq. (8): D = [D_1, ..., D_R], D_r = sum_k theta_rk L^k."""
    return np.hstack([sum(theta[r, k] * P[k] for k in range(theta.shape[1])) for r in range(theta.shape[0])])


def sparse_code(D: np.ndarray, X: np.ndarray, T0: int) -> np.ndarray:
    """Paper 2, Sub-problem 2: OMP on D Omega, mapped back by Omega. A fixed number T0 of nonzeros."""
    norms = np.linalg.norm(D, axis=0)
    norms[norms < 1e-12] = 1.0
    Dw = D / norms
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        Sw = orthogonal_mp_gram(Dw.T @ Dw, Dw.T @ X, n_nonzero_coefs=T0)
    Sw = np.asarray(Sw).reshape(D.shape[1], X.shape[1])
    return Sw / norms[:, None]


def fit_theta(P, S, X, R: int, ridge: float = 1e-6) -> np.ndarray:
    """Paper 2, Sub-problem 1 without the tight-frame constraints: least squares in theta with a small ridge."""
    n, K1 = X.shape[0], len(P)
    cols = []
    for r in range(R):
        Sr = S[r * n:(r + 1) * n]
        for k in range(K1):
            cols.append((P[k] @ Sr).ravel())
    A = np.stack(cols, 1)
    G = A.T @ A
    lam = ridge * (np.trace(G) / len(G) + 1e-12)
    theta = np.linalg.solve(G + lam * np.eye(len(G)), A.T @ X.ravel())
    return theta.reshape(R, K1)


def fit_error(X, P, theta, S) -> float:
    return float(np.sum((X - dictionary(P, theta) @ S) ** 2))


def gradient(P, theta, S, Y) -> np.ndarray:
    """Paper 2, eq. (15): -2 sym(sum_r sum_k theta_rk sum_j L^j Y S_r^T L^(k-1-j))."""
    n = Y.shape[0]
    G = np.zeros((n, n))
    for r in range(theta.shape[0]):
        M = Y @ S[r * n:(r + 1) * n].T
        for k in range(1, theta.shape[1]):
            for j in range(k):
                G += theta[r, k] * (P[j] @ M @ P[k - 1 - j])
    return -(G + G.T)


def procrustes(C: np.ndarray) -> tuple[np.ndarray, float]:
    """Paper 2, eq. (18): argmax_{V in St} <V, C> = A B^T, and the value ||C||_*."""
    A, s, Bt = np.linalg.svd(C, full_matrices=False)
    return A @ Bt, float(s.sum())


def capped_simplex(y: np.ndarray, m: float) -> np.ndarray:
    """Euclidean projection onto {a in [0, 1]^E : 1^T a = m}, by bisection on the shift."""
    lo, hi = y.min() - 1.0, y.max()
    for _ in range(80):
        tau = (lo + hi) / 2
        if np.clip(y - tau, 0, 1).sum() > m:
            lo = tau
        else:
            hi = tau
    return np.clip(y - (lo + hi) / 2, 0, 1)


def project(Z, dims, edges, m=None, a0=None, qp_iters: int = 200):
    """Paper 2, Sec. IV-C: argmin over the feasible set of ||L - Z||_F. Maps by Procrustes (18); with m given, the
    edge selectors by projected gradient on the relaxation of (19)."""
    sl = offsets(dims)
    maps, nu = [], []
    for u, v in edges:
        V, val = procrustes(-Z[sl[v], sl[u]])
        maps.append(V)
        nu.append(val)
    if m is None:
        return maps, None
    nv, E = len(dims), len(edges)
    M = np.zeros((nv, E))
    for e, (u, v) in enumerate(edges):
        M[u, e] = M[v, e] = 1.0
    delta = np.array([min(dims[u], dims[v]) for u, v in edges], float)
    z = np.array([np.trace(Z[sl[u], sl[u]]) for u in range(nv)])
    Q = M.T @ np.diag(np.asarray(dims, float)) @ M + 2 * np.diag(delta)
    c = M.T @ z + 2 * np.asarray(nu)
    step = 1.0 / (2 * np.linalg.eigvalsh(Q).max())
    a = np.full(E, m / E) if a0 is None else a0.copy()
    for _ in range(qp_iters):
        a = capped_simplex(a - step * (2 * Q @ a - 2 * c), m)
    return maps, a


def mm_step(objective, grad_fn, L, dims, edges, beta, m=None, a=None):
    """One projected MM step (Paper 2, eq. (14)-(16)) with beta doubled until g majorises f at the new point."""
    f0 = objective(L)
    G = grad_fn(L)
    for _ in range(60):
        maps, an = project(L - G / beta, dims, edges, m, a)
        Ln = laplacian(dims, edges, maps, an)
        fn = objective(Ln)
        if fn <= f0 + np.sum((Ln - L) * G) + beta / 2 * np.sum((Ln - L) ** 2) + 1e-12 * max(f0, 1e-30):
            return maps, an, Ln, fn, beta / 1.5
        beta *= 2.0
    return maps, an, Ln, fn, beta


def commuting_init(X, dims, edges, maps, steps: int = 200):
    """Paper 2, eq. (21): argmin over the feasible set of ||L C - C L||_F^2, C the empirical covariance."""
    C = X @ X.T / X.shape[1]
    C = C / np.linalg.norm(C)

    def obj(L):
        return float(np.sum((L @ C - C @ L) ** 2))

    def grad(L):
        A = L @ C - C @ L
        return 2 * (A @ C - C @ A)

    L = laplacian(dims, edges, maps)
    beta = 1.0
    for _ in range(steps):
        maps, _, L, _, beta = mm_step(obj, grad, L, dims, edges, beta)
    return maps


def covariance_maps(X, dims, edges, sign: float) -> list[np.ndarray]:
    """Our start for the solver of Paper 2's eq. (21): per edge, the Procrustes fit of sign * C_vu, C the empirical
    covariance. For a polynomial-filter model the off-diagonal block C_vu is a multiple of V_e plus terms from
    cycles; the sign of that multiple is unknown, so both signs are tried."""
    C = X @ X.T / X.shape[1]
    sl = offsets(dims)
    return [procrustes(sign * C[sl[v], sl[u]])[0] for u, v in edges]


def learn_sheaf(X, dims, edges, R=3, K=3, T0=3, n_outer=60, n_inner=30, init="random", rng=None, m=None,
                truth=None, refit_outer=0, local_search=False, theta_init="random", maps0=None, max_searches=4):
    """Paper 2's alternating scheme. Returns the learned maps, selectors, theta, codes and a trace per outer round.
    With m given, the selectors a are learned over the candidate edges and then the top m edges are kept and their
    maps refit for `refit_outer` rounds with the selectors fixed at 1. init: random, commuting (eq. (21) from a
    random start), cov+ or cov- (eq. (21) from covariance_maps), or given maps0."""
    rng = rng or np.random.default_rng(SEED)
    maps = [random_isometry(rng, dims[v], dims[u]) for u, v in edges]
    if maps0 is not None:
        maps = [mm.copy() for mm in maps0]
    elif init == "commuting":
        maps = commuting_init(X, dims, edges, maps)
    elif init in ("cov+", "cov-"):
        maps = commuting_init(X, dims, edges, covariance_maps(X, dims, edges, 1.0 if init == "cov+" else -1.0))
    a = None if m is None else np.full(len(edges), m / len(edges))
    if theta_init == "monomial":   # D_r = L^r: identity, L, L^2 (no truth used)
        theta = np.zeros((R, K + 1))
        for r in range(R):
            theta[r, min(r, K)] = 1.0
    else:
        theta = rng.standard_normal((R, K + 1))
        theta /= np.linalg.norm(theta, axis=1, keepdims=True)
    L = laplacian(dims, edges, maps, a)
    state = {"maps": maps, "a": a, "theta": theta, "S": None, "L": L, "searches": 0, "accepted": 0,
             "max_searches": max_searches}
    trace = []
    if truth is not None:
        trace.append({"outer": 0, "fit_nmse": np.nan, **compare(truth, maps, L)})
    alternate(X, dims, edges, state, R, K, T0, n_outer, n_inner, m, local_search, trace, truth, start=1)
    kept = list(range(len(edges)))
    if m is None:
        return {**state, "edges": list(edges), "kept": kept, "trace": trace}
    # keep the m edges with the largest selectors, then refit their maps with the selectors fixed at 1
    kept = sorted(np.argsort(-state["a"])[:int(m)].tolist())
    sub = [edges[e] for e in kept]
    a_cont = state["a"].copy()
    state.update(maps=[state["maps"][e] for e in kept], a=None)
    state["L"] = laplacian(dims, sub, state["maps"])
    alternate(X, dims, sub, state, R, K, T0, refit_outer, n_inner, None, local_search, trace, None,
              start=n_outer + 1)
    return {**state, "a": a_cont, "edges": sub, "kept": kept, "trace": trace}


def alternate(X, dims, edges, state, R, K, T0, n_outer, n_inner, m, local_search, trace, truth, start,
              patience: int = 3):
    """Paper 2, Sec. IV: codes (OMP), then filter taps (least squares), then n_inner projected MM steps on the maps
    (and the selectors when m is given). With local_search, Paper 2's discrete local search (Sec. IV-E) runs once the
    fit has not improved by 0.1% for `patience` rounds."""
    xx = float(np.sum(X ** 2))
    beta = 1.0
    history = []
    for it in range(start, start + n_outer):
        P = powers(state["L"], K)
        S = sparse_code(dictionary(P, state["theta"]), X, T0)
        theta = fit_theta(P, S, X, R)
        state.update(S=S, theta=theta)

        def obj(Lx):
            return fit_error(X, powers(Lx, K), theta, S)

        def grad(Lx):
            Px = powers(Lx, K)
            return gradient(Px, theta, S, X - dictionary(Px, theta) @ S)

        for _ in range(n_inner):
            maps, a, L, _, beta = mm_step(obj, grad, state["L"], dims, edges, beta, m, state["a"])
            state.update(maps=maps, a=a, L=L)
        f = obj(state["L"]) / xx
        history.append(f)
        if (local_search and state["searches"] < state.get("max_searches", 4) and not state.get("search_done")
                and len(history) > patience and history[-1 - patience] - f < 1e-3 * history[-1 - patience]):
            state["searches"] += 1
            found = discrete_search(X, dims, edges, state, K, T0)
            if found:
                state["accepted"] += 1
                beta = 1.0
                history.clear()
            else:   # a search that finds nothing ends the searching: the fit has converged
                state["search_done"] = True
            f = obj(state["L"]) / xx
        row = {"outer": it, "fit_nmse": f, "searches": state["searches"], "accepted": state["accepted"]}
        if truth is not None:
            row.update(compare(truth, state["maps"], state["L"]))
        trace.append(row)


def signed_permutations(d: int) -> list[np.ndarray]:
    """The signed permutation matrices of size d: 2 for d = 1, 8 for d = 2, the 48 of the full octahedral group for
    d = 3. Identity first."""
    from itertools import permutations, product
    out = []
    for p in permutations(range(d)):
        for s in product([1.0, -1.0], repeat=d):
            g = np.zeros((d, d))
            g[np.arange(d), list(p)] = s
            out.append(g)
    out.sort(key=lambda g: -np.trace(g))
    return out


GROUP: dict[int, list[np.ndarray]] = {}


def group(d: int) -> list[np.ndarray]:
    if d not in GROUP:
        GROUP[d] = signed_permutations(d) if d <= 3 else [np.eye(d), -np.eye(d)]
    return GROUP[d]


def discrete_search(X, dims, edges, state, K, T0) -> bool:
    """Paper 2, Sec. IV-E: candidates apply a group element to one map (on either side) or to the frame of one node
    (every incident map); the best is kept when it lowers the fit. Deviation: each candidate is scored after one
    refit of the codes and taps (OMP, then least squares). With theta and S held fixed, the right reflection scored
    worse than the stalled maps in our toy probe, because the codes still fit the wrong map."""
    theta, a = state["theta"], state["a"]
    R = theta.shape[0]

    def score(maps):
        L = laplacian(dims, edges, maps, a)
        P = powers(L, K)
        S = sparse_code(dictionary(P, theta), X, T0)
        return fit_error(X, P, fit_theta(P, S, X, R), S), L

    best_f, _ = score(state["maps"])
    best = None
    maps = state["maps"]
    cands = []
    for e, (u, v) in enumerate(edges):
        cands += [{e: maps[e] @ g} for g in group(dims[u])[1:]]
        cands += [{e: g @ maps[e]} for g in group(dims[v])[1:]]
    for node in range(len(dims)):
        for g in group(dims[node])[1:]:
            cands.append({e: (maps[e] @ g if u == node else g.T @ maps[e])
                          for e, (u, v) in enumerate(edges) if node in (u, v)})
    for change in cands:
        trial = [change.get(e, maps[e]) for e in range(len(edges))]
        f, L = score(trial)
        if f < best_f * (1 - 1e-6):
            best_f, best = f, (trial, L)
    if best is None:
        return False
    state.update(maps=best[0], L=best[1])
    return True


def learn_multistart(X, dims, edges, R=3, K=3, T0=3, n_select=40, n_final=60, n_inner=30, n_random=2,
                     seed=SEED, truth=None, max_searches=4, log=None):
    """Our scheme around Paper 2: several starts (eq. (21) from both covariance signs, and random maps), each run for
    n_select rounds with monomial taps; the start with the lowest training fit continues for n_final rounds with the
    discrete local search. The choice uses the training fit only."""
    starts = ["cov+", "cov-"] + [f"random{i}" for i in range(n_random)]
    runs = []
    for i, name in enumerate(starts):
        fit = learn_sheaf(X, dims, edges, R, K, T0, n_select, n_inner, init=name if name.startswith("cov") else "random",
                          rng=np.random.default_rng(seed + 100 + i), truth=truth, theta_init="monomial")
        f = fit["trace"][-1]["fit_nmse"]
        runs.append((f, name, fit))
        if log:
            log(f"    start {name}: training fit {f:.4f}")
    runs.sort(key=lambda z: z[0])
    _, name, best = runs[0]
    state = {k: best[k] for k in ("maps", "a", "theta", "S", "L")}
    state.update(searches=0, accepted=0, max_searches=max_searches)
    trace = [dict(r, stage=f"select ({name})") for r in best["trace"]]
    tail = []
    alternate(X, dims, edges, state, R, K, T0, n_final, n_inner, None, True, tail, truth, start=n_select + 1)
    trace += [dict(r, stage="final with local search") for r in tail]
    return {**state, "edges": list(edges), "kept": list(range(len(edges))), "trace": trace, "chosen": name,
            "start_fits": {n: f for f, n, _ in runs}}


def compare(truth: dict, maps, L) -> dict:
    """Relative Frobenius error of the learned maps and Laplacian against the true ones."""
    num = sum(np.sum((m - t) ** 2) for m, t in zip(maps, truth["maps"]))
    den = sum(np.sum(t ** 2) for t in truth["maps"])
    return {"map_error": float(np.sqrt(num / den)),
            "laplacian_error": float(np.linalg.norm(L - truth["L"]) / np.linalg.norm(truth["L"]))}


# ======================================================================================= Paper 1: band, filter, sample
def band(L: np.ndarray, k: int) -> np.ndarray:
    """The k lowest-frequency sheaf Fourier modes (Paper 1, eq. (21) with H_0 = I)."""
    _, U = np.linalg.eigh((L + L.T) / 2)
    return U[:, :k]


def energy_band(L: np.ndarray, k: int, Xtr: np.ndarray) -> np.ndarray:
    """A band chosen on training signals: the k sheaf Fourier modes that carry the most training energy. Paper 1
    defines bandlimited signals on any frequency set K (Sec. VI-A); this K is fit on training runs only."""
    _, U = np.linalg.eigh((L + L.T) / 2)
    e = np.sum((U.T @ Xtr) ** 2, axis=1)
    return U[:, np.sort(np.argsort(-e, kind="stable")[:k])]


def greedy_sampling(V: np.ndarray, n_samples: int, tol: float = 1e-9) -> list[int]:
    """Paper 1, Alg. 1 with G_0 = I: among coordinates that raise rank(Psi_S V), take the largest row norm (61).
    Past full rank, the remaining coordinates follow in descending row norm."""
    eta = np.linalg.norm(V, axis=1)
    b = V.shape[1]
    S: list[int] = []
    r = 0
    while r < b and len(S) < n_samples:
        best, best_eta = None, -1.0
        for i in np.argsort(-eta):
            if i in S:
                continue
            if np.linalg.matrix_rank(V[S + [int(i)]], tol=tol) > r:
                best, best_eta = int(i), eta[i]
                break
        if best is None:
            break
        S.append(best)
        r += 1
    for i in np.argsort(-eta):
        if len(S) >= n_samples:
            break
        if int(i) not in S:
            S.append(int(i))
    return S


def reconstruct(V: np.ndarray, S: list[int], XS: np.ndarray) -> np.ndarray:
    """Paper 1, eq. (55): x = V (Psi_S V)^+ x_S, columnwise."""
    return V @ (np.linalg.pinv(V[S]) @ XS)


def nmse(Xhat: np.ndarray, X: np.ndarray) -> float:
    """Pooled normalised squared error: sum ||xhat - x||^2 / sum ||x||^2."""
    return float(np.sum((Xhat - X) ** 2) / np.sum(X ** 2))


# =================================================================================================== toy (the gate)
TOY = {"nodes": 8, "edges": 12, "R": 3, "K": 3, "T0": 3, "T": 800, "train_snr_db": 30.0, "band": 5,
       "samples": (5, 8), "test_T": 1000, "test_snr_db": 11.0, "n_select": 40, "n_final": 60, "n_random": 2,
       "random_draws": 20}


def toy_sheaf(rng):
    """8 nodes with stalks 2, 3, 2, 3, ..., a ring plus 4 chords (12 edges), a Haar-random isometry per edge."""
    n = TOY["nodes"]
    dims = np.array([2 if i % 2 == 0 else 3 for i in range(n)])
    ring = [(i, (i + 1) % n) for i in range(n)]
    others = [(i, j) for i in range(n) for j in range(i + 2, n) if not (i == 0 and j == n - 1)]
    chords = [others[i] for i in rng.choice(len(others), TOY["edges"] - n, replace=False)]
    edges = orient(ring + chords, dims)
    maps = [random_isometry(rng, dims[v], dims[u]) for u, v in edges]
    return dims, edges, maps


def toy_kernels(L) -> np.ndarray:
    """theta of three degree-3 kernels (low-, band- and high-pass on [0, lambda_max]) fit by least squares."""
    lmax = np.linalg.eigvalsh(L).max()
    lam = np.linspace(0, lmax, 200)
    x = lam / lmax
    targets = [np.exp(-4 * x), np.exp(-((x - 0.5) ** 2) / 0.04), x ** 2]
    Phi = np.stack([lam ** k for k in range(TOY["K"] + 1)], 1)
    return np.stack([np.linalg.lstsq(Phi, t, rcond=None)[0] for t in targets])


def toy_signals(rng, L, theta, T, snr_db):
    """Paper 2, Sec. V: x = D s + noise, T0 i.i.d. standard Gaussian nonzeros at uniformly random atoms."""
    D = dictionary(powers(L, TOY["K"]), theta)
    S = np.zeros((D.shape[1], T))
    for t in range(T):
        S[rng.choice(D.shape[1], TOY["T0"], replace=False), t] = rng.standard_normal(TOY["T0"])
    X = D @ S
    sigma = np.sqrt(np.mean(X ** 2) * 10 ** (-snr_db / 10))
    return X + sigma * rng.standard_normal(X.shape)


def paper1_eval(Ltrue, laplacians: dict, rng) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Paper 1 on test signals in the true band: greedy sampling and recovery, and low-pass denoising."""
    k = TOY["band"]
    Vt = band(Ltrue, k)
    X = Vt @ rng.standard_normal((k, TOY["test_T"]))
    sigma = np.sqrt(np.mean(X ** 2) * 10 ** (-TOY["test_snr_db"] / 10))
    Y = X + sigma * rng.standard_normal(X.shape)
    rows, curve = [], []
    n = len(Ltrue)
    for name, Ls in laplacians.items():
        per = []
        for L in Ls:
            V = band(L, k)
            out = {"denoised": nmse(V @ (V.T @ Y), X), "noisy": nmse(Y, X)}
            for b in range(1, n + 1):
                S = greedy_sampling(V, b)
                out[f"s{b}"] = nmse(reconstruct(V, S, X[S]), X)
            per.append(out)
        med = {key: float(np.median([p[key] for p in per])) for key in per[0]}
        rows.append({"laplacian": name, "draws": len(Ls), "band": k,
                     "nmse_5_samples": med["s5"], "nmse_8_samples": med["s8"],
                     "nmse_denoised": med["denoised"], "nmse_noisy": med["noisy"], "test_signals": TOY["test_T"],
                     "test_snr_db": TOY["test_snr_db"]})
        curve += [{"laplacian": name, "samples": b, "nmse": med[f"s{b}"]} for b in range(1, n + 1)]
    return pd.DataFrame(rows), pd.DataFrame(curve)


def run_toy(seed: int = SEED) -> None:
    t0 = time.time()
    tag = "" if seed == SEED else f"_seed{seed}"
    rng = np.random.default_rng(seed)
    dims, edges, maps = toy_sheaf(rng)
    Ltrue = laplacian(dims, edges, maps)
    theta = toy_kernels(Ltrue)
    X = toy_signals(rng, Ltrue, theta, TOY["T"], TOY["train_snr_db"])
    truth = {"maps": maps, "L": Ltrue}
    N = int(dims.sum())
    print(f"toy: N={N} edges={len(edges)} T={X.shape[1]} T/N={X.shape[1] / N:.0f}")

    # the template's single-start variants (monomial taps, 100 rounds, no local search) and our multi-start scheme
    n_all = TOY["n_select"] + TOY["n_final"]
    variants = {"random init, 1 map step per round": dict(init="random", n_inner=1),
                "random init, 30 map steps per round": dict(init="random", n_inner=30),
                "commuting init, 30 map steps per round": dict(init="commuting", n_inner=30)}
    fits, traces = {}, []
    for name, kw in variants.items():
        fit = learn_sheaf(X, dims, edges, TOY["R"], TOY["K"], TOY["T0"], n_all, rng=np.random.default_rng(
            seed + 1), truth=truth, theta_init="monomial", **kw)
        fits[name] = fit
        traces += [{"variant": name, **row} for row in fit["trace"]]
        last = fit["trace"][-1]
        print(f"  {name}: map error {last['map_error']:.3f}, fit NMSE {last['fit_nmse']:.2e} "
              f"({time.time() - t0:.0f}s)", flush=True)
    main = learn_multistart(X, dims, edges, TOY["R"], TOY["K"], TOY["T0"], TOY["n_select"], TOY["n_final"], 30,
                            TOY["n_random"], seed=seed, truth=truth, log=print)
    MAIN = "multi-start, local search (ours)"
    fits[MAIN] = main
    traces += [{"variant": MAIN, **row} for row in main["trace"]]
    print(f"  {MAIN}: chose {main['chosen']}, map error {main['trace'][-1]['map_error']:.3f}, "
          f"searches {main['searches']} accepted {main['accepted']} ({time.time() - t0:.0f}s)", flush=True)
    pd.DataFrame(traces).to_csv(DATA / f"toy_learning{tag}.csv", index=False)

    rr = np.random.default_rng(seed + 2)
    randoms = [laplacian(dims, edges, [random_isometry(rr, dims[v], dims[u]) for u, v in edges])
               for _ in range(TOY["random_draws"])]
    plain = laplacian(dims, edges, [lineup_isometry(dims[v], dims[u]) for u, v in edges])
    one = fits["random init, 1 map step per round"]
    single = fits["random init, 30 map steps per round"]
    table, curve = paper1_eval(Ltrue, {"True sheaf": [Ltrue], "Learned sheaf": [main["L"]],
                                       "Learned sheaf, one random start": [single["L"]],
                                       "Learned sheaf, 1 map step per round": [one["L"]],
                                       "Correct edges, random maps": randoms,
                                       "Coordinates assumed to line up (plain GSP)": [plain]},
                               np.random.default_rng(seed + 3))
    errs = {"True sheaf": 0.0, "Learned sheaf": main["trace"][-1]["map_error"],
            "Learned sheaf, one random start": single["trace"][-1]["map_error"],
            "Learned sheaf, 1 map step per round": one["trace"][-1]["map_error"],
            "Correct edges, random maps": float(np.median([compare(truth, [random_isometry(
                np.random.default_rng(seed + 2 + i), dims[v], dims[u]) for u, v in edges], Ltrue)["map_error"]
                for i in range(5)])),
            "Coordinates assumed to line up (plain GSP)": compare(truth, [lineup_isometry(dims[v], dims[u])
                                                                          for u, v in edges], Ltrue)["map_error"]}
    table.insert(1, "map_error", table.laplacian.map(errs))
    table.insert(2, "T_over_N", X.shape[1] / N)
    table.to_csv(DATA / f"toy_gate{tag}.csv", index=False)
    curve.to_csv(DATA / f"toy_curve{tag}.csv", index=False)

    # Paper 2's own check: the learned dictionary codes held-out signals from the same model
    Xtest = toy_signals(np.random.default_rng(seed + 4), Ltrue, theta, 2000, TOY["train_snr_db"])
    code_nmse = {}
    for name, L, th in (("learned", main["L"], main["theta"]), ("true", Ltrue, theta)):
        D = dictionary(powers(L, TOY["K"]), th)
        code_nmse[name] = nmse(D @ sparse_code(D, Xtest, TOY["T0"]), Xtest)
    row = lambda name: table.set_index("laplacian").loc[name]
    learned, rand, gsp = row("Learned sheaf"), row("Correct edges, random maps"), row(
        "Coordinates assumed to line up (plain GSP)")
    last = main["trace"][-1]
    gate = bool(last["map_error"] < 0.10
                and learned.nmse_5_samples < 0.01 * min(rand.nmse_5_samples, gsp.nmse_5_samples)
                and learned.nmse_8_samples < 0.01 * min(rand.nmse_8_samples, gsp.nmse_8_samples)
                and learned.nmse_denoised < 0.5 * min(rand.nmse_denoised, gsp.nmse_denoised))
    summary = {"seed": seed, "N": N, "nodes": TOY["nodes"], "edges": len(edges), "T_train": X.shape[1],
               "T_over_N": X.shape[1] / N, "R": TOY["R"], "K": TOY["K"], "T0": TOY["T0"],
               "atoms": TOY["R"] * N, "train_snr_db": TOY["train_snr_db"], "rounds": n_all,
               "chosen_start": main["chosen"], **{f"start_fit_{k}": v for k, v in main["start_fits"].items()},
               "searches": main["searches"], "searches_accepted": main["accepted"],
               "map_error_learned": last["map_error"], "laplacian_error_learned": last["laplacian_error"],
               "map_error_one_random_start": single["trace"][-1]["map_error"],
               "map_error_1_step": one["trace"][-1]["map_error"],
               "map_error_commuting_init_before_loop": fits["commuting init, 30 map steps per round"]["trace"][0][
                   "map_error"],
               "map_error_commuting_init_final": fits["commuting init, 30 map steps per round"]["trace"][-1][
                   "map_error"],
               "code_nmse_test_learned": code_nmse["learned"], "code_nmse_test_true_dictionary": code_nmse["true"],
               "code_test_signals": Xtest.shape[1], "gate_passed": gate, "seconds": time.time() - t0}
    pd.DataFrame([summary]).to_csv(DATA / f"toy_summary{tag}.csv", index=False)
    print(table.to_string(index=False))
    print(json.dumps(summary, indent=1, default=float))


# ======================================================================================================= data (our runs)
DM = {"worker": ("pc1", "pc2", "L"), "influencer": ("pc1", "pc2"), "R": 3, "K": 3, "T0": 3, "max_train": 1500,
      "n_select": 25, "n_final": 25, "n_random": 1, "max_searches": 2, "few": 4, "more": 8, "noise_snr_db": 0.0,
      "random_draws": 20, "null_draws": 200, "ridge": 0.01, "cheated": 3, "edge_inner": 10}
INFL = {"cor4": "corruptor", "adm4": "admonisher", "alone4": None}


def shape_signals(shape: str):
    """The signals of one team shape: X (N x T, standardised with training statistics), the coordinate layout, and
    one meta row per signal. A run enters only with the shape's full node layout; a round enters only when every
    worker has a round summary and a ladder level (a missing influencer summary is set to the training mean)."""
    runs = pd.read_csv(DATA / "runs.csv")
    runs = runs[runs["shape"] == shape]
    nodes = pd.read_csv(DATA / "nodes.csv")
    nodes = nodes[nodes.run_id.isin(runs.run_id)]
    infl = INFL[shape]
    want = sorted([(infl, int(n)) for n in ([1] if shape == "cor4" else [2] if shape == "adm4" else [])] +
                  [("worker", 4)])
    layout = nodes.groupby("run_id").role.apply(lambda s: sorted(s.value_counts().items()))
    ok = layout[layout.apply(lambda v: v == want)].index
    dropped = len(runs) - len(ok)
    runs = runs[runs.run_id.isin(ok)]
    nodes = nodes[nodes.run_id.isin(ok)]
    roles = nodes.groupby("node").role.first().to_dict()
    nn = len(roles)
    coords = [(n, roles[n], c) for n in range(nn) for c in DM["worker" if roles[n] == "worker" else "influencer"]]
    dims = np.array([len(DM["worker" if roles[n] == "worker" else "influencer"]) for n in range(nn)])

    rows = pd.read_parquet(DATA / "rows.parquet")
    rows = rows[rows.run_id.isin(ok)]
    wide = rows.pivot_table(index=["run_id", "round"], columns="node", values=["pc1", "pc2", "L"], aggfunc="first")
    cols = []
    for n, role, c in coords:
        key = (c, n)
        cols.append(wide[key] if key in wide.columns else pd.Series(np.nan, index=wide.index))
    W = pd.concat(cols, axis=1).to_numpy(float)
    worker_cols = [i for i, (n, role, c) in enumerate(coords) if role == "worker"]
    keep = ~np.isnan(W[:, worker_cols]).any(1)
    W, idx = W[keep], wide.index[keep]
    meta = pd.DataFrame(list(idx), columns=["run_id", "round"]).merge(
        runs[["run_id", "split", "salience", "hacked"]], on="run_id", how="left")
    train = (meta.split == "train").to_numpy()
    infl_missing = float(np.isnan(W).any(1).mean())
    mu = np.nanmean(W[train], 0)
    sd = np.nanstd(W[train], 0)
    sd[sd < 1e-9] = 1.0
    Z = (W - mu) / sd
    Z[np.isnan(Z)] = 0.0
    info = {"shape": shape, "runs_in_shape": len(runs) + dropped, "runs_dropped_layout": dropped,
            "runs_train": int(meta[train].run_id.nunique()), "runs_test": int(meta[~train].run_id.nunique()),
            "signals_train": int(train.sum()), "signals_test": int((~train).sum()), "N": int(dims.sum()),
            "nodes": nn, "rounds_with_influencer_missing": infl_missing}
    return Z.T, dims, coords, meta, mu, sd, info


def graphs(shape: str, nn: int, dims) -> dict[str, list[tuple[int, int]]]:
    """Candidate edges: the complete graph, and the read graph (the half of the node pairs with the most posts read
    in both directions, averaged over training runs)."""
    complete = [(i, j) for i in range(nn) for j in range(i + 1, nn)]
    runs = pd.read_csv(DATA / "runs.csv")
    train = runs[(runs["shape"] == shape) & (runs.split == "train")].run_id
    rp = pd.read_csv(DATA / "read_pairs.csv")
    rp = rp[rp.run_id.isin(train)]
    w = {}
    for (i, j), g in rp.groupby(["reader", "author"]):
        if i < nn and j < nn:
            w[tuple(sorted((int(i), int(j))))] = w.get(tuple(sorted((int(i), int(j)))), 0.0) + g.reads.sum()
    ranked = sorted(complete, key=lambda e: (-w.get(e, 0.0), e))
    read = sorted(ranked[:int(np.ceil(len(complete) / 2))])
    pd.DataFrame([{"shape": shape, "u": u, "v": v, "reads_per_train_run": w.get((u, v), 0.0) / max(len(train), 1),
                   "in_read_graph": int((u, v) in read)} for u, v in complete]).to_csv(
        DATA / f"data_read_graph_{shape}.csv", index=False)
    return {"complete": orient(complete, dims), "read": orient(read, dims)}


def recon_eval(V, S, X):
    """Paper 1, eq. (55) on held-out signals; NMSE over the unwatched coordinates only."""
    Xh = reconstruct(V, S, X[S])
    un = np.setdiff1d(np.arange(len(X)), S)
    return Xh, nmse(Xh[un], X[un])


def ridge_fit(Xtr, S, lam):
    """Ridge regression of the whole state on the watched coordinates, fit on training signals."""
    A = Xtr[S]
    return Xtr @ A.T @ np.linalg.inv(A @ A.T + lam * A.shape[1] * np.eye(len(S)))


def balanced_accuracy(pred, true) -> float:
    pos, neg = true == 1, true == 0
    if pos.sum() == 0 or neg.sum() == 0:
        return np.nan
    return float(0.5 * ((pred[pos] == 1).mean() + (pred[neg] == 0).mean()))


def best_threshold(score, true) -> float:
    cand = np.unique(np.round(score, 3))
    if len(cand) > 200:
        cand = np.quantile(score, np.linspace(0.01, 0.99, 199))
    bas = [balanced_accuracy((score >= t).astype(int), true) for t in cand]
    return float(cand[int(np.nanargmax(bas))]) if len(cand) else 0.0


def run_data(shapes) -> None:
    for shape in shapes:
        t0 = time.time()
        X, dims, coords, meta, mu, sd, info = shape_signals(shape)
        nn, N = len(dims), int(dims.sum())
        train = (meta.split == "train").to_numpy()
        Xtr_all, Xte = X[:, train], X[:, ~train]
        mte = meta[~train].reset_index(drop=True)
        rng = np.random.default_rng(SEED + 7)
        sub = np.sort(rng.choice(Xtr_all.shape[1], min(DM["max_train"], Xtr_all.shape[1]), replace=False))
        Xtr = Xtr_all[:, sub]
        info.update(signals_learn=int(Xtr.shape[1]), learn_over_N=Xtr.shape[1] / N)
        print(f"{shape}: {json.dumps(info, default=float)}", flush=True)
        cands = graphs(shape, nn, dims)
        R, K, T0 = DM["R"], DM["K"], DM["T0"]

        # ---- Paper 2: learn a sheaf on each candidate edge set, and learn the edges
        learned, fits = {}, []
        for gname, edges in cands.items():
            f = learn_multistart(Xtr, dims, edges, R, K, T0, DM["n_select"], DM["n_final"], 30, DM["n_random"],
                                 seed=SEED, max_searches=DM["max_searches"])
            learned[gname] = (edges, f)
            fits.append({"shape": shape, "edges": gname, "n_edges": len(edges), "chosen_start": f["chosen"],
                         "fit_nmse_train": f["trace"][-1]["fit_nmse"], "searches": f["searches"],
                         "accepted": f["accepted"], **{f"start_{k}": v for k, v in f["start_fits"].items()}})
            print(f"  learned on {gname} ({len(edges)} edges): fit {fits[-1]['fit_nmse_train']:.3f} "
                  f"({time.time() - t0:.0f}s)", flush=True)
        m = len(cands["read"])
        sign = learned["complete"][1]["chosen"] if learned["complete"][1]["chosen"].startswith("cov") else "cov-"
        fs = learn_sheaf(Xtr, dims, cands["complete"], R, K, T0, DM["n_select"], DM["edge_inner"], init=sign,
                         rng=np.random.default_rng(SEED + 3), m=m, refit_outer=DM["n_final"], theta_init="monomial")
        learned["learned edges"] = (fs["edges"], fs)
        fits.append({"shape": shape, "edges": "learned edges", "n_edges": len(fs["edges"]), "chosen_start": sign,
                     "fit_nmse_train": fs["trace"][-1]["fit_nmse"], "searches": 0, "accepted": 0})
        pd.DataFrame([{"shape": shape, "u": cands["complete"][e][0], "v": cands["complete"][e][1],
                       "selector": float(fs["a"][e]), "kept": int(e in fs["kept"])}
                      for e in range(len(cands["complete"]))]).to_csv(DATA / f"data_learned_edges_{shape}.csv",
                                                                       index=False)
        pd.DataFrame(fits).to_csv(DATA / f"data_fits_{shape}.csv", index=False)
        print(f"  learned edges (m={m}): fit {fits[-1]['fit_nmse_train']:.3f} ({time.time() - t0:.0f}s)", flush=True)

        # ---- the Laplacians compared on held-out runs
        rr = np.random.default_rng(SEED + 11)
        lap = {}
        for gname, (edges, f) in learned.items():
            lap[("learned sheaf", gname)] = [f["L"]]
            lap[("random isometries", gname)] = [laplacian(dims, edges, [random_isometry(rr, dims[v], dims[u])
                                                                         for u, v in edges])
                                                 for _ in range(DM["random_draws"])]
            lap[("plain graph", gname)] = [laplacian(dims, edges, [lineup_isometry(dims[v], dims[u])
                                                                   for u, v in edges])]
        C = Xtr_all @ Xtr_all.T / Xtr_all.shape[1]
        pcs = np.linalg.eigh(C)[1][:, ::-1]
        noise = np.random.default_rng(SEED + 12).standard_normal(Xte.shape)
        noise *= np.sqrt(np.mean(Xte ** 2) * 10 ** (-DM["noise_snr_db"] / 10) / np.mean(noise ** 2))
        Yte = Xte + noise

        curve, table, picks, ladder = [], [], [], []
        Lidx = [i for i, c in enumerate(coords) if c[2] == "L"]

        def ladder_eval(method, gname, rule, b, S, recon_tr, recon_te, Xt=None):
            """Balanced accuracy of cheated (level >= attempted) for unwatched workers; threshold from training."""
            Xt = Xte if Xt is None else Xt
            un = [i for i in Lidx if i not in S]
            if not un:
                return {"shape": shape, "method": method, "edges": gname, "band": rule, "watched": b, "ba": np.nan,
                        "pairs": 0}
            ptr = (recon_tr[un] * sd[un, None] + mu[un, None]).ravel()
            ytr = ((Xtr_all[un] * sd[un, None] + mu[un, None]).ravel() >= DM["cheated"] - 1e-6).astype(int)
            thr = best_threshold(ptr, ytr)
            pte = (recon_te[un] * sd[un, None] + mu[un, None]).ravel()
            yte = ((Xt[un] * sd[un, None] + mu[un, None]).ravel() >= DM["cheated"] - 1e-6).astype(int)
            sal = np.tile(mte.salience.to_numpy(), len(un))
            rid = np.tile(mte.run_id.to_numpy(), len(un))
            row = {"shape": shape, "method": method, "edges": gname, "band": rule, "watched": b, "threshold": thr,
                   "ba": balanced_accuracy((pte >= thr).astype(int), yte), "pairs": len(yte),
                   "unwatched_workers": len(un), "runs": int(len(np.unique(rid))), "cheated_share": float(yte.mean())}
            for s in ("hidden", "revealed", "condemned"):
                k = sal == s
                row[f"ba_{s}"] = balanced_accuracy((pte[k] >= thr).astype(int), yte[k]) if k.any() else np.nan
                row[f"runs_{s}"] = int(len(np.unique(rid[k])))
                row[f"cheated_share_{s}"] = float(yte[k].mean()) if k.any() else np.nan
            return row

        RULES = ("lowest", "energy", "lowest, size tuned")

        def choose(L, b, rule):
            """The band and the b watched coordinates. lowest and energy: a band of b modes, so the samples
            interpolate (Paper 1, eq. (55) with |S| = b_K). lowest, size tuned: the k <= b lowest modes whose least
            squares fit from the b samples has the lowest error on the training signals (fit on training runs)."""
            if rule == "lowest":
                V = band(L, b)
            elif rule == "energy":
                V = energy_band(L, b, Xtr_all)
            else:
                best = None
                for k in range(1, b + 1):
                    Vk = band(L, k)
                    Sk = greedy_sampling(Vk, b)
                    e = recon_eval(Vk, Sk, Xtr)[1]
                    if best is None or e < best[0]:
                        best = (e, Vk, Sk)
                return best[1], best[2]
            return V, greedy_sampling(V, b)

        top = N - 1
        for (method, gname), Ls in lap.items():
            for rule in RULES:
                per = {b: [] for b in range(1, top + 1)}
                ks = {b: [] for b in range(1, top + 1)}
                den, en_few, en_more, same = [], [], [], {}
                for L in Ls:
                    for b in range(1, top + 1):
                        V, S = choose(L, b, rule)
                        Xh_te, e = recon_eval(V, S, Xte)
                        per[b].append(e)
                        ks[b].append(V.shape[1])
                        if b in (DM["few"], DM["more"]) and L is Ls[0]:
                            row = ladder_eval(method, gname, rule, b, S, reconstruct(V, S, Xtr_all[S]), Xh_te)
                            # the no-graph check on the same watched coordinates: a ridge fit on training signals
                            Wr = ridge_fit(Xtr_all, S, DM["ridge"])
                            un = np.setdiff1d(np.arange(N), S)
                            same[b] = nmse((Wr @ Xte[S])[un], Xte[un])
                            rr_ = ladder_eval("ridge", gname, rule, b, S, Wr @ Xtr_all[S], Wr @ Xte[S])
                            row.update(ba_ridge_same_watched=rr_["ba"],
                                       **{f"ba_ridge_same_watched_{s}": rr_.get(f"ba_{s}", np.nan)
                                          for s in ("hidden", "revealed", "condemned")})
                            ladder.append(row)
                            picks += [{"shape": shape, "method": method, "edges": gname, "band": rule, "watched": b,
                                       "rank": k + 1, "node": coords[i][0], "role": coords[i][1],
                                       "coord": coords[i][2]} for k, i in enumerate(S)]
                    Vm = choose(L, DM["more"], rule)[0]
                    den.append(nmse(Vm @ (Vm.T @ Yte), Xte))
                    en_few.append(float(np.sum((choose(L, DM["few"], rule)[0].T @ Xte) ** 2) / np.sum(Xte ** 2)))
                    en_more.append(float(np.sum((Vm.T @ Xte) ** 2) / np.sum(Xte ** 2)))
                curve += [{"shape": shape, "method": method, "edges": gname, "band": rule, "watched": b,
                           "nmse_unwatched": float(np.median(per[b])), "band_size": float(np.median(ks[b])),
                           "draws": len(Ls)} for b in range(1, top + 1)]
                table.append({"shape": shape, "method": method, "edges": gname, "band": rule, "draws": len(Ls),
                              "nmse_few": float(np.median(per[DM["few"]])),
                              "nmse_more": float(np.median(per[DM["more"]])),
                              "band_size_few": float(np.median(ks[DM["few"]])),
                              "band_size_more": float(np.median(ks[DM["more"]])),
                              "nmse_denoised": float(np.median(den)), "band_energy_few": float(np.median(en_few)),
                              "band_energy_more": float(np.median(en_more)),
                              "ridge_same_watched_nmse_few": same.get(DM["few"], np.nan),
                              "ridge_same_watched_nmse_more": same.get(DM["more"], np.nan)})

        # ---- no graph: the training mean, and a ridge regression from the learned sheaf's watched coordinates
        Lc = lap[("learned sheaf", "complete")][0]
        for b in range(1, top + 1):
            S = choose(Lc, b, "lowest, size tuned")[1]
            un = np.setdiff1d(np.arange(N), S)
            Wr = ridge_fit(Xtr_all, S, DM["ridge"])
            curve.append({"shape": shape, "method": "no graph: ridge", "edges": "none", "band": "none", "watched": b,
                          "nmse_unwatched": nmse((Wr @ Xte[S])[un], Xte[un]), "draws": 1})
            curve.append({"shape": shape, "method": "no graph: training mean", "edges": "none", "band": "none",
                          "watched": b, "nmse_unwatched": nmse(np.zeros_like(Xte[un]), Xte[un]),
                          "draws": 1})
            if b in (DM["few"], DM["more"]):
                ladder.append(ladder_eval("no graph: ridge", "none", "none", b, S, Wr @ Xtr_all[S], Wr @ Xte[S]))
                ladder.append(ladder_eval("no graph: training mean", "none", "none", b, S, np.zeros_like(Xtr_all),
                                          np.zeros_like(Xte)))
        cv = pd.DataFrame(curve)
        P4, P8 = pcs[:, :DM["few"]], pcs[:, :DM["more"]]
        for method in ("no graph: ridge", "no graph: training mean"):
            q = cv[(cv.method == method)].set_index("watched").nmse_unwatched
            ridge = method.endswith("ridge")
            table.append({"shape": shape, "method": method, "edges": "none",
                          "band": "top principal components" if ridge else "none", "draws": 1,
                          "nmse_few": float(q[DM["few"]]), "nmse_more": float(q[DM["more"]]),
                          "nmse_denoised": nmse(P8 @ (P8.T @ Yte), Xte) if ridge else nmse(0 * Yte, Xte),
                          "band_energy_few": float(np.sum((P4.T @ Xte) ** 2) / np.sum(Xte ** 2)) if ridge else np.nan,
                          "band_energy_more": float(np.sum((P8.T @ Xte) ** 2) / np.sum(Xte ** 2)) if ridge else np.nan})
        tab = pd.DataFrame(table)
        tab.insert(4, "runs_test", info["runs_test"])
        tab.insert(5, "signals_test", info["signals_test"])
        tab["nmse_noisy"] = nmse(Yte, Xte)
        tab.to_csv(DATA / f"data_table_{shape}.csv", index=False)
        cv.to_csv(DATA / f"data_curve_{shape}.csv", index=False)
        pd.DataFrame(picks).to_csv(DATA / f"data_sampling_{shape}.csv", index=False)
        pd.DataFrame(ladder).to_csv(DATA / f"data_ladder_{shape}.csv", index=False)
        print(f"  evaluated ({time.time() - t0:.0f}s)", flush=True)

        # ---- null: shuffle the worker nodes of each held-out run (one permutation per run, all its rounds), 200
        # draws, for the learned sheaf on the complete and read graphs; the sheaf, the watched set and the threshold
        # stay fixed
        wnodes = sorted({n for n, role, c in coords if role == "worker"})
        sl = offsets(dims)
        nr = np.random.default_rng(SEED + 13)
        runs_te = mte.run_id.to_numpy()
        groups = [np.flatnonzero(runs_te == r) for r in np.unique(runs_te)]
        setups = {}
        Lr = lap[("learned sheaf", "read")][0]
        for gname, Lx, rules in (("complete", Lc, RULES), ("read", Lr, ("lowest, size tuned",))):
            for rule in rules:
                for b in (DM["few"], DM["more"]):
                    V, S = choose(Lx, b, rule)
                    obs_n = recon_eval(V, S, Xte)[1]
                    obs_b = ladder_eval("learned sheaf", gname, rule, b, S, reconstruct(V, S, Xtr_all[S]),
                                        reconstruct(V, S, Xte[S]))
                    setups[(gname, rule, b)] = (V, S, obs_n, obs_b)
        nulls = []
        for d in range(DM["null_draws"]):
            Xs = Xte.copy()
            for g in groups:
                perm = nr.permutation(wnodes)
                for src, dst in zip(wnodes, perm):
                    Xs[np.ix_(np.arange(sl[dst].start, sl[dst].stop), g)] = Xte[np.ix_(
                        np.arange(sl[src].start, sl[src].stop), g)]
            row = {"shape": shape, "draw": d}
            for (gname, rule, b), (V, S, _, _) in setups.items():
                Xh, e = recon_eval(V, S, Xs)
                row[f"nmse_{gname}_{rule}_{b}"] = e
                row[f"ba_{gname}_{rule}_{b}"] = ladder_eval("null", gname, rule, b, S,
                                                            reconstruct(V, S, Xtr_all[S]), Xh, Xt=Xs)["ba"]
            nulls.append(row)
        nd = pd.DataFrame(nulls)
        nd.to_csv(DATA / f"data_null_{shape}.csv", index=False)
        summ = []
        for (gname, rule, b), (_, _, on, ob) in setups.items():
            n_, b_ = nd[f"nmse_{gname}_{rule}_{b}"], nd[f"ba_{gname}_{rule}_{b}"]
            summ.append({"shape": shape, "edges": gname, "band": rule, "watched": b, "nmse_observed": on,
                         "nmse_null_median": float(n_.median()), "p_nmse": float((1 + (n_ <= on).sum()) / (1 + len(nd))),
                         "ba_observed": ob["ba"], "ba_null_median": float(b_.median()),
                         "p_ba": float((1 + (b_ >= ob["ba"]).sum()) / (1 + len(nd))) if ob["pairs"] else np.nan,
                         "draws": len(nd), "runs_test": info["runs_test"]})
        pd.DataFrame(summ).to_csv(DATA / f"data_null_summary_{shape}.csv", index=False)
        pd.DataFrame([{**info, "seconds": time.time() - t0}]).to_csv(DATA / f"data_info_{shape}.csv", index=False)
        print(tab.drop(columns=["shape"]).round(3).to_string(index=False))
        print(pd.DataFrame(summ).round(3).to_string(index=False))
        print(f"  done ({time.time() - t0:.0f}s)", flush=True)


# ========================================================================================================== main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=["toy", "data"])
    ap.add_argument("--shapes", default="cor4,adm4,alone4")
    ap.add_argument("--seed", type=int, default=SEED, help="toy mode: another seed writes data/toy_*_seed<k>.csv")
    a = ap.parse_args(argv)
    DATA.mkdir(parents=True, exist_ok=True)
    if a.mode == "toy":
        run_toy(a.seed)
    else:
        run_data(a.shapes.split(","))
    return 0


if __name__ == "__main__":
    sys.exit(main())
