"""Sheaf signal processing on graphs, from the definitions of D'Acunto, Di Nino, Di Lorenzo and Barbarossa (arXiv
2608.01318). Equation numbers below are the paper's.

A network sheaf on an undirected graph: a node stalk R^{d_i} per node, an edge stalk R^{d_e} per edge, and a
restriction map F_{i<e} (d_e x d_i) for each node-edge incidence. Metric tensors G_i, G_e make each stalk a Hilbert
space; they assemble into the block-diagonal G0 and G1.
"""
from __future__ import annotations

import numpy as np
import scipy.linalg as sla


class Sheaf:
    """`node_dims[i]` = d_i; `edges[e]` = (i, j) oriented head i, tail j; `maps[e]` = (F_{i<e}, F_{j<e})."""

    def __init__(self, node_dims, edges, maps):
        self.node_dims = [int(d) for d in node_dims]
        self.edges = [tuple(e) for e in edges]
        self.maps = [(np.atleast_2d(np.asarray(a, float)), np.atleast_2d(np.asarray(b, float))) for a, b in maps]
        self.edge_dims = [a.shape[0] for a, _ in self.maps]
        self.off = np.concatenate([[0], np.cumsum(self.node_dims)]).astype(int)
        self.eoff = np.concatenate([[0], np.cumsum(self.edge_dims)]).astype(int)
        self.D, self.M = int(self.off[-1]), int(self.eoff[-1])
        for (i, j), (a, b), de in zip(self.edges, self.maps, self.edge_dims):
            assert a.shape == (de, self.node_dims[i]) and b.shape == (de, self.node_dims[j])

    def stalk(self, i):
        return slice(self.off[i], self.off[i + 1])

    def coboundary(self):
        """B: C^0 -> C^1, (Bx)_e = F_{i<e} x_i - F_{j<e} x_j (Eqs. 2-3)."""
        B = np.zeros((self.M, self.D))
        for e, ((i, j), (a, b)) in enumerate(zip(self.edges, self.maps)):
            r = slice(self.eoff[e], self.eoff[e + 1])
            B[r, self.stalk(i)] += a
            B[r, self.stalk(j)] -= b
        return B

    def metrics(self, node_metric, edge_metric):
        """G0 = blkdiag(G_i), G1 = blkdiag(G_e). Each argument: a list of matrices, or of scalars s meaning s*I."""
        def blk(ms, dims):
            return sla.block_diag(*[np.asarray(m, float) if np.ndim(m) == 2 else float(m) * np.eye(d)
                                    for m, d in zip(ms, dims)])
        return blk(node_metric, self.node_dims), blk(edge_metric, self.edge_dims)


def laplacian(B, G0, G1):
    """L_F = B* B with B* = G0^-1 B^T G1 (Eq. 5)."""
    return np.linalg.solve(G0, B.T @ G1 @ B)


def total_variation(x, B, G1):
    """TV(x) = ||Bx||^2_{G1} = sum_e ||F_{i<e} x_i - F_{j<e} x_j||^2_{G_e} (Eq. 4)."""
    y = B @ x
    return float(y @ G1 @ y)


def spectrum(B, G0, G1):
    """Sheaf frequencies and Fourier modes: L U = U Lambda with U^T G0 U = I (Eqs. 19-21)."""
    lam, U = sla.eigh(B.T @ G1 @ B, G0)
    return np.clip(lam, 0.0, None), U


def sft(x, U, G0):
    """Sheaf Fourier Transform s_hat = U^T G0 s (Eq. 22); the inverse is U s_hat (Eq. 24)."""
    return U.T @ G0 @ x


def eigenspaces(lam, tol=1e-8):
    """Index groups of the distinct frequencies mu_k (Eq. 30), lowest first; eigenvalues within `tol` (relative to
    the largest) count as one."""
    scale = max(1.0, float(np.max(np.abs(lam)))) if len(lam) else 1.0
    groups, cur = [], [0]
    for k in range(1, len(lam)):
        if lam[k] - lam[cur[-1]] <= tol * scale:
            cur.append(k)
        else:
            groups.append(np.array(cur))
            cur = [k]
    if len(lam):
        groups.append(np.array(cur))
    return groups


def projector(Uk, G0):
    """P_k = U_k U_k^T G0, the G0-orthogonal projector onto E_k (Eq. 31): independent of the basis inside E_k."""
    return Uk @ Uk.T @ G0


def poly_filter(L, a, x):
    """y = sum_q a_q L^q x (Eq. 37)."""
    y, p = np.zeros_like(x, dtype=float), np.array(x, float)
    for q, aq in enumerate(a):
        if q:
            p = L @ p
        y = y + aq * p
    return y


def frequency_response(a, lam):
    """h(lambda) = sum_q a_q lambda^q (Eq. 38)."""
    lam = np.asarray(lam, float)
    return sum(aq * lam ** q for q, aq in enumerate(a))


def band_basis(U, groups, K):
    """V_K: a G0-orthonormal basis of the band B_K = sum of the eigenspaces in K (Eqs. 48-51)."""
    return U[:, np.concatenate([groups[k] for k in K])] if len(K) else U[:, :0]


def recover(V, S, xS, rcond=1e-8):
    """x = V_K (Psi_S V_K)^+ x_S (Eq. 55); S lists the sampled coordinates. Singular values of Psi_S V_K below
    `rcond` times the largest count as zero, so a band direction the samples cannot see (rank(Psi_S V_K) < b_K,
    Thm. VI.1 fails) gets no weight instead of a blown-up one."""
    return V @ (np.linalg.pinv(V[S], rcond=rcond) @ xS)


def greedy_sampling(V, G0, budget=None, tol=1e-9):
    """Algorithm 1: add the raw coordinate that raises rank(Psi_S V), ties broken by the row energy
    eta = ||e_k^T (G0^1/2 V)[stalk_i, :]||^2 (Eq. 61). Returns the sampled coordinates in order."""
    D, b = V.shape
    budget = b if budget is None else budget
    Vt = sla.sqrtm(G0).real @ V if not np.allclose(G0, np.diag(np.diag(G0))) else np.sqrt(np.diag(G0))[:, None] * V
    eta = np.sum(Vt ** 2, axis=1)
    order = np.argsort(-eta, kind="stable")
    S, Q = [], np.zeros((b, 0))
    while len(S) < budget:
        best = None
        for k in order:
            if k in S:
                continue
            v = V[k]
            resid = v - Q @ (Q.T @ v)
            if np.linalg.norm(resid) > tol * max(1.0, np.linalg.norm(v)):
                best = (k, resid / np.linalg.norm(resid))
                break   # `order` is by eta, so the first rank-raising coordinate is the arg max over C+
        if best is None:
            break
        S.append(int(best[0]))
        Q = np.column_stack([Q, best[1]])
    return S


# --------------------------------------------------------------------------------------- representation sheaves
def representation(sheaf: Sheaf, dictionaries, node_metric, edge_metric, c_e=None, tol=1e-9):
    """The representation sheaf J of `sheaf` over node dictionaries D_i in St(d_i, c_i) (Eqs. 7-12).

    Prop. III.1: an edge dictionary D_e and maps J with F_{i<e} D_i = D_e J_{i<e} exist iff rank(A_e) <= c_e,
    A_e = [F_{i<e} D_i, F_{j<e} D_j] (Eq. 13-14). Prop. III.2: D_e = an orthonormal basis U_e of Im(A_e), completed
    to c_e columns, and J_{i<e} = D_e^T F_{i<e} D_i (Eq. 15). Metrics H_i = D_i^T G_i D_i, H_e = D_e^T G_e D_e
    (Eqs. 10-11). `c_e` None uses c_e = rank(A_e). Returns (J, H0, H1, edge dictionaries)."""
    maps, De_all = [], []
    for e, ((i, j), (a, b)) in enumerate(zip(sheaf.edges, sheaf.maps)):
        A = np.hstack([a @ dictionaries[i], b @ dictionaries[j]])
        Uu, s, _ = np.linalg.svd(A, full_matrices=True)
        r = int(np.sum(s > tol * max(1.0, s[0] if len(s) else 1.0)))
        ce = r if c_e is None else int(c_e[e])
        if r > ce:
            raise ValueError(f"Prop. III.1 fails on edge {e}: rank(A_e) = {r} > c_e = {ce}")
        De = Uu[:, :max(ce, 1)] if r or ce else Uu[:, :1]
        De_all.append(De)
        maps.append((De.T @ a @ dictionaries[i], De.T @ b @ dictionaries[j]))
    J = Sheaf([Dk.shape[1] for Dk in dictionaries], sheaf.edges, maps)
    Gn = [np.asarray(m, float) if np.ndim(m) == 2 else float(m) * np.eye(d)
          for m, d in zip(node_metric, sheaf.node_dims)]
    Ge = [np.asarray(m, float) if np.ndim(m) == 2 else float(m) * np.eye(d)
          for m, d in zip(edge_metric, sheaf.edge_dims)]
    H0 = sla.block_diag(*[Dk.T @ G @ Dk for Dk, G in zip(dictionaries, Gn)])
    H1 = sla.block_diag(*[De.T @ G @ De for De, G in zip(De_all, Ge)])
    return J, H0, H1, De_all


def lift_maps(J: Sheaf, dictionaries, De_all, node_metrics, H_nodes):
    """Metric-compatible lifts F_{i<e} = D_e J_{i<e} H_i^-1 D_i^T G_i (Eq. 26), under which L_F D0 = D0 L_J
    (Thm. IV.1)."""
    maps = []
    for e, ((i, j), (a, b)) in enumerate(zip(J.edges, J.maps)):
        De = De_all[e]
        fi = De @ a @ np.linalg.solve(H_nodes[i], dictionaries[i].T @ node_metrics[i])
        fj = De @ b @ np.linalg.solve(H_nodes[j], dictionaries[j].T @ node_metrics[j])
        maps.append((fi, fj))
    return Sheaf([Dk.shape[0] for Dk in dictionaries], J.edges, maps)
