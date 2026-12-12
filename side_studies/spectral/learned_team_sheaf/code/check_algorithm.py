"""Checker: assertions on the team's own sheafdl.py (written by the checker, not by the explorer).

Checks, each printed PASS or FAIL with its numbers; the script exits 1 if any fails.
  1  L = sum_e a_e L_e from explicit coboundaries (eq. 9), symmetric, positive semidefinite; edges oriented small to large.
  2  Lemma 1: [L^k]_uv = 0 when u and v are more than k hops apart in the support of a.
  3  ||L - Z||^2 = a^T Q a - 2 a^T (M^T z + 2 nu) + ||Z||^2 (the expansion behind eq. 19).
  4  Procrustes (eq. 18) returns the closest isometry: beats 5,000 random isometries and every small rotation of itself.
  5  space.project returns a feasible (a, V) no farther from Z than random feasible points and than local moves.
  6  grad_L matches a finite difference of the objective along random symmetric directions (eq. 15).
  7  sparse_code: at most T0 nonzeros per column, exactly T0 almost always, and D S equals the normalised OMP output.
  8  fit: every learned map has orthonormal columns, a in [0, 1]^E with sum m, and the training error does not rise across
     outer iterations by more than 1% of its value (relative), on the gate's sheaf and on noise of formation (a)'s shape.
  9  the stored maps (data/c_maps.npz, data/b_condition_edges.csv) have orthonormal columns.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_team_sheaf/code/check_algorithm.py
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import sheafdl as S  # noqa: E402
import synthetic as G  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = ""):
    print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)
    if not ok:
        FAILS.append(name)


def map_of(space, V, i):
    u, v = space.edges[i]
    k = (int(space.dims[v]), int(space.dims[u]))
    return V[k][list(space.groups[k]).index(i)]


def explicit_laplacian(space, a, V):
    L = np.zeros((space.N, space.N))
    o = space.off
    for i, (u, v) in enumerate(space.edges):
        Ve = map_of(space, V, i)
        B = np.zeros((space.dims[v], space.N))
        B[:, o[u]:o[u + 1]] = -Ve
        B[:, o[v]:o[v + 1]] = np.eye(space.dims[v])
        L += a[i] * B.T @ B
    return L


def main():
    rng = np.random.default_rng(424242)
    dims = [2, 3, 2, 3, 3, 2, 3, 1]
    n = len(dims)
    cand = [(i, j) for i in range(n) for j in range(i + 1, n)]
    space = S.SheafSpace(dims, cand)

    # 1 -------------------------------------------------------------------------------------------------------
    ori = all(space.dims[u] <= space.dims[v] for u, v in space.edges)
    errs, mins, asym = [], [], []
    for _ in range(20):
        V = space.random_maps(rng)
        a = rng.random(space.E)
        L = space.laplacian(a, V)
        errs.append(np.abs(L - explicit_laplacian(space, a, V)).max())
        asym.append(np.abs(L - L.T).max())
        mins.append(np.linalg.eigvalsh(L).min())
    check("1 Laplacian = sum a_e L_e, symmetric, PSD, oriented", ori and max(errs) < 1e-12 and max(asym) < 1e-12
          and min(mins) > -1e-10, f"max |L - sum| {max(errs):.1e}, max asym {max(asym):.1e}, min eig {min(mins):.1e}")

    # 2 -------------------------------------------------------------------------------------------------------
    worst = 0.0
    for _ in range(10):
        a = np.zeros(space.E)
        on = rng.choice(space.E, 9, replace=False)
        a[on] = rng.random(9) + 0.1
        V = space.random_maps(rng)
        L = space.laplacian(a, V)
        g = nx.Graph()
        g.add_nodes_from(range(n))
        g.add_edges_from([tuple(space.edges[i]) for i in on])
        hop = dict(nx.all_pairs_shortest_path_length(g))
        Lk = np.eye(space.N)
        for k in range(0, 6):
            for u in range(n):
                for v in range(n):
                    if hop[u].get(v, np.inf) > k:
                        blk = Lk[space.off[u]:space.off[u + 1], space.off[v]:space.off[v + 1]]
                        worst = max(worst, np.abs(blk).max())
            Lk = Lk @ L
    check("2 Lemma 1 localization of L^k", worst < 1e-12, f"largest block beyond k hops {worst:.1e}")

    # 3 -------------------------------------------------------------------------------------------------------
    errs = []
    for _ in range(20):
        Z = rng.standard_normal((space.N, space.N))
        Z = 0.5 * (Z + Z.T)
        V = space.random_maps(rng)
        a = rng.random(space.E)
        L = space.laplacian(a, V)
        C = space.edge_blocks(Z)
        nu = np.zeros(space.E)
        for k, ids in space.groups.items():
            nu[ids] = np.einsum("eij,eij->e", V[k], C[k])
        z = np.array([np.trace(Z[space.off[u]:space.off[u + 1], space.off[u]:space.off[u + 1]]) for u in range(n)])
        lhs = np.sum((L - Z) ** 2)
        rhs = a @ space.Q @ a - 2 * a @ (space.M.T @ z + 2 * nu) + np.sum(Z ** 2)
        errs.append(abs(lhs - rhs) / lhs)
    check("3 expansion of ||L - Z||^2 behind eq. 19", max(errs) < 1e-10, f"max relative error {max(errs):.1e}")

    # 4 -------------------------------------------------------------------------------------------------------
    gap_rand, gap_local, orth = np.inf, np.inf, 0.0
    for dv, du in ((3, 2), (3, 3), (2, 2), (3, 1)):
        for _ in range(10):
            Cm = rng.standard_normal((dv, du))
            A, sig, Bt = np.linalg.svd(Cm, full_matrices=False)
            Vs = A @ Bt                                    # the formula sheafdl.project uses
            orth = max(orth, np.abs(Vs.T @ Vs - np.eye(du)).max())
            best = np.sum((Vs - Cm) ** 2)
            for _ in range(500):
                Q = S.random_stiefel(rng, dv, du)
                gap_rand = min(gap_rand, np.sum((Q - Cm) ** 2) - best)
            for _ in range(200):
                W = rng.standard_normal((dv, dv)) * 1e-3
                Rr = np.linalg.qr(np.eye(dv) + (W - W.T))[0]
                Rr = Rr * np.sign(np.diag(np.linalg.qr(np.eye(dv) + (W - W.T))[1]))
                gap_local = min(gap_local, np.sum((Rr @ Vs - Cm) ** 2) - best)
    check("4 Procrustes returns the closest isometry", gap_rand >= -1e-12 and gap_local >= -1e-12 and orth < 1e-12,
          f"min gap to random isometries {gap_rand:.2e}, to local rotations {gap_local:.2e}, orth err {orth:.1e}")

    # 5 -------------------------------------------------------------------------------------------------------
    m = 7.0
    worst_r, worst_l, feas = np.inf, np.inf, 0.0
    for _ in range(8):
        Z = rng.standard_normal((space.N, space.N))
        Z = 0.5 * (Z + Z.T) + space.laplacian(rng.random(space.E), space.random_maps(rng))
        a, V = space.project(Z, m, np.full(space.E, m / space.E))
        feas = max(feas, abs(a.sum() - m), max(0, -a.min()), max(0, a.max() - 1))
        for k in V:
            feas = max(feas, np.abs(np.einsum("eji,ejk->eik", V[k], V[k]) - np.eye(k[1])).max())
        best = np.sum((space.laplacian(a, V) - Z) ** 2)
        for _ in range(300):
            ar = S.project_capped_simplex(rng.random(space.E) * 2, m)
            worst_r = min(worst_r, np.sum((space.laplacian(ar, space.random_maps(rng)) - Z) ** 2) - best)
        for _ in range(300):
            ap = S.project_capped_simplex(a + 1e-2 * rng.standard_normal(space.E), m)
            worst_l = min(worst_l, np.sum((space.laplacian(ap, V) - Z) ** 2) - best)
    check("5 projection is feasible and no farther than random or nearby feasible points",
          feas < 1e-6 and worst_r >= -1e-9 and worst_l >= -1e-6 * best,
          f"feasibility err {feas:.1e}, min gap random {worst_r:.3e}, min gap local {worst_l:.3e}")

    # 6 -------------------------------------------------------------------------------------------------------
    r = G.realization(5)
    sp6 = r["space"]
    X = G.signals(r["D"], 150, np.random.default_rng(6))
    a0 = rng.random(sp6.E) * 0.2
    L = sp6.laplacian(a0, sp6.random_maps(rng))
    s = float(np.linalg.eigvalsh(L).max())
    theta = S.default_theta(3, 3)
    Sx = S.sparse_code(S.dictionary(S.powers(L, 3, s), theta), X, 4)
    g = S.grad_L(L, theta, s, Sx, X)
    rel = []
    for _ in range(5):
        Dd = rng.standard_normal(L.shape)
        Dd = 0.5 * (Dd + Dd.T)
        h = 1e-5
        fd = (S.objective(L + h * Dd, theta, s, Sx, X) - S.objective(L - h * Dd, theta, s, Sx, X)) / (2 * h)
        rel.append(abs(fd - np.sum(g * Dd)) / max(abs(fd), 1e-12))
    check("6 grad_L matches finite differences (eq. 15)", max(rel) < 1e-5, f"max relative error {max(rel):.1e}")

    # 7 -------------------------------------------------------------------------------------------------------
    D = r["D"]
    # noisy signals: exactly 4-sparse noiseless signals let OMP stop early at 8 because the residual is already zero
    Xt = G.signals(D, 400, np.random.default_rng(7))
    Xt = Xt + 0.05 * Xt.std() * np.random.default_rng(77).standard_normal(Xt.shape)
    ok7, detail = True, []
    for T0 in (1, 2, 4, 8):
        Sc = S.sparse_code(D, Xt, T0)
        nnz = (np.abs(Sc) > 0).sum(0)
        nrm = np.linalg.norm(D, axis=0)
        from sklearn.linear_model import orthogonal_mp
        Sw = orthogonal_mp(D / nrm, Xt, n_nonzero_coefs=T0)
        same = np.abs(D @ Sc - (D / nrm) @ Sw).max()
        ok7 &= nnz.max() <= T0 and np.mean(nnz == T0) > 0.95 and same < 1e-8
        detail.append(f"T0 {T0}: max nnz {nnz.max()}, share at T0 {np.mean(nnz == T0):.3f}, |DS - DwSw| {same:.1e}")
    check("7 code step reaches its sparsity", ok7, "; ".join(detail))

    # 8 -------------------------------------------------------------------------------------------------------
    runs8 = []
    for ratio, seed in ((1.5, 11), (5, 12)):
        rr = G.realization(seed)
        Xr = G.signals(rr["D"], int(ratio * rr["space"].N), np.random.default_rng(seed + 50))
        runs8.append((f"gate sheaf T/N {ratio}", Xr, rr["space"], float(rr["is_true"].sum()), 4))
    dims_a = [2] + [3] * 8
    sp_a = S.SheafSpace(dims_a, [(i, j) for i in range(9) for j in range(i + 1, 9)])
    runs8.append(("noise, formation (a) shape n = 8", np.random.default_rng(13).standard_normal((sp_a.N, 14)), sp_a,
                  sp_a.E // 2, 3))
    for name, Xr, sp, m8, T0 in runs8:
        f = S.fit(Xr, sp, R=3, K=3, T0=T0, m=m8, n_iter=30, n_mm=3, seed=0)
        h = np.array(f["history"])
        rise = max(0.0, max((h[t] - h[:t].min()) / h[:t].min() for t in range(1, len(h))))
        orth = max(np.abs(np.einsum("eji,ejk->eik", f["V"][k], f["V"][k]) - np.eye(k[1])).max() for k in f["V"])
        feas = max(abs(f["a"].sum() - m8), max(0, -f["a"].min()), max(0, f["a"].max() - 1))
        Lchk = np.abs(f["L"] - explicit_laplacian(sp, f["a"], f["V"])).max()
        check(f"8 fit on {name}", orth < 1e-10 and feas < 1e-6 and Lchk < 1e-10 and rise < 0.01,
              f"map orth err {orth:.1e}, selector err {feas:.1e}, |L - sum| {Lchk:.1e}, "
              f"NMSE first {h[0]:.4f} min {h.min():.4f} last {h[-1]:.4f}, largest rise {rise:.4f} of the running "
              f"minimum, rises above 1% in {int(np.sum([(h[t] - h[:t].min()) / h[:t].min() > 0.01 for t in range(1, len(h))]))} "
              f"of {len(h) - 1} iterations")

    # 9 -------------------------------------------------------------------------------------------------------
    z = np.load(DATA / "c_maps.npz")
    oc = max(np.abs(Vm.T @ Vm - np.eye(Vm.shape[1])).max() for Vm in z["maps"])
    be = pd.read_csv(DATA / "b_condition_edges.csv")
    ob = 0.0
    for _, row in be.iterrows():
        vals = np.array(ast.literal_eval(row["map"]))
        dv, du = (3, 2) if len(vals) == 6 else (3, 3)
        Vm = vals.reshape(dv, du)
        ob = max(ob, np.abs(Vm.T @ Vm - np.eye(du)).max())
    check("9 stored maps have orthonormal columns", oc < 1e-8 and ob < 1e-3,
          f"c_maps.npz ({len(z['maps'])} maps) err {oc:.1e}; b_condition_edges.csv ({len(be)} maps, rounded to 4 "
          f"decimals) err {ob:.1e}")

    print("FAILED:", FAILS if FAILS else "none")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
