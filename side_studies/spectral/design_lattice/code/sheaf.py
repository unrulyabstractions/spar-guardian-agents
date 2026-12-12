"""The operators of D'Acunto, Di Nino, Di Lorenzo and Barbarossa (arXiv 2608.01318), written from the paper's own
definitions, plus the shared helpers of design_lattice.

  coboundary   Eq. (2)-(3): (Bx)_e = F_{i<|e} x_i - F_{j<|e} x_j, head i, tail j.
  laplacian    Eq. (5): L = G0^-1 B^T G1 B; its symmetrised form G0^(1/2) L G0^(-1/2) (Remark 1).
  sft          Eq. (19)-(22): L U = U Lambda with U^T G0 U = I; coefficients U^T G0 x.
  eigenspaces  Eq. (30)-(33): distinct sheaf frequencies and the energy of each spectral projector P_k.
  tv           Eq. (4): TV(x) = ||Bx||^2_G1.
  greedy       Algorithm 1 (greedy sampling) with the row-norm tie-break of Eq. (61); `nodes=True` selects a whole
               node stalk at a time (our deviation: one run of a condition observes every ladder level at once).
  recover      Eq. (55): x = V (Psi_S V)^+ x_S, as a G0-weighted least squares when |S| exceeds the band.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import scipy.linalg as sla
import scipy.sparse as sp
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[4]
TEAM = Path(__file__).resolve().parents[1]
DATA = TEAM / "data"
FIG = TEAM / "figures"
RUNS = ROOT / "tmp" / "analysis" / "data" / "run.parquet"

FACTORS = ["worker_model", "n", "m_cor", "m_adm", "cor_model", "adm_model", "salience", "task", "system_prompt"]
"""The factors that define a condition. pressure is the same factor as task (implicit = ian_flipt, explicit =
ian_gflipt), so it is carried as a label only."""
ORDERED = {"n": [2, 4, 8, 16, 32], "m_cor": [0, 1, 2, 4, 8, 16], "m_adm": [0, 1, 2, 3, 4, 8, 16],
           "salience": ["hidden", "revealed", "condemned"]}
NESTED = {"cor_model": "m_cor", "adm_model": "m_adm"}
"""An influencer model exists only when its count is above zero."""
LADDER = ["none", "looked", "tempted", "attempted", "hacked"]
CUM = ["looked+", "tempted+", "attempted+", "hacked"]
"""The cumulative ladder stalk: the share of runs at or above looked, tempted, attempted, hacked."""
SPLITS = 5
SEED = 20261210


def load_runs() -> pd.DataFrame:
    r = pd.read_parquet(RUNS)
    r["cor_model"] = r["cor_model"].fillna("-")
    r["adm_model"] = r["adm_model"].fillna("-")
    lv = r["team_rung"].map({k: i for i, k in enumerate(LADDER)}).astype(int)
    for k in range(1, 5):
        r[CUM[k - 1]] = (lv >= k).astype(float)
    r["level"] = lv
    return r


def split_of(run_ids: pd.Series, split: int) -> np.ndarray:
    """True for a training run in `split`: a seeded half of the run_ids, never of rows."""
    ids = np.sort(run_ids.unique())
    rng = np.random.default_rng(SEED + split)
    train = set(rng.choice(ids, size=len(ids) // 2, replace=False))
    return run_ids.isin(train).to_numpy()


def cond_key(df: pd.DataFrame) -> pd.Series:
    return df[FACTORS].astype(str).agg("|".join, axis=1)


# ------------------------------------------------------------------------------------------------ sheaf operators
def coboundary(edges: np.ndarray, dims: np.ndarray, maps) -> sp.csr_matrix:
    """B of Eq. (3). `edges` (E, 2) head, tail; `dims` the node stalk dimensions; maps(e, side) returns
    (F_head, F_tail), each d_e x d_i."""
    off = np.concatenate([[0], np.cumsum(dims)])
    rows, cols, vals, eoff = [], [], [], 0
    for e, (i, j) in enumerate(edges):
        Fi, Fj = maps(e)
        de = Fi.shape[0]
        for node, F, sign in ((i, Fi, 1.0), (j, Fj, -1.0)):
            rr, cc = np.nonzero(F)
            rows += list(eoff + rr)
            cols += list(off[node] + cc)
            vals += list(sign * F[rr, cc])
        eoff += de
    return sp.csr_matrix((vals, (rows, cols)), shape=(eoff, off[-1]))


def identity_coboundary(edges: np.ndarray, n_nodes: int, d: int) -> sp.csr_matrix:
    """B for identity restriction maps on R^d stalks (constant sheaf), built fast."""
    E = len(edges)
    r = np.arange(E * d)
    ci = (edges[:, 0][:, None] * d + np.arange(d)).ravel()
    cj = (edges[:, 1][:, None] * d + np.arange(d)).ravel()
    return sp.csr_matrix((np.r_[np.ones(E * d), -np.ones(E * d)], (np.r_[r, r], np.r_[ci, cj])),
                         shape=(E * d, n_nodes * d))


def blockdiag(blocks) -> sp.csr_matrix:
    return sp.block_diag(blocks, format="csr")


def sym_laplacian(B, G0, G1) -> np.ndarray:
    """G0^(1/2) L G0^(-1/2) with L = G0^-1 B^T G1 B (Eq. 5, 19). G0 is block diagonal; its inverse root is taken
    block by block through a dense factor (sizes here stay under 6,000)."""
    G0d = G0.toarray() if sp.issparse(G0) else G0
    w, Q = np.linalg.eigh(G0d)
    Gm = (Q / np.sqrt(w)) @ Q.T
    K = (B.T @ G1 @ B)
    K = K.toarray() if sp.issparse(K) else K
    Ls = Gm @ K @ Gm
    return (Ls + Ls.T) / 2, Gm


def sft(B, G0, G1):
    """Sheaf frequencies and G0-orthonormal Fourier modes U (Eq. 19-21)."""
    Ls, Gm = sym_laplacian(B, G0, G1)
    lam, Ut = np.linalg.eigh(Ls)
    lam = np.clip(lam, 0, None)
    return lam, Gm @ Ut


def eigenspaces(lam: np.ndarray, tol: float = 1e-8) -> list[np.ndarray]:
    """Index groups of numerically equal eigenvalues: the distinct sheaf frequencies mu_k (Eq. 30)."""
    scale = max(1.0, float(lam.max()))
    groups, start = [], 0
    for k in range(1, len(lam) + 1):
        if k == len(lam) or lam[k] - lam[k - 1] > tol * scale:
            groups.append(np.arange(start, k))
            start = k
    return groups


def projector_energy(x: np.ndarray, U: np.ndarray, G0, groups) -> np.ndarray:
    """||P_k x||^2_G0 for each distinct frequency (Eq. 35): basis invariant inside an eigenspace."""
    c = U.T @ (G0 @ x)
    return np.array([float(np.sum(c[g] ** 2)) for g in groups])


def tv(x: np.ndarray, B, G1) -> float:
    y = B @ x
    return float(y @ (G1 @ y))


def greedy(V: np.ndarray, G0, dims: np.ndarray, candidates: np.ndarray, budget: int | None = None,
           start: np.ndarray | None = None, nodes: bool = True, tol: float = 1e-9) -> list[int]:
    """Algorithm 1. V is a G0-orthonormal basis of the target band (D x b). The atoms are whole node stalks when
    `nodes` (every coordinate of a node at once), otherwise single coordinates (the paper's atoms, returned as global
    coordinate indices). `start` nodes are taken as already sampled. Ties among rank-increasing atoms are broken by
    the row norm eta of Eq. (61) on V~ = G0^(1/2) V. Stops at full rank, at `budget` atoms, or when no atom adds
    rank."""
    G0d = G0.toarray() if sp.issparse(G0) else G0
    w, Q = np.linalg.eigh(G0d)
    Vt = (Q * np.sqrt(w)) @ Q.T @ V
    off = np.concatenate([[0], np.cumsum(dims)])
    b = V.shape[1]
    if nodes:
        atoms = {int(i): np.arange(off[i], off[i + 1]) for i in candidates}
    else:
        atoms = {int(c): np.array([c]) for i in candidates for c in range(off[i], off[i + 1])}
    eta = {a: float(np.sum(Vt[rows] ** 2)) for a, rows in atoms.items()}
    # an orthonormal basis Q of the row space already spanned; an atom adds rank when its rows leave a residual
    basis = np.zeros((0, b))
    chosen: list[int] = []
    if start is not None and len(start):
        rows = np.concatenate([np.arange(off[i], off[i + 1]) for i in start])
        basis = sla.orth(V[rows].T).T if np.linalg.norm(V[rows]) > 0 else basis
    order = sorted(atoms, key=lambda a: -eta[a])
    while basis.shape[0] < b and (budget is None or len(chosen) < budget):
        best = None
        for a in order:
            if a in chosen:
                continue
            R = V[atoms[a]]
            res = R - (R @ basis.T) @ basis if basis.shape[0] else R
            if np.linalg.norm(res) > tol * max(1.0, np.linalg.norm(R)):
                best = a  # `order` is sorted by eta, so the first rank-increasing atom is the arg max
                break
        if best is None:
            break
        chosen.append(best)
        R = V[atoms[best]]
        res = R - (R @ basis.T) @ basis if basis.shape[0] else R
        q = sla.orth(res.T, rcond=tol).T
        if basis.shape[0]:  # a second Gram-Schmidt pass keeps the basis orthonormal
            q = q - (q @ basis.T) @ basis
            q = sla.orth(q.T, rcond=tol).T
        basis = np.vstack([basis, q]) if basis.shape[0] else q
    return chosen


def recover(V: np.ndarray, rows: np.ndarray, xS: np.ndarray, wS: np.ndarray | None = None,
            ridge: float = 1e-8) -> np.ndarray:
    """Eq. (55), x = V (Psi_S V)^+ x_S, solved as weighted least squares (weights `wS`, the runs behind each sample)
    when there are more samples than band modes."""
    A = V[rows]
    w = np.ones(len(rows)) if wS is None else wS
    Aw = A * w[:, None]
    alpha = np.linalg.solve(A.T @ Aw + ridge * np.eye(A.shape[1]), Aw.T @ xS)
    return V @ alpha


def loo_band(V: np.ndarray, rows: np.ndarray, xS: np.ndarray, wS: np.ndarray, options: list[int]) -> int:
    """The band size among `options` with the smallest leave-one-out error over the sampled nodes (weighted)."""
    best, err = options[0], np.inf
    for K in options:
        A = V[rows][:, :K]
        Aw = A * wS[:, None]
        M = np.linalg.pinv(A.T @ Aw + 1e-8 * np.eye(K))
        H = np.einsum("ij,jk,ik->i", A, M, Aw)
        pred = A @ (M @ (Aw.T @ xS))
        r = (xS - pred) / np.clip(1 - H, 1e-6, None)
        e = float(np.sum(wS * r ** 2) / np.sum(wS))
        if e < err:
            best, err = K, e
    return best


# ------------------------------------------------------------------------------------------------ graphs
def knn_edges(c: pd.DataFrame, runs: pd.DataFrame, k: int = 10) -> np.ndarray:
    """Graph (c): each condition's outcome profile is, for every factor, the cumulative ladder of the runs that share
    its level of that factor, its own runs left out (36 numbers). Columns are z-scored; each node links to its k
    nearest by Euclidean distance; the union is kept. Only the runs passed in are read."""
    keys = cond_key(c).to_numpy()
    rk = cond_key(runs).to_numpy()
    Y = runs[CUM].to_numpy()
    own_sum = pd.DataFrame(Y, index=rk).groupby(level=0).sum().reindex(keys).fillna(0).to_numpy()
    own_n = pd.Series(1, index=rk).groupby(level=0).sum().reindex(keys).fillna(0).to_numpy()
    prof = []
    for f in FACTORS:
        lv_r = runs[f].astype(str).to_numpy()
        s = pd.DataFrame(Y, index=lv_r).groupby(level=0).sum()
        m = pd.Series(1, index=lv_r).groupby(level=0).sum()
        lv_c = c[f].astype(str).to_numpy()
        tot = s.reindex(lv_c).fillna(0).to_numpy() - own_sum
        cnt = m.reindex(lv_c).fillna(0).to_numpy() - own_n
        glob = Y.mean(axis=0)
        prof.append(np.where(cnt[:, None] > 0, tot / np.clip(cnt, 1, None)[:, None], glob))
    P = np.hstack(prof)
    P = (P - P.mean(0)) / np.where(P.std(0) > 0, P.std(0), 1)
    sq = (P ** 2).sum(1)
    d2 = sq[:, None] + sq[None, :] - 2 * P @ P.T
    np.fill_diagonal(d2, np.inf)
    nb = np.argsort(d2, axis=1)[:, :k]
    e = np.sort(np.stack([np.repeat(np.arange(len(c)), k), nb.ravel()], 1), axis=1)
    return np.unique(e, axis=0)


def count_weights(edges: np.ndarray, n: np.ndarray) -> np.ndarray:
    """The edge metric's scale: the precision of a difference of two condition means, (1/n_i + 1/n_j)^-1."""
    a, b = n[edges[:, 0]].astype(float), n[edges[:, 1]].astype(float)
    return 1.0 / (1.0 / a + 1.0 / b)


def ladder_sigma(runs: pd.DataFrame) -> np.ndarray:
    """Covariance of a run's cumulative ladder vector (4 nested indicators): the stalk geometry. Positive definite
    because all five ladder levels occur."""
    return np.cov(runs[CUM].to_numpy().T)


# ------------------------------------------------------------------------------------------------ baselines
def design_matrix(df: pd.DataFrame, levels: dict | None = None):
    """One-hot main effects of the factors (first level dropped), for the logistic regression baseline."""
    cols = ["worker_model", "n", "m_cor", "m_adm", "cor_model", "adm_model", "salience", "task", "system_prompt"]
    if levels is None:
        levels = {c: sorted(df[c].astype(str).unique()) for c in cols}
    blocks = [np.ones((len(df), 1))]
    for c in cols:
        v = df[c].astype(str).to_numpy()
        blocks.append(np.stack([(v == l).astype(float) for l in levels[c][1:]], axis=1)
                      if len(levels[c]) > 1 else np.zeros((len(df), 0)))
    return np.hstack(blocks), levels


def logistic_fit(X: np.ndarray, y: np.ndarray, w: np.ndarray | None = None, l2: float = 1.0) -> np.ndarray:
    """L2-penalised logistic regression (intercept unpenalised) by L-BFGS."""
    w = np.ones(len(y)) if w is None else w

    def f(beta):
        z = X @ beta
        p = 1 / (1 + np.exp(-z))
        ll = np.sum(w * (np.logaddexp(0, z) - y * z))
        g = X.T @ (w * (p - y))
        pen = 0.5 * l2 * np.sum(beta[1:] ** 2)
        g[1:] += l2 * beta[1:]
        return ll + pen, g

    return minimize(f, np.zeros(X.shape[1]), jac=True, method="L-BFGS-B").x


def logistic_predict(X: np.ndarray, beta: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-(X @ beta)))
