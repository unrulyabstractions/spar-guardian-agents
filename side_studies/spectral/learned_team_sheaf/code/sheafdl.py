"""Sheaf dictionary learning (Di Nino, Marinucci, D'Acunto, Barbarossa, Di Lorenzo, arXiv 2612.02783), written from the
paper's definitions.

Sheaf. Node v carries the stalk R^{d_v}. Each candidate edge e = (u, v) is oriented from the smaller stalk to the larger
(d_u <= d_v), its edge stalk is R^{d_v}, and its restriction maps are F_{v<e} = I and F_{u<e} = V_e in St(d_v, d_u)
(eq. 6). With edge selectors a_e, L = sum_e a_e L_e and L_e = (E_u V_e^T - E_v)(V_e E_u^T - E_v^T) (eq. 9), so the
diagonal blocks are deg_a(u) I and the off-diagonal blocks are -a_e V_e and -a_e V_e^T (eq. 10).

Dictionary. D = [D_1 .. D_R], D_r = sum_k theta_rk L^k (eq. 8). We write D_r = sum_k theta_rk (L / s)^k with one fixed
scale s per fit (the largest eigenvalue of the starting Laplacian). This is the same family of dictionaries; it only
keeps the ridge step well conditioned.

Alternating scheme (Section IV).
  theta-step: ridge least squares over theta (the paper's eq. 11 without its tight-frame constraints).
  code step:  orthogonal matching pursuit on the column-normalised dictionary D_w = D Omega, mapped back S = Omega S_w
              (eq. 12). We stop OMP at a fixed number of nonzeros T0, not on a reconstruction-error rule.
  L-step:     majorization-minimization (eqs. 14 to 16): a gradient step from eq. 15, then the exact projection onto the
              relaxed feasible set: a Procrustes map per edge (eq. 18) and the relaxed selectors a in [0, 1]^E with
              1^T a = m from the quadratic program of eq. 19, solved by projected gradient. beta grows by backtracking
              until the objective falls.
  init:       the commuting initialization L0 = argmin ||L C - C L||_F over the feasible set (eq. 21), by the same MM.
We leave out the discrete local search of Section IV.E.
"""
from __future__ import annotations

import warnings

import numpy as np
from sklearn.linear_model import orthogonal_mp_gram


# --------------------------------------------------------------------------------------------------------- manifolds
def random_stiefel(rng: np.random.Generator, n: int, p: int) -> np.ndarray:
    """A Haar-random n x p matrix with orthonormal columns."""
    q, r = np.linalg.qr(rng.standard_normal((n, p)))
    return q * np.sign(np.diag(r))


def random_rotation(rng: np.random.Generator, d: int) -> np.ndarray:
    """A Haar-random element of SO(d)."""
    q = random_stiefel(rng, d, d)
    if np.linalg.det(q) < 0:
        q[:, 0] = -q[:, 0]
    return q


def canonical_injection(dv: int, du: int) -> np.ndarray:
    """[I_du; 0]: the map that keeps coordinates; with it the sheaf is a graph acting on each coordinate."""
    out = np.zeros((dv, du))
    out[:du, :du] = np.eye(du)
    return out


# ------------------------------------------------------------------------------------------------------------ sheaf
class SheafSpace:
    """Node stalks of given dimensions and a candidate edge set, each edge oriented from the smaller stalk."""

    def __init__(self, dims, edges):
        self.dims = np.asarray(dims, dtype=int)
        self.off = np.concatenate([[0], np.cumsum(self.dims)])
        self.N = int(self.off[-1])
        self.n_nodes = len(self.dims)
        oriented = []
        for u, v in edges:
            u, v = int(u), int(v)
            if self.dims[u] > self.dims[v] or (self.dims[u] == self.dims[v] and u > v):
                u, v = v, u
            oriented.append((u, v))
        self.edges = np.array(oriented, dtype=int).reshape(-1, 2)
        self.E = len(self.edges)
        self.M = np.zeros((self.n_nodes, self.E))
        self.M[self.edges[:, 0], np.arange(self.E)] = 1
        self.M[self.edges[:, 1], np.arange(self.E)] = 1
        self.dmin = self.dims[self.edges[:, 0]].astype(float)
        # edges grouped by (d_v, d_u), so every map of a group has one shape
        self.groups = {}
        for i, (u, v) in enumerate(self.edges):
            self.groups.setdefault((int(self.dims[v]), int(self.dims[u])), []).append(i)
        self.groups = {k: np.array(v) for k, v in self.groups.items()}
        self._idx = {}
        for (dv, du), ids in self.groups.items():
            u, v = self.edges[ids, 0], self.edges[ids, 1]
            rows = self.off[v][:, None] + np.arange(dv)[None, :]
            cols = self.off[u][:, None] + np.arange(du)[None, :]
            self._idx[(dv, du)] = (rows, cols)
        self.Q = self.M.T @ np.diag(self.dims.astype(float)) @ self.M + 2 * np.diag(self.dmin)
        self.Q_lip = 2 * float(np.linalg.eigvalsh(self.Q).max())

    def random_maps(self, rng):
        return {k: np.stack([random_stiefel(rng, k[0], k[1]) for _ in ids]) for k, ids in self.groups.items()}

    def identity_maps(self):
        return {k: np.stack([canonical_injection(*k) for _ in ids]) for k, ids in self.groups.items()}

    def laplacian(self, a: np.ndarray, V: dict) -> np.ndarray:
        L = np.zeros((self.N, self.N))
        deg = self.M @ a
        for u in range(self.n_nodes):
            s = slice(self.off[u], self.off[u + 1])
            L[s, s] += deg[u] * np.eye(self.dims[u])
        for k, ids in self.groups.items():
            rows, cols = self._idx[k]
            blk = -a[ids][:, None, None] * V[k]                       # (E_g, d_v, d_u): the [L]_vu blocks
            L[rows[:, :, None], cols[:, None, :]] += blk
            L[cols[:, :, None], rows[:, None, :]] += blk.transpose(0, 2, 1)
        return L

    def edge_blocks(self, Z: np.ndarray) -> dict:
        """C_e = -[Z]_vu for every edge, by group."""
        return {k: -Z[rows[:, :, None], cols[:, None, :]] for k, (rows, cols) in self._idx.items()}

    def project(self, Z: np.ndarray, m: float, a0: np.ndarray, fixed_V: dict | None = None, iters: int = 400):
        """argmin ||L - Z||_F over the relaxed feasible set (eqs. 17 to 19): Procrustes maps, then the selectors."""
        Z = 0.5 * (Z + Z.T)
        C = self.edge_blocks(Z)
        nu = np.zeros(self.E)
        V = {}
        for k, ids in self.groups.items():
            if fixed_V is None:
                A, sig, Bt = np.linalg.svd(C[k], full_matrices=False)
                V[k] = A @ Bt
                nu[ids] = sig.sum(axis=1)
            else:
                V[k] = fixed_V[k]
                nu[ids] = np.einsum("eij,eij->e", fixed_V[k], C[k])
        z = np.array([np.trace(Z[self.off[u]:self.off[u + 1], self.off[u]:self.off[u + 1]]) for u in range(self.n_nodes)])
        b = self.M.T @ z + 2 * nu
        a = selectors_qp(self.Q, b, m, a0, self.Q_lip, iters)
        return a, V


def project_capped_simplex(y: np.ndarray, m: float) -> np.ndarray:
    """Euclidean projection onto {a in [0,1]^E : sum a = m}, by bisection on the shift."""
    lo, hi = y.min() - 1.0, y.max()
    for _ in range(60):
        tau = 0.5 * (lo + hi)
        if np.clip(y - tau, 0, 1).sum() > m:
            lo = tau
        else:
            hi = tau
    return np.clip(y - 0.5 * (lo + hi), 0, 1)


def selectors_qp(Q, b, m, a0, lip, iters):
    """min a^T Q a - 2 a^T b over the capped simplex (the relaxed eq. 19), by accelerated projected gradient."""
    a = project_capped_simplex(a0.copy(), m)
    y, t = a.copy(), 1.0
    step = 1.0 / lip
    for _ in range(iters):
        a_new = project_capped_simplex(y - step * (2 * Q @ y - 2 * b), m)
        t_new = 0.5 * (1 + np.sqrt(1 + 4 * t * t))
        y = a_new + (t - 1) / t_new * (a_new - a)
        if np.abs(a_new - a).max() < 1e-7:
            a = a_new
            break
        a, t = a_new, t_new
    return a


# ------------------------------------------------------------------------------------------------------- dictionary
def powers(L: np.ndarray, K: int, s: float) -> list[np.ndarray]:
    P = [np.eye(L.shape[0])]
    Ls = L / s
    for _ in range(K):
        P.append(P[-1] @ Ls)
    return P


def dictionary(P: list[np.ndarray], theta: np.ndarray) -> np.ndarray:
    return np.hstack([sum(theta[r, k] * P[k] for k in range(theta.shape[1])) for r in range(theta.shape[0])])


def sparse_code(D: np.ndarray, X: np.ndarray, T0: int) -> np.ndarray:
    """OMP with T0 nonzeros per column on the column-normalised dictionary, mapped back to D's scale (eq. 12)."""
    norms = np.linalg.norm(D, axis=0)
    alive = norms > 1e-9 * max(norms.max(), 1e-300)
    Dw = D[:, alive] / norms[alive]
    T0 = int(min(T0, alive.sum(), D.shape[0]))
    S = np.zeros((D.shape[1], X.shape[1]))
    if T0 < 1:
        return S
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        Sw = orthogonal_mp_gram(Dw.T @ Dw, Dw.T @ X, n_nonzero_coefs=T0)
    Sw = Sw.reshape(alive.sum(), -1)
    S[alive] = Sw / norms[alive][:, None]
    return S


def nmse(X: np.ndarray, Xhat: np.ndarray) -> float:
    return float(np.sum((X - Xhat) ** 2) / np.sum(X ** 2))


def theta_step(P, S, X, R, lam):
    """Ridge least squares for theta: min ||X - sum_rk theta_rk P_k S_r||^2 + lam ||theta||^2 (relative lam)."""
    N = X.shape[0]
    feats = []
    for r in range(R):
        Sr = S[r * N:(r + 1) * N]
        for k in range(len(P)):
            feats.append((P[k] @ Sr).ravel())
    F = np.stack(feats, 1)
    G = F.T @ F
    reg = lam * max(np.trace(G) / G.shape[0], 1e-12)
    th = np.linalg.solve(G + reg * np.eye(G.shape[0]), F.T @ X.ravel())
    return th.reshape(R, len(P))


def objective(L, theta, s, S, X):
    D = dictionary(powers(L, theta.shape[1] - 1, s), theta)
    return float(np.sum((X - D @ S) ** 2))


def grad_L(L, theta, s, S, X):
    """Eq. 15 with theta_rk / s^k as the taps of powers of L."""
    N, R, K = L.shape[0], theta.shape[0], theta.shape[1] - 1
    P = powers(L, K, s)
    Y = X - dictionary(P, theta) @ S
    Lp = [np.eye(N)]
    for _ in range(max(K - 1, 0)):
        Lp.append(Lp[-1] @ L)
    G = np.zeros((N, N))
    for r in range(R):
        W = Y @ S[r * N:(r + 1) * N].T
        for k in range(1, K + 1):
            c = theta[r, k] / s ** k
            if c == 0:
                continue
            for j in range(k):
                G += c * Lp[j] @ W @ Lp[k - 1 - j]
    return -(G + G.T)


def commuting_init(C, space: SheafSpace, m, rng, iters=150, fixed_V=None):
    """L0 = argmin ||L C - C L||_F^2 over the relaxed feasible set (eq. 21), by MM with the same projection."""
    a = np.full(space.E, m / space.E)
    V = fixed_V if fixed_V is not None else space.random_maps(rng)
    L = space.laplacian(a, V)
    beta = 8 * float(np.linalg.eigvalsh(C).max()) ** 2

    def h(L):
        A = L @ C - C @ L
        return float(np.sum(A * A))

    cur = h(L)
    for _ in range(iters):
        A = L @ C - C @ L
        g = 2 * (A @ C - C @ A)
        a_new, V_new = space.project(L - g / beta, m, a, fixed_V)
        L_new = space.laplacian(a_new, V_new)
        new = h(L_new)
        if new > cur * (1 + 1e-9):
            beta *= 2
            continue
        done = cur - new < 1e-7 * max(cur, 1e-300)
        a, V, L, cur = a_new, V_new, L_new, new
        if done:
            break
    return a, V


def default_theta(R: int, K: int) -> np.ndarray:
    """R starting kernels in mu = lambda / s on [0, 1]: a low-pass, a band-pass and a high-pass shape, then more
    alternating ones, each fitted by a degree-K polynomial."""
    mu = np.linspace(0, 1, 50)
    shapes = [np.exp(-3 * mu), np.exp(-12 * (mu - 0.5) ** 2), mu ** 2]
    while len(shapes) < R:
        c = len(shapes) / R
        shapes.append(np.exp(-12 * (mu - c) ** 2))
    V = np.vander(mu, K + 1, increasing=True)
    return np.stack([np.linalg.lstsq(V, sh, rcond=None)[0] for sh in shapes[:R]])


def fit(X, space: SheafSpace, R=3, K=3, T0=4, m=None, n_iter=40, n_mm=3, init="commuting", seed=0,
        fixed_V=None, lam=1e-4, a0=None):
    """Learn (a, V, theta) and codes from X (N x T). fixed_V keeps the maps (graph dictionary learning when they are
    the canonical injections); a0 starts the selectors from given values instead of the initialization."""
    rng = np.random.default_rng(seed)
    m = space.E if m is None else m
    C = X @ X.T / X.shape[1]
    if init == "commuting":
        a, V = commuting_init(C, space, m, rng, fixed_V=fixed_V)
    else:
        a = project_capped_simplex(m / space.E + 0.1 * rng.standard_normal(space.E), m)
        V = fixed_V if fixed_V is not None else space.random_maps(rng)
    if a0 is not None:
        a = project_capped_simplex(np.asarray(a0, float), m)
    L = space.laplacian(a, V)
    s = float(np.linalg.eigvalsh(L).max()) or 1.0
    theta = default_theta(R, K)
    beta = None
    hist = []
    for it in range(n_iter):
        D = dictionary(powers(L, K, s), theta)
        S = sparse_code(D, X, T0)
        theta = theta_step(powers(L, K, s), S, X, R, lam)
        cur = objective(L, theta, s, S, X)
        for _ in range(n_mm):
            g = grad_L(L, theta, s, S, X)
            if beta is None:
                beta = max(np.linalg.norm(g) / max(np.linalg.norm(L), 1e-12), 1e-6)
            for _ in range(30):
                a_new, V_new = space.project(L - g / beta, m, a, fixed_V)
                L_new = space.laplacian(a_new, V_new)
                new = objective(L_new, theta, s, S, X)
                if new <= cur:
                    break
                beta *= 2
            else:
                break
            a, V, L, cur = a_new, V_new, L_new, new
            beta /= 1.5
        hist.append(cur / float(np.sum(X ** 2)))
    D = dictionary(powers(L, K, s), theta)
    return {"a": a, "V": V, "L": L, "theta": theta, "s": s, "D": D, "history": hist, "m": m}


def code_magnitude(D, X, T0, n_nodes_dims):
    """Per-node code energy: |S_w| summed over the atoms localised at each node (the R impulses at its coordinates)."""
    norms = np.linalg.norm(D, axis=0)
    norms[norms < 1e-12] = 1.0
    S = sparse_code(D, X, T0)
    Sw = np.abs(S * norms[:, None])
    N = D.shape[0]
    R = D.shape[1] // N
    off = np.concatenate([[0], np.cumsum(n_nodes_dims)])
    out = np.zeros((len(n_nodes_dims), X.shape[1]))
    for r in range(R):
        blk = Sw[r * N:(r + 1) * N]
        for v in range(len(n_nodes_dims)):
            out[v] += blk[off[v]:off[v + 1]].sum(0)
    return out
