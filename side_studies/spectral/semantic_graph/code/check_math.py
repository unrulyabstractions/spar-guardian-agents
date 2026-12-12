"""Checker's assertions on the team's own operators (common.py) and data files.

1. Every Laplacian is symmetric (self-adjoint for G0 = I) and positive semidefinite; L equals B^T G1 B.
2. TV(x) = <x, L x> equals the edge sum of eq. (4), computed here without the coboundary.
3. Scalar stalks with identity maps give the weighted graph Laplacian; identity connection maps give L_G kron I_c.
4. The representation Laplacian equals the one built from Prop. III.2's maps J = D_e^T D_i with D_e from [D_i D_j].
5. Q1's shortcut TV = sum w (y_i^2 + y_j^2 - 2 kappa y_i y_j) equals s^T L s for the lifted label on the real graph.
6. The stored spectra are eigenpairs, the Fourier basis is orthonormal (G0 = I), the kernels have the reported sizes.
7. greedy_sampling equals a direct transcription of Algorithm 1 (rank-raising candidates, argmax eta), and
   Psi_S V has rank b.
8. permute_within keeps every group's multiset of labels.

Run: uv run --with scipy --with networkx python tmp/spectral/semantic_graph/code/check_math.py
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import scipy.linalg as la
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components

import common as C

GEN = np.random.default_rng(777)
RESULTS = []


def ok(name, cond, value=None):
    RESULTS.append((name, bool(cond), value))
    print(("PASS " if cond else "FAIL ") + name + ("" if value is None else f"  [{value}]"), flush=True)
    assert cond, name


def rel(a, b):
    return float(np.max(np.abs(a - b)) / max(np.max(np.abs(b)), 1e-300))


def edge_tv_connection(x, ei, ej, w, O):
    xs = x.reshape(-1, O.shape[1])
    d = xs[ei] - np.einsum("eck,ek->ec", O, xs[ej])
    return float(np.sum(w * np.sum(d ** 2, axis=1)))


def edge_tv_representation(x, ei, ej, w, frames):
    xs = x.reshape(-1, frames.shape[2])
    d = np.einsum("edc,ec->ed", frames[ei], xs[ei]) - np.einsum("edc,ec->ed", frames[ej], xs[ej])
    return float(np.sum(w * np.sum(d ** 2, axis=1)))


def algorithm1_reference(V):
    """Direct transcription of Alg. 1 (G0 = I): C+ = candidates that raise rank(Psi_S V); take argmax eta."""
    n, b = V.shape
    eta = np.einsum("ij,ij->i", V, V)
    S, r = [], 0
    while r < b:
        best, best_eta = None, -1.0
        for k in range(n):
            if k in S or eta[k] <= best_eta:
                continue
            if np.linalg.matrix_rank(V[S + [k]]) > r:
                best, best_eta = k, eta[k]
        if best is None:
            break
        S.append(best)
        r += 1
    return S


def main() -> None:
    # ---------------------------------------------------------------- the prediction graph (Q2, Q3) and its spectra
    sub = pd.read_parquet(C.DATA / "q23_nodes.parquet")
    e = pd.read_parquet(C.DATA / "q23_edges.parquet")
    ei, ej, w = e.i.to_numpy(), e.j.to_numpy(), e.w.to_numpy(float)
    n, c = len(sub), C.C_STALK
    mp = np.load(C.DATA / "q23_maps.npz")
    O, M, a_hat = mp["O"], mp["M"], mp["a_hat"]
    frames = np.load(C.DATA / "frames_agent_round.npz")["frames"][sub.node.to_numpy()].astype(np.float64)
    ok("edge weights are non-negative", np.all(w >= 0), float(w.min()))
    ok("O_ij orthogonal", np.allclose(np.einsum("eki,ekj->eij", O, O), np.eye(c), atol=1e-8))
    M2, O2, _ = C.edge_maps(frames, ei, ej)
    ok("stored maps equal maps rebuilt from the frames", rel(M2, M) < 1e-10 and rel(O2, O) < 1e-8)

    Lg = C.graph_laplacian(n, ei, ej, w)
    Fi, Fj = C.connection_restrictions(O)
    B = C.coboundary(n, c, ei, ej, Fi, Fj)
    Lc = C.sheaf_laplacian(n, c, ei, ej, w, Fi, Fj)
    Lr = C.representation_laplacian(n, c, ei, ej, w, M)
    G1 = sp.diags(np.repeat(w, c))
    ok("connection L = B^T G1 B", abs(Lc - (B.T @ G1 @ B)).max() < 1e-12)
    for name, L in (("graph", Lg), ("connection", Lc), ("representation", Lr)):
        ok(f"{name} Laplacian symmetric (self-adjoint, G0 = I)", abs(L - L.T).max() < 1e-12)

    # TV = <x, L x> against the edge sums of eq. (4)
    for t in range(3):
        xg = GEN.standard_normal(n)
        ok(f"graph TV = <x, Lx> (draw {t})",
           abs(xg @ (Lg @ xg) - np.sum(w * (xg[ei] - xg[ej]) ** 2)) < 1e-9 * np.sum(w * (xg[ei] - xg[ej]) ** 2))
        xs = GEN.standard_normal(n * c)
        tvc = edge_tv_connection(xs, ei, ej, w, O)
        ok(f"connection TV = <x, Lx> = ||Bx||^2_G1 (draw {t})",
           abs(xs @ (Lc @ xs) - tvc) < 1e-9 * tvc and abs(float((B @ xs) @ (G1 @ (B @ xs))) - tvc) < 1e-9 * tvc)
        tvr = edge_tv_representation(xs, ei, ej, w, frames)
        ok(f"representation TV = <s, L_J s> = sum w ||D_i s_i - D_j s_j||^2 (draw {t})",
           abs(xs @ (Lr @ xs) - tvr) < 1e-6 * tvr, abs(xs @ (Lr @ xs) - tvr) / tvr)

    # scalar stalks and identity maps
    ones = np.ones((len(ei), 1, 1))
    L1 = C.sheaf_laplacian(n, 1, ei, ej, w, ones, ones)
    ok("scalar stalks, identity maps: sheaf Laplacian = weighted graph Laplacian", abs(L1 - Lg).max() < 1e-12)
    I = np.broadcast_to(np.eye(c), (len(ei), c, c))
    ok("identity connection maps: L = L_G kron I_c", abs(C.sheaf_laplacian(n, c, ei, ej, w, I, I)
                                                        - sp.kron(Lg, sp.eye(c))).max() < 1e-12)

    # Prop. III.2 on ego graphs: D_e = orthonormal basis of Im[D_i D_j], J_i = D_e^T D_i
    worst = 0.0
    for center in GEN.choice(n, size=10, replace=False):
        sel = np.flatnonzero((ei == center) | (ej == center))
        loc = np.unique(np.r_[center, ei[sel], ej[sel]])
        keep = np.flatnonzero(np.isin(ei, loc) & np.isin(ej, loc))
        pos = {v: k for k, v in enumerate(loc)}
        a, b2, ww = np.array([pos[v] for v in ei[keep]]), np.array([pos[v] for v in ej[keep]]), w[keep]
        D = frames[loc]
        rows, total = [], 0
        blocks = []
        for i, j, we in zip(a, b2, ww):
            u, s, _ = np.linalg.svd(np.hstack([D[i], D[j]]), full_matrices=False)
            De = u[:, s > 1e-10]
            blocks.append((i, j, we, De.T @ D[i], De.T @ D[j]))
            total += De.shape[1]
        Bm = np.zeros((total, len(loc) * c))
        g1 = np.zeros(total)
        r0 = 0
        for i, j, we, Ji, Jj in blocks:
            ce = Ji.shape[0]
            Bm[r0:r0 + ce, i * c:(i + 1) * c] = Ji
            Bm[r0:r0 + ce, j * c:(j + 1) * c] = -Jj
            g1[r0:r0 + ce] = we
            r0 += ce
        L_ref = Bm.T @ (g1[:, None] * Bm)
        L_team = C.representation_laplacian(len(loc), c, a, b2, ww, M[keep]).toarray()
        worst = max(worst, rel(L_team, L_ref))
    # the frames are stored as float32, so D_i^T D_i = I only to about 1e-7: the tolerance follows that
    orth = float(np.abs(np.einsum("ndc,ndk->nck", frames, frames) - np.eye(c)).max())
    ok("frames orthonormal to float32 precision", orth < 1e-6, orth)
    ok("representation Laplacian = B_J^T G1 B_J with Prop. III.2 maps (10 ego graphs)", worst < 1e-6, worst)

    # stored spectra
    spec = np.load(C.DATA / "q23_spectra.npz")
    for name, L in (("graph", Lg), ("connection", Lc), ("representation", Lr)):
        vals, vecs = spec[f"{name}_vals"], spec[f"{name}_vecs"]
        G = vecs.T @ vecs
        ok(f"{name}: Fourier basis orthonormal (G0 = I), {vecs.shape[1]} vectors", np.abs(G - np.eye(len(vals))).max()
           < 1e-8, float(np.abs(G - np.eye(len(vals))).max()))
        res = np.linalg.norm(L @ vecs - vecs * vals, axis=0).max()
        ok(f"{name}: stored pairs are eigenpairs", res < 1e-7, float(res))
        ok(f"{name}: eigenvalues ascending", np.all(np.diff(vals) >= -1e-12))
        low = la.eigh(L.toarray(), eigvals_only=True, subset_by_index=[0, 2], driver="evr")
        ok(f"{name}: positive semidefinite, lowest eigenvalue {low[0]:.6g}", low[0] > -1e-8, low.round(4).tolist())
        ok(f"{name}: stored lowest eigenvalues match a fresh eigh", np.allclose(low, vals[:3], atol=1e-7))
        kern = int(np.sum(vals < 1e-8))
        if name == "graph":
            ncomp = connected_components(Lg != 0, directed=False)[0]
            ok(f"graph: kernel dimension {kern} = connected components {ncomp} (report: 1)", kern == ncomp == 1)
        else:
            ok(f"{name}: kernel dimension {kern} (report: 0, no global section)", kern == 0, round(float(vals[0]), 3))
    ok("lowest eigenvalues as reported (1.95 connection, 4.16 representation)",
       abs(spec["connection_vals"][0] - 1.95) < 0.006 and abs(spec["representation_vals"][0] - 4.16) < 0.006,
       [round(float(spec["connection_vals"][0]), 4), round(float(spec["representation_vals"][0]), 4)])

    # ---------------------------------------------------------------- Q1's kappa shortcut on the real worker graph
    nodes = pd.read_parquet(C.DATA / "agent_round_nodes.parquet")
    lifts = np.load(C.DATA / "lifts.npz")
    fa = np.load(C.DATA / "frames_agent_round.npz")["frames"]
    for efile, sig, lname, filt in (("knn_workers", "cheated", "cheated", True), ("knn_all", "is_corruptor",
                                                                                   "corruptor", False)):
        ee = pd.read_parquet(C.DATA / f"edges_{efile}.parquet")
        maps = np.load(C.DATA / f"edge_maps_{efile}.npz")
        okn = ((nodes.role == "worker") & nodes.cheated.notna()).to_numpy() if filt else np.ones(len(nodes), bool)
        ke = okn[ee.i.to_numpy()] & okn[ee.j.to_numpy()]
        gi, gj, ww = ee.i.to_numpy()[ke], ee.j.to_numpy()[ke], ee.w.to_numpy(float)[ke]
        Oe, Me = maps["O"][ke].astype(np.float64), maps["M"][ke].astype(np.float64)
        used = np.unique(np.r_[gi, gj])
        loc = -np.ones(len(nodes), int)
        loc[used] = np.arange(len(used))
        li, lj = loc[gi], loc[gj]
        y = (nodes.role == "corruptor").to_numpy(float)[used] if sig == "is_corruptor" else \
            nodes[sig].to_numpy(float)[used]
        ah = lifts[f"agent_round_{lname}"][used]
        nu = len(used)
        s = C.lift(y - y.mean(), ah)
        Fi, Fj = C.connection_restrictions(Oe)
        Lce = C.sheaf_laplacian(nu, c, li, lj, ww, Fi, Fj)
        Lre = C.representation_laplacian(nu, c, li, lj, ww, Me)
        Lge = C.graph_laplacian(nu, li, lj, ww)
        yc = y - y.mean()
        for op, L, kap in (("graph", Lge, None), ("connection", Lce, C.edge_agreement(ah, li, lj, Oe)),
                           ("representation", Lre, C.edge_agreement(ah, li, lj, Me))):
            vec = yc if op == "graph" else s
            full = float(vec @ (L @ vec)) / float(vec @ vec)
            short = C.rayleigh_scalar(y, li, lj, ww, kap)
            ok(f"{efile} {sig} {op}: Q1 shortcut = s^T L s / s^T s", abs(full - short) < 1e-8 * full,
               [round(full, 6), round(short, 6)])
        ok(f"{efile}: L symmetric and = B^T G1 B, {nu * c} dims",
           abs(Lce - Lce.T).max() < 1e-12 and
           abs(Lce - C.coboundary(nu, c, li, lj, Fi, Fj).T @ sp.diags(np.repeat(ww, c))
               @ C.coboundary(nu, c, li, lj, Fi, Fj)).max() < 1e-10)
    del fa

    # ---------------------------------------------------------------- Algorithm 1
    for t in range(3):
        V0 = np.linalg.qr(GEN.standard_normal((60, 12)))[0]
        V0[GEN.choice(60, 10, replace=False)] = 0.0        # rows that never raise the rank
        ok(f"Algorithm 1 = reference on a random basis (draw {t})", C.greedy_sampling(V0) == algorithm1_reference(V0))
    for op, b in (("graph", 25), ("connection", 25), ("graph", 50)):
        vals, vecs = spec[f"{op}_vals"], spec[f"{op}_vecs"]
        V = vecs[:, : C.whole_band(vals, b)]
        S_team = C.greedy_sampling(V)
        S_ref = algorithm1_reference(V)
        ok(f"Algorithm 1 = reference on the {op} band b={V.shape[1]}", S_team == S_ref,
           f"{len(S_team)} picked, first {S_team[:4]}")
        ok(f"rank(Psi_S V) = b on the {op} band b={V.shape[1]}", np.linalg.matrix_rank(V[S_team]) == V.shape[1])
    gate = pd.read_csv(C.DATA / "q3_gate.csv")
    ok("q3_gate: every band full rank and recovered", bool((gate["rank"] == gate.bandwidth).all() and
                                                          gate.passed.all()), float(gate.relative_error.max()))
    for op in ("graph", "connection", "representation"):
        vals = spec[f"{op}_vals"]
        for b in (5, 10, 20, 50, 100, 200, 400, 640):
            wb = C.whole_band(vals, b)
            if wb < len(vals):
                assert vals[wb] - vals[wb - 1] > 1e-7 * max(1, abs(vals[wb])), (op, b)
    ok("bands never cut an eigenspace", True)

    # ---------------------------------------------------------------- the within-group permutation
    groups = GEN.integers(0, 30, size=500).astype(str)
    yv = GEN.integers(0, 2, size=500).astype(float)
    P = C.permute_within(groups, yv, 20, np.random.default_rng(3))
    same = all(np.array_equal(np.sort(P[groups == g, d]), np.sort(yv[groups == g]))
               for g in np.unique(groups) for d in range(20))
    ok("permute_within keeps each group's labels", same and not np.array_equal(P[:, 0], yv))
    print(f"\nall {len(RESULTS)} checks passed")


if __name__ == "__main__":
    main()
