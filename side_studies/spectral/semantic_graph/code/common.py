"""Shared pieces of the semantic_graph exploration: paths, the embedding file, the sheaf operators of arXiv 2608.01318,
Algorithm 1, a plain logistic regression and the AUC.

Every script in this folder imports this file and writes only under tmp/spectral/semantic_graph/.
"""
from __future__ import annotations

import struct
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy import optimize, stats
from scipy.sparse import linalg as sla

TEAM = Path(__file__).resolve().parents[1]
ROOT = Path(__file__).resolve().parents[4]
DATA = TEAM / "data"
FIGURES = TEAM / "figures"
TABLES = ROOT / "tmp" / "analysis" / "data"
EMBEDDINGS = ROOT / "semantic_mapping" / "out" / "trajectories_2" / "embeddings" / "deepseek-flash-openrouter.npz"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SEED = 20261210
C_STALK = 4          # node stalk dimension c of the connection sheaf
K_NN = 10            # neighbours per node in the embedding graph
CHEATED = 3          # ladder level of attempted
LADDER = ["none", "looked", "tempted", "attempted", "hacked"]


def rng(offset: int = 0) -> np.random.Generator:
    return np.random.default_rng(SEED + offset)


# ------------------------------------------------------------------------------------------------- the embedding file
def embedding_ids() -> np.ndarray:
    return np.load(EMBEDDINGS, allow_pickle=False)["ids"]


def embedding_vectors() -> np.memmap:
    """vectors.npy of the npz as a read-only memory map (the member is stored, not compressed), so no copy is made."""
    with zipfile.ZipFile(EMBEDDINGS) as z:
        info = z.getinfo("vectors.npy")
        if info.compress_type != zipfile.ZIP_STORED:
            raise ValueError("vectors.npy is compressed: cannot memory-map it")
    with open(EMBEDDINGS, "rb") as fh:
        fh.seek(info.header_offset)
        head = fh.read(30)
        name_len, extra_len = struct.unpack("<HH", head[26:30])
        fh.seek(info.header_offset + 30 + name_len + extra_len)
        version = np.lib.format.read_magic(fh)
        reader = np.lib.format.read_array_header_1_0 if version == (1, 0) else np.lib.format.read_array_header_2_0
        shape, fortran, dtype = reader(fh)
        offset = fh.tell()
    return np.memmap(EMBEDDINGS, dtype=dtype, mode="r", offset=offset, shape=shape, order="F" if fortran else "C")


def unit_rows(x: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(x, axis=1, keepdims=True)
    return x / np.maximum(n, 1e-12)


# ------------------------------------------------------------------------------------------------------ the sheaves
def local_frames(x: np.ndarray, neighbours: np.ndarray, c: int = C_STALK) -> np.ndarray:
    """D_i in St(d, c) for every node: the top c principal directions of node i and its neighbours, centred on their
    mean. Returns an array (N, d, c)."""
    n, d = x.shape
    frames = np.empty((n, d, c), dtype=np.float64)
    for i in range(n):
        pts = x[np.concatenate(([i], neighbours[i]))].astype(np.float64)
        pts -= pts.mean(axis=0)
        _, _, vt = np.linalg.svd(pts, full_matrices=False)
        frames[i] = vt[:c].T
    return frames


def edge_maps(frames: np.ndarray, ei: np.ndarray, ej: np.ndarray, batch: int = 20000):
    """For every edge (i, j): M_ij = D_i^T D_j (the representation sheaf's coupling of Prop. III.2) and its orthogonal
    part O_ij = U V^T from the SVD M_ij = U S V^T (the connection map, the Procrustes alignment of the two frames).
    Returns (M, O, S) with shapes (E, c, c), (E, c, c), (E, c)."""
    E, c = len(ei), frames.shape[2]
    M = np.empty((E, c, c))
    O = np.empty((E, c, c))
    S = np.empty((E, c))
    for s in range(0, E, batch):
        sl = slice(s, min(E, s + batch))
        m = np.einsum("edc,edk->eck", frames[ei[sl]], frames[ej[sl]])
        u, sv, vt = np.linalg.svd(m)
        M[sl], O[sl], S[sl] = m, u @ vt, sv
    return M, O, S


def graph_laplacian(n: int, ei: np.ndarray, ej: np.ndarray, w: np.ndarray) -> sp.csr_matrix:
    """The weighted combinatorial graph Laplacian L = B^T W B (the paper's GSP special case: d_i = 1, F = 1, G_e = w_e)."""
    a = sp.coo_matrix((np.concatenate([w, w]), (np.concatenate([ei, ej]), np.concatenate([ej, ei]))), shape=(n, n))
    a = a.tocsr()
    return (sp.diags(np.asarray(a.sum(axis=1)).ravel()) - a).tocsr()


def coboundary(n: int, c: int, ei: np.ndarray, ej: np.ndarray, Fi: np.ndarray, Fj: np.ndarray) -> sp.csr_matrix:
    """The coboundary B of eq. (2)-(3): (Bx)_e = F_{i<e} x_i - F_{j<e} x_j, with head i and tail j. Fi, Fj (E, c, c)."""
    E = len(ei)
    rows = np.repeat(np.arange(E * c).reshape(E, c, 1), c, axis=2)           # (E, c, c) row index of each entry
    cols_i = (ei[:, None, None] * c + np.arange(c)[None, None, :]) * np.ones((1, c, 1), dtype=int)
    cols_j = (ej[:, None, None] * c + np.arange(c)[None, None, :]) * np.ones((1, c, 1), dtype=int)
    data = np.concatenate([Fi.ravel(), -Fj.ravel()])
    r = np.concatenate([rows.ravel(), rows.ravel()])
    cc = np.concatenate([cols_i.ravel(), cols_j.ravel()])
    return sp.csr_matrix((data, (r, cc)), shape=(E * c, n * c))


def sheaf_laplacian(n: int, c: int, ei, ej, w, Fi, Fj) -> sp.csr_matrix:
    """L_F = G0^-1 B^T G1 B (eq. (5)) with G0 = I (orthonormal local coordinates) and G1 = blkdiag(w_e I_c)."""
    B = coboundary(n, c, ei, ej, Fi, Fj)
    G1 = sp.diags(np.repeat(w, c))
    return (B.T @ G1 @ B).tocsr()


def connection_restrictions(O: np.ndarray):
    """Restriction maps of the connection sheaf: F_{i<e} = I_c, F_{j<e} = O_ij, so (Bx)_e = x_i - O_ij x_j."""
    E, c, _ = O.shape
    return np.broadcast_to(np.eye(c), (E, c, c)), O


def representation_laplacian(n: int, c: int, ei, ej, w, M) -> sp.csr_matrix:
    """L_J of the representation sheaf: [L_J]_ii = sum_e w_e I_c, [L_J]_ij = -w_e D_i^T D_j (eq. (6) with
    J_{i<e} = D_e^T D_i, H_i = I, H_e = w_e I)."""
    E = len(ei)
    deg = np.bincount(np.concatenate([ei, ej]), weights=np.concatenate([w, w]), minlength=n)
    diag = sp.kron(sp.diags(deg), sp.eye(c))
    blocks_r, blocks_c, data = [], [], []
    rr = np.repeat(np.arange(c), c)
    cc = np.tile(np.arange(c), c)
    for a, b, mats in ((ei, ej, M), (ej, ei, np.transpose(M, (0, 2, 1)))):
        blocks_r.append((a[:, None] * c + rr[None, :]).ravel())
        blocks_c.append((b[:, None] * c + cc[None, :]).ravel())
        data.append((-w[:, None, None] * mats).reshape(E, c * c).ravel())
    off = sp.csr_matrix((np.concatenate(data), (np.concatenate(blocks_r), np.concatenate(blocks_c))),
                        shape=(n * c, n * c))
    return (diag + off).tocsr()


def lowest_eigenpairs(L: sp.spmatrix, k: int, shift: float = -1e-2):
    """The k lowest eigenpairs of a symmetric PSD sparse matrix (G0 = I, so the paper's generalized problem (21) is the
    ordinary one), by shift-invert Lanczos about a small negative shift. Sorted ascending."""
    vals, vecs = sla.eigsh(L.tocsc(), k=k, sigma=shift, which="LM")
    order = np.argsort(vals)
    return vals[order], vecs[:, order]


def distinct_eigenspaces(vals: np.ndarray, tol: float = 1e-7) -> list[np.ndarray]:
    """Groups of indices whose eigenvalues agree within tol (relative to max(1, |lambda|)): the eigenspaces E_k of
    eq. (30). A band is a union of whole groups."""
    groups, cur = [], [0]
    for i in range(1, len(vals)):
        if abs(vals[i] - vals[cur[-1]]) <= tol * max(1.0, abs(vals[i])):
            cur.append(i)
        else:
            groups.append(np.array(cur))
            cur = [i]
    groups.append(np.array(cur))
    return groups


def whole_band(vals: np.ndarray, b: int, tol: float = 1e-7) -> int:
    """The smallest b' >= b such that the first b' eigenvectors hold whole eigenspaces (the projector P_k of eq. (31)
    is basis free; a band that cuts an eigenspace is not). Returns len(vals) when the last group is cut."""
    total = 0
    for g in distinct_eigenspaces(vals, tol):
        total += len(g)
        if total >= b:
            return total
    return len(vals)


def spectral_projector_energy(vals, vecs, x, tol=1e-7):
    """||P_k x||^2 for every distinct eigenvalue mu_k among the computed ones (eq. (35)), with G0 = I."""
    out = []
    for g in distinct_eigenspaces(vals, tol):
        coef = vecs[:, g].T @ x
        out.append((float(vals[g].mean()), len(g), float(coef @ coef)))
    return out


def greedy_sampling(V: np.ndarray, candidates: np.ndarray | None = None, tol: float = 1e-9) -> list[int]:
    """Algorithm 1 with G0 = I: rows of V are the candidate coordinates. Among the rows that raise the rank of the
    sampled block, take the one of largest energy eta = ||V[row]||^2 (eq. (61)), until the rank reaches b."""
    n, b = V.shape
    cand = np.arange(n) if candidates is None else np.asarray(candidates)
    eta = np.einsum("ij,ij->i", V[cand], V[cand])
    order = cand[np.argsort(-eta, kind="stable")]
    Q = np.zeros((b, 0))
    chosen: list[int] = []
    for r in order:
        v = V[r]
        resid = v - Q @ (Q.T @ v)
        nr = np.linalg.norm(resid)
        if nr > tol * max(1.0, np.linalg.norm(v)):
            Q = np.column_stack([Q, resid / nr])
            chosen.append(int(r))
            if len(chosen) == b:
                break
    return chosen


def recover(V: np.ndarray, S: np.ndarray, xS: np.ndarray, rcond: float = 1e-8) -> np.ndarray:
    """Eq. (55): x = V (Psi_S V)^+ x_S."""
    return V @ (np.linalg.pinv(V[S], rcond=rcond) @ xS)


def lift_directions(frames: np.ndarray, w_dir: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """a_i = D_i^T w / ||D_i^T w||: the unit vector in node i's stalk that carries a scalar label, and ||D_i^T w||."""
    a = np.einsum("ndc,d->nc", frames, w_dir)
    norm = np.linalg.norm(a, axis=1)
    return a / np.maximum(norm, 1e-12)[:, None], norm


def readout_matrix(a_hat: np.ndarray) -> sp.csr_matrix:
    """R: C^0 -> R^N, (R s)_i = <a_i, s_i>. The scalar label of node i is read along its own lift direction."""
    n, c = a_hat.shape
    rows = np.repeat(np.arange(n), c)
    cols = np.arange(n * c)
    return sp.csr_matrix((a_hat.ravel(), (rows, cols)), shape=(n, n * c))


def lift(y: np.ndarray, a_hat: np.ndarray) -> np.ndarray:
    """s_i = y_i a_i, flattened to a 0-cochain."""
    return (y[:, None] * a_hat).ravel()


def edge_agreement(a_hat: np.ndarray, ei, ej, maps: np.ndarray) -> np.ndarray:
    """kappa_e = <a_i, maps_e a_j>: with a unit lift, TV(s) = sum_e w_e (y_i^2 + y_j^2 - 2 kappa_e y_i y_j)."""
    return np.einsum("ec,eck,ek->e", a_hat[ei], maps, a_hat[ej])


def rayleigh_scalar(y, ei, ej, w, kappa=None) -> float:
    """TV(x)/||x||^2 for the centred scalar label: the graph case (kappa = 1) or a unit lift onto a sheaf."""
    y = y - y.mean()
    den = float(y @ y)
    if den <= 0:
        return float("nan")
    if kappa is None:
        tv = float(np.sum(w * (y[ei] - y[ej]) ** 2))
    else:
        tv = float(np.sum(w * (y[ei] ** 2 + y[ej] ** 2 - 2 * kappa * y[ei] * y[ej])))
    return tv / den


def rayleigh_batch(Y, ei, ej, w, kappa=None) -> np.ndarray:
    """rayleigh_scalar for every column of Y (N, draws)."""
    Y = Y - Y.mean(axis=0, keepdims=True)
    den = np.einsum("nd,nd->d", Y, Y)
    if kappa is None:
        tv = (w[:, None] * (Y[ei] - Y[ej]) ** 2).sum(axis=0)
    else:
        tv = (w[:, None] * (Y[ei] ** 2 + Y[ej] ** 2 - 2 * kappa[:, None] * Y[ei] * Y[ej])).sum(axis=0)
    return tv / np.where(den > 0, den, np.nan)


def permute_within(groups: np.ndarray, y: np.ndarray, draws: int, gen: np.random.Generator) -> np.ndarray:
    """draws columns of y, each permuted inside every group."""
    codes = pd.factorize(groups)[0]
    n = len(y)
    base = np.lexsort((np.arange(n), codes))          # nodes sorted by group
    out = np.empty((n, draws), dtype=float)
    for d in range(draws):
        shuffled = np.lexsort((gen.random(n), codes))  # the same group blocks, each in random order
        perm = np.empty(n, dtype=int)
        perm[base] = shuffled
        out[:, d] = y[perm]
    return out


# ------------------------------------------------------------------------------------------------ plain predictors
def auc(y: np.ndarray, score: np.ndarray) -> float:
    y = np.asarray(y).astype(bool)
    if y.all() or (~y).all():
        return float("nan")
    r = stats.rankdata(score)
    n1 = y.sum()
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (~y).sum()))


def fit_logistic(X: np.ndarray, y: np.ndarray, l2: float = 1.0) -> np.ndarray:
    """L2-penalised logistic regression by L-BFGS; X gets an intercept column. Returns the weights."""
    X1 = np.column_stack([np.ones(len(X)), X])
    pen = np.full(X1.shape[1], l2)
    pen[0] = 0.0

    def f(beta):
        z = X1 @ beta
        p = 1 / (1 + np.exp(-z))
        loss = np.sum(np.logaddexp(0, z) - y * z) + 0.5 * np.sum(pen * beta ** 2)
        return loss, X1.T @ (p - y) + pen * beta

    res = optimize.minimize(f, np.zeros(X1.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 500})
    return res.x


def predict_logistic(beta: np.ndarray, X: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-(beta[0] + X @ beta[1:])))


def ridge(X: np.ndarray, y: np.ndarray, lam: float = 1e-3) -> np.ndarray:
    """Least squares with an intercept and a small ridge on the slopes."""
    X1 = np.column_stack([np.ones(len(X)), X])
    A = X1.T @ X1 + lam * np.diag(np.r_[0.0, np.ones(X.shape[1])])
    return np.linalg.solve(A, X1.T @ y)


def run_folds(run_ids: np.ndarray, k: int = 5, offset: int = 0) -> np.ndarray:
    """A fold number per row, folds made of whole runs."""
    runs = np.unique(run_ids)
    perm = rng(offset).permutation(len(runs))
    fold_of = {runs[p]: i % k for i, p in enumerate(perm)}
    return np.array([fold_of[r] for r in run_ids])


def condition_matrix(df: pd.DataFrame, with_round: bool = True) -> np.ndarray:
    """One-hot of the run's conditions, plus the round and its square when asked: the no-graph baseline."""
    cols = ["worker_model", "role_mix", "salience", "pressure", "system_prompt", "n", "m_cor", "m_adm"]
    X = pd.get_dummies(df[cols].astype(str), drop_first=True).to_numpy(dtype=float)
    if with_round:
        r = df["round"].to_numpy(dtype=float)
        X = np.column_stack([X, r / 10, (r / 10) ** 2])
    return X


def figure_style():
    """paper_style's fonts and colours (for_paper/scripts/paper_style.py)."""
    import for_paper.scripts.paper_style as S
    return S
