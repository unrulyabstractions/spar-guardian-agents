"""Checks that sheaf.py satisfies the paper's identities on synthetic sheaves, before it touches our data.
Writes data/check_sheaf.csv (check, error, passed) and exits 1 if any check fails.

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/check_sheaf.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.linalg as sla
from scipy.stats import ortho_group

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheaf as S  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
rng = np.random.default_rng(7)
rows = []


def check(name: str, err: float, tol: float = 1e-8) -> None:
    rows.append({"check": name, "error": float(err), "passed": bool(err <= tol)})


def spd(d: int) -> np.ndarray:
    A = rng.standard_normal((d, d))
    return A @ A.T + d * np.eye(d)


# 1. GSP special case: scalar stalks, F = 1, G_e = w_e gives the weighted combinatorial Laplacian (Remark 1)
N = 6
W = np.triu(rng.uniform(0, 1, (N, N)) * (rng.uniform(size=(N, N)) < 0.6), 1)
W = W + W.T
edges = [(i, j, np.ones((1, 1)), np.ones((1, 1)), np.array([[W[i, j]]])) for i in range(N) for j in range(i + 1, N)
         if W[i, j] > 0]
sh = S.Sheaf([1] * N, edges)
check("GSP case: L equals D - W", np.abs(sh.laplacian() - (np.diag(W.sum(1)) - W)).max())

# 2. a general sheaf with heterogeneous stalks and metrics
dims = [3, 2, 4, 2, 3]
pairs = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 4), (1, 3)]
edges = []
for i, j in pairs:
    de = int(rng.integers(1, 4))
    edges.append((i, j, rng.standard_normal((de, dims[i])), rng.standard_normal((de, dims[j])), spd(de)))
sh = S.Sheaf(dims, edges, [spd(d) for d in dims])
B, G0, G1 = sh.coboundary(), sh.G0(), sh.G1()
M = sh.stiffness()
L = sh.laplacian()
check("stiffness from blocks equals B^T G1 B", np.abs(M - B.T @ G1 @ B).max())
check("L is G0-selfadjoint: G0 L symmetric", np.abs(G0 @ L - (G0 @ L).T).max())
x = rng.standard_normal(sh.D)
check("TV(x) = |Bx|^2_G1 = <x, Lx>_C0", abs(S.total_variation(M, x) - x @ G0 @ L @ x) / abs(x @ G0 @ L @ x))
sp = S.spectrum(M, G0)
check("L U = U Lambda", np.abs(L @ sp.U - sp.U * sp.lam).max())
check("U^T G0 U = I", np.abs(sp.U.T @ G0 @ sp.U - np.eye(sh.D)).max())
check("TV of each Fourier mode equals its frequency (Eq. 25)",
      max(abs(S.total_variation(M, sp.U[:, k]) - sp.lam[k]) for k in range(sh.D)))
check("Parseval (Eq. 36)", abs(sp.band_energies(x).sum() - x @ G0 @ x) / (x @ G0 @ x))
check("inverse SFT returns the signal (Eq. 24)", np.abs(sp.U @ sp.coefficients(x) - x).max())

# 3. connection-graph sheaf (Supp. Example 2): consistent orthogonal maps repeat every graph eigenvalue c times
c, N = 3, 5
Os = [ortho_group.rvs(c, random_state=k) for k in range(N)]
Wc = np.ones((N, N)) - np.eye(N)
Wc[0, 2] = Wc[2, 0] = 0.0
edges = [(i, j, Os[i], Os[j], np.eye(c)) for i in range(N) for j in range(i + 1, N) if Wc[i, j] > 0]
sh = S.Sheaf([c] * N, edges)
sp = S.spectrum(sh.stiffness(), sh.G0())
lap_g = np.linalg.eigvalsh(np.diag(Wc.sum(1)) - Wc)
check("connection graph: spectrum is the graph spectrum repeated c times",
      np.abs(np.sort(np.repeat(lap_g, c)) - sp.lam).max(), 1e-8)
check("connection graph: every eigenspace has dimension divisible by c",
      float(any(len(g) % c for g in sp.groups)), 0)
# global sections are in the kernel: x_i = O_i^T v for one v
v = rng.standard_normal(c)
xs = np.concatenate([Os[i].T @ v for i in range(N)])
check("a global section has zero total variation", S.total_variation(sh.stiffness(), xs))
E = sp.band_energies(xs)
check("a global section lies in the kernel band", 1 - E[0] / E.sum())
# projectors: idempotent, mutually orthogonal, sum to I, L = sum mu_k P_k (Eq. 33)
Ps = [sp.projector([k]) for k in range(len(sp.groups))]
check("P_k P_l = delta_kl P_k", max(np.abs(Ps[a] @ Ps[b] - (Ps[a] if a == b else 0)).max()
                                     for a in range(len(Ps)) for b in range(len(Ps))))
check("sum of projectors is I", np.abs(sum(Ps) - np.eye(sh.D)).max())
check("L = sum mu_k P_k", np.abs(sh.laplacian() - sum(m * P for m, P in zip(sp.mu, Ps))).max())
# projectors do not depend on the basis chosen inside a repeated eigenspace
k = int(np.argmax([len(g) for g in sp.groups]))
g = sp.groups[k]
R = ortho_group.rvs(len(g), random_state=3)
U2 = sp.U.copy()
U2[:, g] = sp.U[:, g] @ R
check("P_k invariant to a rotation inside E_k", np.abs(U2[:, g] @ U2[:, g].T - sp.U[:, g] @ sp.U[:, g].T).max())

# 4. polynomial filter with Q >= K - 1 interpolates any mask exactly (Eq. 40-42)
gains = rng.uniform(size=len(sp.mu))
a = S.design_polynomial(sp.mu, gains, len(sp.mu) - 1)
x2 = rng.standard_normal(sh.D)
y = S.apply_polynomial(sh.laplacian(), x2, a)
check("polynomial filter equals sum g_k P_k x", np.abs(y - sum(gk * P @ x2 for gk, P in zip(gains, Ps))).max(), 1e-6)

# 5. sampling theorem and Algorithm 1 on the heterogeneous sheaf of part 2
sh = S.Sheaf(dims, [(i, j, rng.standard_normal((2, dims[i])), rng.standard_normal((2, dims[j])), spd(2))
                    for i, j in pairs], [spd(d) for d in dims])
sp = S.spectrum(sh.stiffness(), sh.G0())
ks = list(range(4))
V = sp.band_basis(ks)
xb = V @ rng.standard_normal(V.shape[1])
Ssel = S.greedy_sampling(V, sh.G0())
check("greedy sampling reaches rank b with exactly b samples (Cor. VI.2)", abs(len(Ssel) - V.shape[1]))
check("greedy sampling set satisfies rank(Psi_S V) = b (Eq. 54)", float(not S.recoverable(V, Ssel)), 0)
check("bandlimited signal recovered exactly (Eq. 55)", np.abs(S.recover(V, Ssel, xb[Ssel]) - xb).max(), 1e-8)
check("projector onto the band fixes a bandlimited signal (Eq. 50)", np.abs(sp.projector(ks) @ xb - xb).max())

# 6. representation sheaf: Prop. III.2 commutativity and Theorem IV.1 intertwining with lifted maps (Eq. 26)
d, cs = 12, [3, 2, 3, 2]
Ds = [np.linalg.qr(rng.standard_normal((d, ci)))[0] for ci in cs]
pairs4 = [(0, 1), (1, 2), (2, 3), (0, 3), (0, 2)]
Jedges, Fedges, De = [], [], []
for i, j in pairs4:
    De_, Ji, Jj = S.representation_maps(np.eye(d), Ds[i], np.eye(d), Ds[j])
    check(f"Prop. III.2 commutativity F_i D_i = D_e J_i on edge {i}-{j}", np.abs(Ds[i] - De_ @ Ji).max())
    Jedges.append((i, j, Ji, Jj, np.eye(Ji.shape[0])))
    # Eq. (26) with G_i = I, H_i = I: F_{i<e} = D_e J_{i<e} D_i^T
    Fedges.append((i, j, De_ @ Ji @ Ds[i].T, De_ @ Jj @ Ds[j].T, np.eye(d)))
shJ = S.Sheaf(cs, Jedges)
shF = S.Sheaf([d] * 4, Fedges)
D0 = sla.block_diag(*Ds)
check("Theorem IV.1: L_F D0 = D0 L_J", np.abs(shF.laplacian() @ D0 - D0 @ shJ.laplacian()).max())
spJ = S.spectrum(shJ.stiffness(), shJ.G0())
check("Cor. IV.2: every eigenvalue of L_J is an eigenvalue of L_F",
      max(np.min(np.abs(np.linalg.eigvalsh(shF.stiffness()) - l)) for l in spJ.lam), 1e-8)
# with identity signal maps (our embedding sheaf), TV in J equals TV of the reconstructed raw signals
s = rng.standard_normal(sum(cs))
offs = np.concatenate([[0], np.cumsum(cs)])
raw_tv = sum(np.sum((Ds[i] @ s[offs[i]:offs[i + 1]] - Ds[j] @ s[offs[j]:offs[j + 1]]) ** 2) for i, j in pairs4)
check("identity signal sheaf: TV_J(s) = sum |D_i s_i - D_j s_j|^2", abs(S.total_variation(shJ.stiffness(), s) - raw_tv))

# 7. Procrustes recovers a known orthonormal map
R0 = np.linalg.qr(rng.standard_normal((8, 4)))[0].T
X = np.linalg.qr(rng.standard_normal((500, 8)))[0] * np.sqrt(500)   # whitened: X^T X = 500 I
check("Procrustes recovers R from Y = R X on whitened X", np.abs(S.procrustes(X, X @ R0.T) - R0).max(), 1e-8)

out = pd.DataFrame(rows)
DATA.mkdir(parents=True, exist_ok=True)
out.to_csv(DATA / "check_sheaf.csv", index=False)
print(out.to_string(index=False))
print(f"{out.passed.sum()} of {len(out)} checks passed")
sys.exit(0 if out.passed.all() else 1)
