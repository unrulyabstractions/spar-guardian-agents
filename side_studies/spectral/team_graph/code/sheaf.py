"""Sheaf signal processing on a graph, from D'Acunto, Di Nino, Di Lorenzo, Barbarossa, arXiv 2608.01318.

A network sheaf on an undirected graph: node stalks R^{d_i} with metric tensors G_i, edge stalks R^{d_e} with metric
tensors G_e, and restriction maps F_{i<e} in R^{d_e x d_i}. Everything here is dense numpy; our teams have at most
48 agents.

  coboundary B                (Bx)_e = F_{i<e} x_i - F_{j<e} x_j for e = (i, j)                  Eq. (2), (3)
  total variation             TV(x) = |Bx|^2_{G1}                                                 Eq. (4)
  sheaf Laplacian             L = G0^{-1} B^T G1 B                                                Eq. (5), (6)
  Sheaf Fourier Transform     L U = U Lambda, U^T G0 U = I; s_hat = U^T G0 s                      Eq. (19)-(24)
  spectral projectors         P_k = U_k U_k^T G0 over each distinct eigenvalue mu_k              Eq. (30)-(36)
  polynomial filters          h(L) = sum_q a_q L^q, a = pinv(Phi) g                               Eq. (37)-(42)
  sampling theorem            x = V_K (Psi_S V_K)^+ x_S when rank(Psi_S V_K) = b_K               Eq. (54), (55)
  greedy sampling             Algorithm 1
  representation sheaf maps   D_e = orth Im[F_i D_i, F_j D_j], J_{i<e} = D_e^T F_i D_i           Prop. III.1, III.2
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import scipy.linalg as sla

Edge = tuple  # (i, j, F_i, F_j, G_e): head i, tail j, maps d_e x d_i and d_e x d_j, edge metric d_e x d_e


@dataclass
class Sheaf:
    dims: list[int]
    edges: list[Edge]
    node_metrics: list[np.ndarray] | None = None   # G_i; identity when None

    @property
    def offsets(self) -> np.ndarray:
        return np.concatenate([[0], np.cumsum(self.dims)]).astype(int)

    @property
    def D(self) -> int:
        return int(sum(self.dims))

    def G0(self) -> np.ndarray:
        if self.node_metrics is None:
            return np.eye(self.D)
        return sla.block_diag(*self.node_metrics)

    def G1(self) -> np.ndarray:
        return sla.block_diag(*[e[4] for e in self.edges]) if self.edges else np.zeros((0, 0))

    def coboundary(self) -> np.ndarray:
        """B as a block matrix: block (e, i) = F_{i<e} for the head, -F_{j<e} for the tail, Eq. (3)."""
        off = self.offsets
        rows = [e[2].shape[0] for e in self.edges]
        roff = np.concatenate([[0], np.cumsum(rows)]).astype(int)
        B = np.zeros((roff[-1], self.D))
        for k, (i, j, Fi, Fj, _) in enumerate(self.edges):
            B[roff[k]:roff[k + 1], off[i]:off[i + 1]] += Fi
            B[roff[k]:roff[k + 1], off[j]:off[j + 1]] -= Fj
        return B

    def weighted_coboundary(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """B, G1 B (each edge's rows multiplied by its own metric, no dense G1) and the edges' row offsets."""
        B = self.coboundary()
        rows = [e[2].shape[0] for e in self.edges]
        roff = np.concatenate([[0], np.cumsum(rows)]).astype(int)
        GB = np.empty_like(B)
        for k, e in enumerate(self.edges):
            GB[roff[k]:roff[k + 1]] = e[4] @ B[roff[k]:roff[k + 1]]
        return B, GB, roff

    def stiffness(self) -> np.ndarray:
        """M = B^T G1 B, built edge by edge from the blocks of Remark 1 (Eq. 6) without forming B."""
        off = self.offsets
        M = np.zeros((self.D, self.D))
        for i, j, Fi, Fj, Ge in self.edges:
            si, sj = slice(off[i], off[i + 1]), slice(off[j], off[j + 1])
            GFi, GFj = Ge @ Fi, Ge @ Fj
            M[si, si] += Fi.T @ GFi
            M[sj, sj] += Fj.T @ GFj
            M[si, sj] -= Fi.T @ GFj
            M[sj, si] -= Fj.T @ GFi
        return M

    def laplacian(self) -> np.ndarray:
        """L = G0^{-1} B^T G1 B, Eq. (5)."""
        return np.linalg.solve(self.G0(), self.stiffness())


def total_variation(M: np.ndarray, x: np.ndarray) -> float:
    """TV(x) = <x, L x>_{C0} = x^T G0 L x = x^T B^T G1 B x, Eq. (4)."""
    return float(x @ M @ x)


@dataclass
class Spectrum:
    lam: np.ndarray            # sheaf frequencies, ascending
    U: np.ndarray              # sheaf Fourier modes, U^T G0 U = I
    G0: np.ndarray
    mu: np.ndarray             # distinct frequencies
    groups: list[np.ndarray]   # indices of lam in each eigenspace E_k

    def coefficients(self, x: np.ndarray) -> np.ndarray:
        """The SFT, s_hat = U^T G0 s, Eq. (22)."""
        return self.U.T @ (self.G0 @ x)

    def band_energies(self, x: np.ndarray) -> np.ndarray:
        """|P_k s|^2_{G0} for each distinct frequency, Eq. (35); basis-invariant within each eigenspace."""
        c = self.coefficients(x) ** 2
        return np.array([c[g].sum() for g in self.groups])

    def projector(self, ks) -> np.ndarray:
        """sum over k in ks of P_k = U_k U_k^T G0, Eq. (31), (48)."""
        idx = np.concatenate([self.groups[k] for k in ks]) if len(ks) else np.array([], int)
        Uk = self.U[:, idx]
        return Uk @ Uk.T @ self.G0

    def band_basis(self, ks) -> np.ndarray:
        """A G0-orthonormal basis V_K of the band B_K, Eq. (51)."""
        idx = np.concatenate([self.groups[k] for k in ks]) if len(ks) else np.array([], int)
        return self.U[:, idx]


def spectrum(M: np.ndarray, G0: np.ndarray, rel_tol: float = 1e-8) -> Spectrum:
    """The generalized eigendecomposition L U = U Lambda with U^T G0 U = I (Eq. 21), solved as M u = lambda G0 u.
    Eigenvalues closer than rel_tol times the top frequency (or an absolute 1e-10) form one eigenspace."""
    lam, U = sla.eigh(M, G0)
    lam = np.clip(lam, 0.0, None)
    tol = max(rel_tol * (lam[-1] if len(lam) else 0.0), 1e-10)
    groups, start = [], 0
    for k in range(1, len(lam) + 1):
        if k == len(lam) or lam[k] - lam[k - 1] > tol:
            groups.append(np.arange(start, k))
            start = k
    mu = np.array([lam[g].mean() for g in groups])
    return Spectrum(lam, U, G0, mu, groups)


def design_polynomial(mu: np.ndarray, gains: np.ndarray, Q: int) -> np.ndarray:
    """Coefficients a* = pinv(Phi) g of a degree-Q polynomial filter with gains g at the distinct frequencies,
    Phi[k, q] = mu_k^q, Eq. (40)-(41)."""
    Phi = np.vander(mu, Q + 1, increasing=True)
    return np.linalg.pinv(Phi) @ gains


def apply_polynomial(L: np.ndarray, x: np.ndarray, a: np.ndarray) -> np.ndarray:
    """y = sum_q a_q L^q x, Eq. (37), by Horner's rule."""
    y = a[-1] * x
    for q in range(len(a) - 2, -1, -1):
        y = L @ y + a[q] * x
    return y


def sampling_matrix(S, D: int) -> np.ndarray:
    """Psi_S: the rows of I_D at the sampled coordinates, Eq. (45)."""
    Psi = np.zeros((len(S), D))
    Psi[np.arange(len(S)), list(S)] = 1.0
    return Psi


def recoverable(V: np.ndarray, S, tol: float = 1e-9) -> bool:
    """The condition of Theorem VI.1: rank(Psi_S V_K) = b_K, Eq. (54)."""
    if not len(S):
        return V.shape[1] == 0
    return np.linalg.matrix_rank(V[list(S), :], tol=tol) == V.shape[1]


def recover(V: np.ndarray, S, xS: np.ndarray) -> np.ndarray:
    """x = V_K (Psi_S V_K)^+ x_S, Eq. (55)."""
    return V @ (np.linalg.pinv(V[list(S), :]) @ xS)


def greedy_sampling(V: np.ndarray, G0: np.ndarray, tol: float = 1e-9) -> list[int]:
    """Algorithm 1: add the coordinate that raises rank(Psi_S V), ties broken by the largest row energy
    eta = |e_k^T G0^{1/2} V|^2 (Eq. 61), until the rank reaches b or no coordinate raises it."""
    b = V.shape[1]
    Vt = sla.sqrtm(G0).real @ V
    eta = (Vt ** 2).sum(axis=1)
    S: list[int] = []
    r = 0
    while r < b:
        cand = [c for c in range(V.shape[0]) if c not in S and
                np.linalg.matrix_rank(V[S + [c], :], tol=tol) > r]
        if not cand:
            break
        S.append(max(cand, key=lambda c: eta[c]))
        r += 1
    return S


def orth(A: np.ndarray, tol: float = 1e-10) -> np.ndarray:
    """An orthonormal basis of Im(A) from its SVD."""
    U, s, _ = np.linalg.svd(A, full_matrices=False)
    return U[:, s > tol * max(s.max(initial=0.0), 1.0)]


def representation_maps(Fi: np.ndarray, Di: np.ndarray, Fj: np.ndarray, Dj: np.ndarray, ce: int | None = None,
                        tol: float = 1e-10) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Prop. III.1 and III.2: A_e = [F_i D_i, F_j D_j]; when rank(A_e) <= c_e, D_e is an orthonormal basis of Im(A_e)
    completed to c_e columns, and J_{i<e} = D_e^T F_i D_i, J_{j<e} = D_e^T F_j D_j. c_e defaults to rank(A_e)."""
    A = np.hstack([Fi @ Di, Fj @ Dj])
    Ue = orth(A, tol)
    re = Ue.shape[1]
    ce = re if ce is None else ce
    if re > ce:
        raise ValueError(f"rank(A_e) = {re} > c_e = {ce}: no representation sheaf exists on this edge (Prop. III.1)")
    if ce > re:   # complete to St(d_e, c_e) with directions orthogonal to Im(A_e)
        Q, _ = np.linalg.qr(np.hstack([Ue, np.random.default_rng(0).standard_normal((A.shape[0], ce - re))]))
        Ue = Q[:, :ce]
    return Ue, Ue.T @ Fi @ Di, Ue.T @ Fj @ Dj


def procrustes(X: np.ndarray, Y: np.ndarray) -> np.ndarray:
    """R (q x p, orthonormal rows) maximizing tr(R X^T Y) over paired rows of X (n x p) and Y (n x q), q <= p: the
    orthonormal map that best aligns the two frames. It minimizes sum |R x - y|^2 when X^T X is a multiple of I."""
    P, _, Qt = np.linalg.svd(Y.T @ X, full_matrices=False)
    return P @ Qt
