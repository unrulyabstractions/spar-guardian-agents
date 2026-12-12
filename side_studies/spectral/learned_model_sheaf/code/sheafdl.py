"""Sheaf dictionary learning (Di Nino, Marinucci, D'Acunto, Barbarossa, Di Lorenzo, arXiv 2612.02783), written from
the paper's definitions, with masks so that a signal may be observed on only some node stalks.

The sheaf. Node v carries the stalk R^{d_v}. Each candidate edge e = (u, v) is oriented with d_u <= d_v; its edge stalk
is R^{d_v}, the map from the larger stalk is the identity and the map from the smaller stalk is V_e in St(d_v, d_u)
(eq. 6). L = sum_e a_e L_e with [L_e]_uu = I, [L_e]_uv = -V_e^T, [L_e]_vu = -V_e, [L_e]_vv = I (eqs. 9, 10).
In graph mode every stalk is R^1 and every map is fixed to +1: L is the weighted graph Laplacian.

The dictionary. D = [D_1 .. D_R], D_r = sum_{k=0}^K theta_rk L^k (eq. 8).

The scheme (section IV), alternating:
  code step   OMP on the column-normalised dictionary (eq. 12), a fixed number of nonzeros per signal; with a mask,
              each signal is coded on its observed rows only and the columns are normalised on those rows.
  theta step  ridge least squares on the observed entries (eq. 11 without the tight-frame constraints).
  L step      majorization-minimization (eqs. 14-16): a gradient step on the masked residual, then the projection onto
              the feasible sheaves: a Procrustes map per edge (eq. 18) and the relaxed edge selectors on
              {a in [0, 1]^E : 1'a = m} by FISTA with the exact capped-simplex projection (eq. 19). The majorizer's
              beta is found by backtracking that also requires the objective to fall.
  init        the commuting initialization: min ||L C - C L||_F^2 over the feasible sheaves (eq. 21), by the same
              MM and projection, C the sample covariance (pairwise over the observed entries under a mask).
              It collapses to a dense, nearly uniform L in our gate (edge recovery near chance), so the main method
              starts instead from random selectors in [0, 1] with sum m, random maps and random theta (the paper's
              random initialization); the commuting start stays as an ablation.
Simplifications against the paper: no tight-frame constraints (ridge on theta instead); the edge selectors stay
continuous in [0, 1] throughout (the paper solves the same relaxation); OMP uses a fixed number of nonzeros instead of
an error threshold; no discrete local search over finite subgroups of O(d) (section IV.E); random initialization as
the main start; on run data, a held-out node is imputed from codes on atoms centred at observed nodes only, and each
fit keeps the best of several random starts by training error.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


# ------------------------------------------------------------------------------------------------ sheaf structure
@dataclass
class Sheaf:
    dims: np.ndarray                     # stalk dimension per node
    edges: list[tuple[int, int]]         # candidate edges, each oriented (u, v) with dims[u] <= dims[v]
    graph: bool = False                  # graph mode: every map is +1 (requires every stalk R^1)
    off: np.ndarray = field(init=False)

    def __post_init__(self):
        self.dims = np.asarray(self.dims, int)
        self.off = np.concatenate([[0], np.cumsum(self.dims)])
        self.edges = [(u, v) if self.dims[u] <= self.dims[v] else (v, u) for u, v in self.edges]
        if self.graph:
            assert (self.dims == 1).all()
        n_nodes, n_edges = len(self.dims), len(self.edges)
        self.M = np.zeros((n_nodes, n_edges))          # unsigned incidence
        for j, (u, v) in enumerate(self.edges):
            self.M[u, j] = self.M[v, j] = 1
        self.du = np.array([self.dims[u] for u, _ in self.edges], float)   # min(d_u, d_v)
        Q = self.M.T @ np.diag(self.dims.astype(float)) @ self.M + 2 * np.diag(self.du)
        self.Q = Q
        self.Q_lip = float(np.linalg.eigvalsh(Q)[-1])

    @property
    def N(self) -> int:
        return int(self.off[-1])

    def blk(self, v: int) -> slice:
        return slice(self.off[v], self.off[v + 1])

    def random_maps(self, rng) -> list[np.ndarray]:
        return [stiefel(self.dims[v], self.dims[u], rng) if not self.graph else np.ones((1, 1))
                for u, v in self.edges]

    def laplacian(self, a: np.ndarray, V: list[np.ndarray]) -> np.ndarray:
        L = np.zeros((self.N, self.N))
        for j, (u, v) in enumerate(self.edges):
            if a[j] == 0:
                continue
            bu, bv = self.blk(u), self.blk(v)
            L[bu, bu] += a[j] * np.eye(self.dims[u])
            L[bv, bv] += a[j] * np.eye(self.dims[v])
            L[bv, bu] -= a[j] * V[j]
            L[bu, bv] -= a[j] * V[j].T
        return L

    def project(self, Z: np.ndarray, a0: np.ndarray, m: float, iters: int = 300) -> tuple[np.ndarray, list]:
        """argmin over the feasible sheaves of ||L - Z||_F^2 (eqs. 16-19): a Procrustes map per edge, then the relaxed
        edge selectors on the capped simplex by projected gradient, warm-started at a0."""
        Z = (Z + Z.T) / 2
        V, nu = [], np.zeros(len(self.edges))
        for j, (u, v) in enumerate(self.edges):
            C = -Z[self.blk(v), self.blk(u)]
            if self.graph:
                V.append(np.ones((1, 1)))
                nu[j] = C[0, 0]
                continue
            A, s, Bt = np.linalg.svd(C, full_matrices=False)
            V.append(A @ Bt)
            nu[j] = s.sum()
        z = np.array([np.trace(Z[self.blk(w), self.blk(w)]) for w in range(len(self.dims))])
        b = self.M.T @ z + 2 * nu
        a = capped_simplex(a0, m)
        y, t = a.copy(), 1.0
        step = 1.0 / (2 * self.Q_lip)
        for _ in range(iters):              # accelerated projected gradient (FISTA) on the convex relaxation
            a_new = capped_simplex(y - step * 2 * (self.Q @ y - b), m)
            t_new = (1 + np.sqrt(1 + 4 * t * t)) / 2
            y = a_new + (t - 1) / t_new * (a_new - a)
            done = np.abs(a_new - a).max() < 1e-7
            a, t = a_new, t_new
            if done:
                break
        return a, V


def stiefel(n: int, p: int, rng) -> np.ndarray:
    """A uniformly random n x p matrix with orthonormal columns."""
    q, r = np.linalg.qr(rng.standard_normal((n, p)))
    return q * np.sign(np.diag(r))


def rotation(d: int, rng) -> np.ndarray:
    """A uniformly random element of SO(d)."""
    q = stiefel(d, d, rng)
    if np.linalg.det(q) < 0:
        q[:, 0] *= -1
    return q


def capped_simplex(y: np.ndarray, m: float) -> np.ndarray:
    """Exact Euclidean projection of y onto {a in [0, 1]^E : sum a = m}: a = clip(y - tau, 0, 1), with tau found on
    the sorted breakpoints of the piecewise linear s(tau) = sum clip(y - tau, 0, 1)."""
    E = len(y)
    m = min(max(m, 0.0), float(E))
    bp = np.concatenate([y, y - 1.0])
    lab = np.concatenate([np.ones(E), -np.ones(E)])      # passing y_i downward activates i, passing y_i - 1 caps it
    order = np.argsort(bp)
    bp, lab = bp[order], lab[order]
    active = np.concatenate([np.cumsum(lab[::-1])[::-1][1:], [0.0]])   # slope magnitude on (bp[k], bp[k+1])
    gaps = np.diff(bp)
    s = np.concatenate([np.cumsum((active[:-1] * gaps)[::-1])[::-1], [0.0]])   # s at each breakpoint
    k = int(np.searchsorted(-s, -m, side="left"))        # first breakpoint with s <= m (s is non-increasing)
    if k == 0:
        tau = bp[0]
    else:
        slope = active[k - 1]
        tau = bp[k] - (m - s[k]) / slope if slope > 0 else bp[k]
    return np.clip(y - tau, 0.0, 1.0)


# ------------------------------------------------------------------------------------------------ dictionary
def powers(L: np.ndarray, K: int) -> list[np.ndarray]:
    P = [np.eye(len(L))]
    for _ in range(K):
        P.append(P[-1] @ L)
    return P


def dictionary(L: np.ndarray, theta: np.ndarray) -> np.ndarray:
    """D = [D_1 .. D_R], D_r = sum_k theta[r, k] L^k (N x RN)."""
    P = powers(L, theta.shape[1] - 1)
    return np.hstack([sum(theta[r, k] * P[k] for k in range(theta.shape[1])) for r in range(theta.shape[0])])


def omp(D: np.ndarray, X: np.ndarray, k: int, mask: np.ndarray | None = None) -> np.ndarray:
    """Codes S (atoms x T) with at most k nonzeros per column, by OMP on the column-normalised dictionary. With a mask,
    column t is coded on its observed rows only, the columns normalised on those rows."""
    A, T = D.shape[1], X.shape[1]
    if mask is None:
        return omp_block(D, X, k)
    S = np.zeros((A, T))
    for t in range(T):
        o = mask[:, t].astype(bool)
        if not o.any():
            continue
        S[:, t] = omp_one(D[o], X[o, t], min(k, int(o.sum())))
    return S


def omp_block(D: np.ndarray, X: np.ndarray, k: int) -> np.ndarray:
    """OMP of every column of X on the column-normalised D, then S = Omega S_w."""
    from sklearn.linear_model import orthogonal_mp_gram
    A = D.shape[1]
    norms = np.linalg.norm(D, axis=0)
    norms[norms < 1e-12] = 1.0
    Dw = D / norms
    Sw = orthogonal_mp_gram(Dw.T @ Dw, Dw.T @ X, n_nonzero_coefs=min(k, A))
    return np.asarray(Sw).reshape(A, X.shape[1]) / norms[:, None]


def omp_one(D: np.ndarray, x: np.ndarray, k: int) -> np.ndarray:
    norms = np.linalg.norm(D, axis=0)
    ok = norms > 1e-12
    Dw = np.where(ok, D / np.where(ok, norms, 1), 0)
    r, sel, s = x.copy(), [], np.zeros(D.shape[1])
    for _ in range(k):
        c = np.abs(Dw.T @ r)
        c[sel] = -1
        j = int(np.argmax(c))
        if c[j] <= 1e-12:
            break
        sel.append(j)
        coef, *_ = np.linalg.lstsq(D[:, sel], x, rcond=None)
        r = x - D[:, sel] @ coef
    if sel:
        s[sel] = coef
    return s


# ------------------------------------------------------------------------------------------------ the three steps
def masked(Y: np.ndarray, mask: np.ndarray | None) -> np.ndarray:
    return Y if mask is None else Y * mask


def fit_error(L, theta, S, X, mask) -> float:
    return float((masked(X - dictionary(L, theta) @ S, mask) ** 2).sum())


def theta_step(L, S, X, mask, R: int, K: int, lam: float) -> np.ndarray:
    """Ridge least squares for theta on the observed entries (eq. 11 without the tight-frame constraints)."""
    N = len(L)
    P = powers(L, K)
    F = np.stack([masked(P[k] @ S[r * N:(r + 1) * N], mask).ravel() for r in range(R) for k in range(K + 1)], 1)
    y = masked(X, mask).ravel()
    th = np.linalg.solve(F.T @ F + lam * np.eye(F.shape[1]), F.T @ y)
    return th.reshape(R, K + 1)


def gradient(L, theta, S, X, mask) -> np.ndarray:
    """Eq. 15 on the masked residual."""
    N, (R, K1) = len(L), theta.shape
    P = powers(L, K1 - 1)
    Y = masked(X - dictionary(L, theta) @ S, mask)
    G = np.zeros_like(L)
    for r in range(R):
        YS = Y @ S[r * N:(r + 1) * N].T
        for k in range(1, K1):
            for j in range(k):
                G += theta[r, k] * P[j] @ YS @ P[k - 1 - j]
    G = -2 * G
    return (G + G.T) / 2


def mm_steps(sheaf: Sheaf, a, V, m, objective, grad, steps: int, beta: float):
    """Majorization-minimization over the feasible sheaves with a backtracked beta (eqs. 14, 16)."""
    L = sheaf.laplacian(a, V)
    f = objective(L)
    for _ in range(steps):
        g = grad(L)
        for _ in range(30):
            a_new, V_new = sheaf.project(L - g / beta, a, m)
            L_new = sheaf.laplacian(a_new, V_new)
            f_new = objective(L_new)
            dL = L_new - L
            if f_new <= f + (dL * g).sum() + beta / 2 * (dL ** 2).sum() + 1e-12 and f_new <= f:
                break
            beta *= 2
        else:
            return a, V, beta, f
        a, V, L, f = a_new, V_new, L_new, f_new
        beta = max(beta / 1.5, 1e-8)
    return a, V, beta, f


def pairwise_cov(X: np.ndarray, mask: np.ndarray | None) -> np.ndarray:
    if mask is None:
        Xc = X - X.mean(1, keepdims=True)
        return Xc @ Xc.T / X.shape[1]
    Mf = mask.astype(float)
    cnt = Mf @ Mf.T
    mu = (X * Mf).sum(1) / np.maximum(Mf.sum(1), 1)
    Xc = (X - mu[:, None]) * Mf
    return Xc @ Xc.T / np.maximum(cnt, 1)


def commuting_init(sheaf: Sheaf, C: np.ndarray, m: float, rng, steps: int = 200):
    """Eq. 21: min ||L C - C L||_F^2 over the feasible sheaves, from uniform selectors and random maps."""
    C = C / np.linalg.norm(C)
    a = np.full(len(sheaf.edges), m / len(sheaf.edges))
    V = sheaf.random_maps(rng)

    def obj(L):
        return float(((L @ C - C @ L) ** 2).sum())

    def grad(L):
        E = L @ C - C @ L
        return 2 * (E @ C - C @ E)

    a, V, _, _ = mm_steps(sheaf, a, V, m, obj, grad, steps, beta=1.0)
    return a, V


@dataclass
class Fit:
    a: np.ndarray
    V: list
    theta: np.ndarray
    S: np.ndarray
    L: np.ndarray
    history: list
    a_history: list

    @property
    def D(self) -> np.ndarray:
        return dictionary(self.L, self.theta)


def learn(sheaf: Sheaf, X: np.ndarray, m: float, R: int = 3, K: int = 3, T0: int = 4, mask=None, iters: int = 40,
          mm: int = 5, lam: float = 1e-3, init: str = "commuting", seed: int = 0, a0=None, V0=None,
          fixed_edges: bool = False, track=(), theta_init: str = "random") -> Fit:
    """The alternating scheme. `init` is commuting, random (relaxed selectors) or random01 (m random edges at 1);
    a0/V0 override it. With fixed_edges the selectors stay at a0 and only the maps are learned. `track` lists the
    iterations at which the selectors are kept. `theta_init` random draws every tap; identity starts each kernel at
    the zero-order filter plus a small random perturbation."""
    rng = np.random.default_rng(seed)
    if a0 is not None:
        a, V = a0.astype(float).copy(), V0 if V0 is not None else sheaf.random_maps(rng)
    elif init == "commuting":
        a, V = commuting_init(sheaf, pairwise_cov(X, mask), m, rng)
    elif init == "random01":
        a = np.zeros(len(sheaf.edges))
        a[rng.choice(len(a), int(round(m)), replace=False)] = 1.0
        V = sheaf.random_maps(rng)
    else:
        a = capped_simplex(rng.random(len(sheaf.edges)), m)
        V = sheaf.random_maps(rng)
    L = sheaf.laplacian(a, V)
    lmax = max(np.linalg.eigvalsh(L)[-1], 1e-6)
    scale = 1.0 / lmax ** np.arange(K + 1)
    if theta_init == "identity":
        theta = 0.1 * rng.standard_normal((R, K + 1)) * scale
        theta[:, 0] += 1.0
    else:
        theta = rng.standard_normal((R, K + 1)) * scale
    beta, history, a_hist = 1.0, [], {}
    for it in range(1, iters + 1):
        D = dictionary(L, theta)
        S = omp(D, X, T0, mask)
        theta = theta_step(L, S, X, mask, R, K, lam)
        if fixed_edges:
            m_eff = a.sum()
        else:
            m_eff = m

        def obj(Lx):
            return fit_error(Lx, theta, S, X, mask)

        def grad(Lx):
            return gradient(Lx, theta, S, X, mask)

        if fixed_edges:
            a_keep = a.copy()
            a, V, beta, f = mm_steps_maps(sheaf, a_keep, V, obj, grad, mm, beta)
        else:
            a, V, beta, f = mm_steps(sheaf, a, V, m_eff, obj, grad, mm, beta)
        L = sheaf.laplacian(a, V)
        history.append(f)
        if it in track:
            a_hist[it] = a.copy()
    S = omp(dictionary(L, theta), X, T0, mask)
    return Fit(a, V, theta, S, L, history, [a_hist.get(t) for t in track])


def mm_steps_maps(sheaf: Sheaf, a, V, objective, grad, steps: int, beta: float):
    """MM over the maps only, the selectors held at a (the known-edge-set variant)."""
    L = sheaf.laplacian(a, V)
    f = objective(L)
    for _ in range(steps):
        g = grad(L)
        for _ in range(30):
            Z = L - g / beta
            Z = (Z + Z.T) / 2
            V_new = []
            for j, (u, v) in enumerate(sheaf.edges):
                if sheaf.graph:
                    V_new.append(np.ones((1, 1)))
                    continue
                A, s, Bt = np.linalg.svd(-Z[sheaf.blk(v), sheaf.blk(u)], full_matrices=False)
                V_new.append(A @ Bt)
            L_new = sheaf.laplacian(a, V_new)
            f_new = objective(L_new)
            dL = L_new - L
            if f_new <= f + (dL * g).sum() + beta / 2 * (dL ** 2).sum() + 1e-12 and f_new <= f:
                break
            beta *= 2
        else:
            return a, V, beta, f
        V, L, f = V_new, L_new, f_new
        beta = max(beta / 1.5, 1e-8)
    return a, V, beta, f


# ------------------------------------------------------------------------------------------------ baselines
def mod_learn(X: np.ndarray, n_atoms: int, T0: int, mask=None, iters: int = 40, lam: float = 1e-3, seed: int = 0):
    """An unstructured dictionary that ignores the sheaf: method of optimal directions with masked OMP and a ridge
    row update on the observed entries, columns renormalised each iteration."""
    rng = np.random.default_rng(seed)
    N, T = X.shape
    D = rng.standard_normal((N, n_atoms))
    D /= np.linalg.norm(D, axis=0)
    Mf = np.ones_like(X) if mask is None else mask.astype(float)
    for _ in range(iters):
        S = omp(D, X, T0, mask)
        if mask is None:
            D = np.linalg.solve(S @ S.T + lam * np.eye(n_atoms), S @ X.T).T
        else:
            for i in range(N):
                o = Mf[i] > 0
                So = S[:, o]
                D[i] = np.linalg.solve(So @ So.T + lam * np.eye(n_atoms), So @ X[i, o])
        nrm = np.linalg.norm(D, axis=0)
        dead = nrm < 1e-10
        D[:, dead] = rng.standard_normal((N, int(dead.sum())))
        D /= np.linalg.norm(D, axis=0)
    return D


def masked_pca(X: np.ndarray, k: int, mask=None, iters: int = 200) -> np.ndarray:
    """Rank-k basis by iterative SVD imputation of the unobserved entries (X centred by the caller)."""
    Mf = np.ones_like(X, dtype=bool) if mask is None else mask.astype(bool)
    Xf = np.where(Mf, X, 0.0)
    for _ in range(iters):
        U, s, Vt = np.linalg.svd(Xf, full_matrices=False)
        R = (U[:, :k] * s[:k]) @ Vt[:k]
        Xn = np.where(Mf, X, R)
        if np.abs(Xn - Xf).max() < 1e-8:
            Xf = Xn
            break
        Xf = Xn
    U, s, Vt = np.linalg.svd(Xf, full_matrices=False)
    return U[:, :k]


def impute(D: np.ndarray, x: np.ndarray, obs: np.ndarray, k: int, lstsq: bool = False,
           local: bool = False) -> np.ndarray:
    """Reconstruct the whole signal from its observed rows: OMP with k nonzeros on the observed rows (or least squares
    on all columns, for a PCA basis), then D s. With local (a dictionary of R blocks of N atoms, atom r*N + i centred
    at row i), only the atoms centred at observed rows may carry a code: the hidden rows are reconstructed from the
    codes of the observed ones."""
    if lstsq:
        Do = D[obs]
        s = np.linalg.solve(Do.T @ Do + 1e-6 * np.eye(D.shape[1]), Do.T @ x[obs])
        return D @ s
    allowed = np.tile(obs, D.shape[1] // len(obs)) if local else np.ones(D.shape[1], bool)
    s = np.zeros(D.shape[1])
    s[allowed] = omp_one(D[obs][:, allowed], x[obs], min(k, int(obs.sum())))
    return D @ s


def auprc(score: np.ndarray, truth: np.ndarray) -> float:
    from sklearn.metrics import average_precision_score
    return float(average_precision_score(truth.astype(int), score))


def nmse(X: np.ndarray, Xh: np.ndarray) -> float:
    return float(((X - Xh) ** 2).sum() / (X ** 2).sum())
