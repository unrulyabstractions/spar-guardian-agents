"""Checks sheaf.py against the paper's identities on random sheaves; writes data/checks.csv (one row per check).

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/check_sheaf.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheaf as sh  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data"
rng = np.random.default_rng(0)
rows = []


def check(name, err, tol=1e-8):
    rows.append({"check": name, "error": float(err), "tol": tol, "pass": bool(err <= tol)})


def spd(d):
    a = rng.normal(size=(d, d))
    return a @ a.T + d * np.eye(d)


# a random heterogeneous sheaf: 7 nodes of dimensions 1-4 on a connected random graph
dims = [4, 3, 1, 4, 2, 3, 4]
edges = [(0, 1), (0, 2), (1, 2), (1, 3), (3, 4), (4, 5), (5, 6), (6, 0), (2, 5)]
de = [2, 1, 3, 2, 2, 1, 3, 2, 1]
maps = [(rng.normal(size=(d, dims[i])), rng.normal(size=(d, dims[j]))) for (i, j), d in zip(edges, de)]
F = sh.Sheaf(dims, edges, maps)
Gn = [spd(d) for d in dims]
Ge = [spd(d) for d in de]
G0, G1 = F.metrics(Gn, Ge)
B = F.coboundary()
L = sh.laplacian(B, G0, G1)
x, y = rng.normal(size=F.D), rng.normal(size=F.D)

check("TV(x) = <x, L x>_G0 (Eq. 4-5)", abs(sh.total_variation(x, B, G1) - x @ G0 @ L @ x) / abs(x @ G0 @ L @ x))
check("L is G0-selfadjoint: G0 L = (G0 L)^T", np.abs(G0 @ L - (G0 @ L).T).max())
lam, U = sh.spectrum(B, G0, G1)
check("L U = U Lambda", np.abs(L @ U - U * lam).max())
check("U^T G0 U = I (Eq. 21)", np.abs(U.T @ G0 @ U - np.eye(F.D)).max())
check("frequencies >= 0 (L PSD)", max(0.0, -sh.spectrum(B, G0, G1)[0].min()))
check("lambda_l = TV(u_l) (Eq. 25)", max(abs(sh.total_variation(U[:, k], B, G1) - lam[k]) for k in range(F.D)))
s_hat = sh.sft(x, U, G0)
check("inverse SFT recovers x (Eq. 24)", np.abs(U @ s_hat - x).max())
check("Parseval ||x||_G0^2 = sum s_hat^2 (Eq. 36)", abs(x @ G0 @ x - s_hat @ s_hat) / (x @ G0 @ x))
kerdim = int(np.sum(lam < 1e-9))
null = F.D - int(np.sum(np.linalg.svd(B, compute_uv=False) > 1e-9))
check("dim ker L = dim ker B (global sections; Sec. II)", abs(kerdim - null), 0)

# scalar case: d_i = 1, F = 1, G_e = w_e, G0 = I recovers the weighted combinatorial Laplacian (Remark 1)
n = 6
ed = [(i, j) for i in range(n) for j in range(i + 1, n) if rng.random() < 0.6]
w = rng.uniform(0.5, 2, size=len(ed))
S1 = sh.Sheaf([1] * n, ed, [(np.ones((1, 1)), np.ones((1, 1)))] * len(ed))
g0, g1 = S1.metrics([1] * n, list(w))
Lg = np.zeros((n, n))
for (i, j), wij in zip(ed, w):
    Lg[i, i] += wij; Lg[j, j] += wij; Lg[i, j] -= wij; Lg[j, i] -= wij
check("scalar sheaf Laplacian = graph Laplacian (Remark 1)", np.abs(sh.laplacian(S1.coboundary(), g0, g1) - Lg).max())

# repeated eigenvalues: identity maps on R^3 over a graph give every graph frequency 3 times (Supp. S3, Ex. 2)
S3 = sh.Sheaf([3] * n, ed, [(np.eye(3), np.eye(3))] * len(ed))
g0, g1 = S3.metrics([1] * n, list(w))
lam3, U3 = sh.spectrum(S3.coboundary(), g0, g1)
groups = sh.eigenspaces(lam3)
check("connection sheaf: every eigenspace has multiplicity 3", max(abs(len(g) - 3) for g in groups), 0)
P = [sh.projector(U3[:, g], g0) for g in groups]
check("projectors: sum P_k = I (Eq. 33)", np.abs(sum(P) - np.eye(S3.D)).max())
check("projectors: P_k P_l = delta_kl P_k (Eq. 33)",
      max(np.abs(P[k] @ P[l] - (P[k] if k == l else 0)).max() for k in range(len(P)) for l in range(len(P))))
L3 = sh.laplacian(S3.coboundary(), g0, g1)
mu = [lam3[g].mean() for g in groups]
check("L = sum mu_k P_k (Eq. 33)", np.abs(L3 - sum(m * p for m, p in zip(mu, P))).max())
R = np.linalg.qr(rng.normal(size=(3, 3)))[0]
U3r = U3.copy()
U3r[:, groups[2]] = U3[:, groups[2]] @ R
check("projector independent of the basis inside E_k (Eq. 31)",
      np.abs(sh.projector(U3r[:, groups[2]], g0) - P[2]).max())
a = [0.9, -0.3, 0.05]
x3 = rng.normal(size=S3.D)
check("poly filter = sum h(mu_k) P_k x (Eqs. 38, 42)",
      np.abs(sh.poly_filter(L3, a, x3) - sum(sh.frequency_response(a, m) * p @ x3 for m, p in zip(mu, P))).max())

# sampling theorem and Algorithm 1 on the random heterogeneous sheaf
groupsF = sh.eigenspaces(lam)
K = list(range(4))
V = sh.band_basis(U, groupsF, K)
xb = V @ rng.normal(size=V.shape[1])
S = sh.greedy_sampling(V, G0)
check("Alg. 1 reaches rank b with |S| = b (Cor. VI.2)", abs(np.linalg.matrix_rank(V[S]) - V.shape[1]) + abs(len(S) - V.shape[1]), 0)
check("bandlimited x recovered exactly from |S| = b samples (Thm. VI.1)",
      np.abs(sh.recover(V, S, xb[S]) - xb).max() / np.abs(xb).max())

# representation sheaf: Props. III.1-III.2 and Thm. IV.1
c = [2, 2, 1, 2, 1, 2, 2]
Dn = [np.linalg.qr(rng.normal(size=(d, k)))[0] for d, k in zip(dims, c)]
J, H0, H1, De = sh.representation(F, Dn, Gn, Ge, c_e=de)
check("Prop. III.2: F_{i<e} D_i = D_e J_{i<e} on every edge",
      max(max(np.abs(fa @ Dn[i] - De[e] @ ja).max(), np.abs(fb @ Dn[j] - De[e] @ jb).max())
          for e, ((i, j), (fa, fb), (ja, jb)) in enumerate(zip(F.edges, F.maps, J.maps))))
try:
    sh.representation(F, Dn, Gn, Ge, c_e=[0] * len(edges))
    check("Prop. III.1: rank(A_e) > c_e is refused", 1.0, 0)
except ValueError:
    check("Prop. III.1: rank(A_e) > c_e is refused", 0.0, 0)
Hn = [Dk.T @ G @ Dk for Dk, G in zip(Dn, Gn)]
Fl = sh.lift_maps(J, Dn, De, Gn, Hn)
G0l, G1l = Fl.metrics(Gn, Ge)
LF = sh.laplacian(Fl.coboundary(), G0l, G1l)
H0b, H1b = J.metrics(Hn, [d.T @ g @ d for d, g in zip(De, Ge)])
LJ = sh.laplacian(J.coboundary(), H0b, H1b)
import scipy.linalg as sla  # noqa: E402
D0 = sla.block_diag(*Dn)
check("Thm. IV.1: L_F D0 = D0 L_J under metric-compatible lifts (Eq. 27)", np.abs(LF @ D0 - D0 @ LJ).max())
check("Cor. V.1: h(L_F) D0 = D0 h(L_J) (Eq. 44)",
      np.abs(sh.poly_filter(LF, a, D0) - D0 @ sh.poly_filter(LJ, a, np.eye(J.D))).max())
lamJ = sh.spectrum(J.coboundary(), H0b, H1b)[0]
lamF = sh.spectrum(Fl.coboundary(), G0l, G1l)[0]
check("Cor. IV.2: every frequency of L_J is a frequency of L_F",
      max(np.min(np.abs(lamF - lj)) for lj in lamJ))

out = pd.DataFrame(rows)
out.to_csv(OUT / "checks.csv", index=False)
print(out.to_string())
print("all pass:", bool(out["pass"].all()))
