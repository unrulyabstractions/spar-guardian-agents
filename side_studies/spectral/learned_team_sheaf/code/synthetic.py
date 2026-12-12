"""The paper's synthetic two-layer sheaf (Section V, Fig. 1) at our own choices where the paper gives none.

Two layers of 20 nodes: layer 1 stalks R^2, layer 2 stalks R^3, N = 100. Nodes sit at uniform random points of the unit
square. Inside a layer each node links to its 4 nearest nodes (symmetrised); across layers each node links to the
nearest node of the other layer. This gives a chance level near the paper's 0.163. Intra-layer maps are Haar-random in SO(2) and SO(3); inter-layer maps are Haar-random in
St(3, 2). Every pair of the 40 nodes is a candidate edge (780 candidates). The R = 3 generating kernels of order K = 3
are fitted to a low-pass, a band-pass and a high-pass shape in lambda / lambda_max.
"""
from __future__ import annotations

import numpy as np

import sheafdl as S

N_LAYER = 20
DIMS = [2] * N_LAYER + [3] * N_LAYER
R, K, T0 = 3, 3, 4


def knn_edges(P, k):
    d = np.linalg.norm(P[:, None] - P[None], axis=2)
    np.fill_diagonal(d, np.inf)
    out = set()
    for i in range(len(P)):
        for j in np.argsort(d[i])[:k]:
            out.add((min(i, j), max(i, j)))
    return out


def true_kernels():
    mu = np.linspace(0, 1, 60)
    shapes = [0.8 * np.exp(-4 * mu), 0.25 * np.sin(np.pi * mu), 0.2 * mu ** 3]
    V = np.vander(mu, K + 1, increasing=True)
    return np.stack([np.linalg.lstsq(V, sh, rcond=None)[0] for sh in shapes])


def realization(seed):
    rng = np.random.default_rng(seed)
    A, B = rng.random((N_LAYER, 2)), rng.random((N_LAYER, 2))
    true = knn_edges(A, 4) | {(i + N_LAYER, j + N_LAYER) for i, j in knn_edges(B, 4)}
    dAB = np.linalg.norm(A[:, None] - B[None], axis=2)
    true |= {(i, int(np.argmin(dAB[i])) + N_LAYER) for i in range(N_LAYER)}
    true |= {(int(np.argmin(dAB[:, j])), j + N_LAYER) for j in range(N_LAYER)}
    n = 2 * N_LAYER
    cand = [(i, j) for i in range(n) for j in range(i + 1, n)]
    space = S.SheafSpace(DIMS, cand)
    is_true = np.array([(min(u, v), max(u, v)) in true for u, v in space.edges], dtype=float)
    V = {}
    for k, ids in space.groups.items():
        V[k] = np.stack([S.random_rotation(rng, k[0]) if k[0] == k[1] else S.random_stiefel(rng, *k) for _ in ids])
    L = space.laplacian(is_true, V)
    s = float(np.linalg.eigvalsh(L).max())
    theta = true_kernels()
    D = S.dictionary(S.powers(L, K, s), theta)
    return {"space": space, "is_true": is_true, "V": V, "L": L, "D": D, "theta": theta, "s": s, "rng": rng}


def signals(D, T, rng, T0=T0):
    n_atoms = D.shape[1]
    Sx = np.zeros((n_atoms, T))
    for t in range(T):
        idx = rng.choice(n_atoms, T0, replace=False)
        Sx[idx, t] = rng.standard_normal(T0)
    return D @ Sx
