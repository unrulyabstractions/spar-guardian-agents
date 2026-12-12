"""The checker's assertions on the team's own operators, built from our data by team.py (not synthetic sheaves).

On a fixed-seed sample of held-out runs (rounds 1 to 6 of each), for every graph and signal that spectra.py computes:
  1. M = B^T G1 B from the edge blocks equals the product of the dense matrices, and M is symmetric.
  2. L = G0^-1 B^T G1 B is positive semidefinite and G0-self-adjoint (G0 L symmetric).
  3. TV(x) = |Bx|^2_G1 = <x, L x>_G0 for the observed signal.
  4. Scalar ladder with unit maps: L equals the weighted graph Laplacian D - W of the round's graph.
  5. The kernel's dimension equals the dimension of the global sections predicted from the maps:
       ladder     the number of connected components (isolated nodes included)
       behaviour  per component 3 (the shared coordinates) plus 4 per component of its worker-worker subgraph
       emb_prop   per component the dimension of the intersection of its roles' dictionary spans (1 role: c_role)
       emb_proc   per component c_role with one role; 8 with workers and one influencer role (x_inf = R x_w)
  6. The Fourier basis is G0-orthonormal and L U = U Lambda.
  7. The stored features (data/features.parquet: energy, tv, ntv, low, kernel, lam_max) equal a recomputation.
  8. Algorithm 1 on the low band of real behaviour sheaves: an independent re-implementation picks the same set;
     every pick raises the rank and has the largest eta among the rank-raising candidates; rank(Psi_S V) = b with
     b samples; a bandlimited signal is recovered exactly from them (Eq. 55).
  9. Prop. III.2 on the fitted dictionaries: D_e J_i = D_i for every role pair; Procrustes maps have orthonormal rows.
 10. Fit and held-out runs are disjoint; every run in features.parquet is held out.
Writes data/check_math.csv (check, cases, max_error, passed) and exits 1 if any check fails.

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/check_math.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.linalg as sla
from scipy.sparse.csgraph import connected_components

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheaf as S  # noqa: E402
import spectra as SP  # noqa: E402
import team as T  # noqa: E402

SEED = 20261210
N_RUNS = 60
ROUNDS = range(1, 7)
TOL = 1e-8
res: dict[str, list[float]] = {}


def record(name: str, err: float) -> None:
    res.setdefault(name, []).append(float(err))


def components(W: np.ndarray, keep: np.ndarray | None = None) -> list[np.ndarray]:
    idx = np.arange(len(W)) if keep is None else np.flatnonzero(keep)
    if not len(idx):
        return []
    n, lab = connected_components(W[np.ix_(idx, idx)] > 0, directed=False)
    return [idx[lab == k] for k in range(n)]


def span_intersection_dim(bases: list[np.ndarray]) -> int:
    """dim of the intersection of the column spans of orthonormal bases (768 x c)."""
    P = bases[0]
    for Q in bases[1:]:
        # intersection of span(P) and span(Q): singular values of P^T Q equal to 1
        U, s, _ = np.linalg.svd(P.T @ Q)
        k = int(np.sum(s > 1 - 1e-9))
        if k == 0:
            return 0
        P = P @ U[:, :k]
    return P.shape[1]


def predicted_kernel(signal: str, roles: list[str], W: np.ndarray, dicts: dict) -> int:
    roles_a = np.array(roles)
    total = 0
    for comp in components(W):
        rs = sorted(set(roles_a[comp]))
        if signal == "ladder":
            total += 1
        elif signal == "behaviour":
            total += T.SHARED
            if "worker" in rs:
                total += 4 * len(components(W[np.ix_(comp, comp)], roles_a[comp] == "worker"))
        elif signal == "emb_prop":
            total += span_intersection_dim([dicts[r] for r in rs])
        elif signal == "emb_proc":
            if len(rs) == 1:
                total += T.C_ROLE[rs[0]]
            elif len(rs) == 2 and "worker" in rs:
                # x_inf = R x_w on every worker-influencer edge: one free 8-d worker state, plus the 4-d kernel of R
                # for every further component of the worker-worker subgraph joined only through influencers
                k = len(components(W[np.ix_(comp, comp)], roles_a[comp] == "worker"))
                total += T.C_ROLE["worker"] + 4 * (k - 1)
            else:
                return -1   # not predicted here
    return total


def algorithm1_reference(V: np.ndarray, G0: np.ndarray, tol: float = 1e-9) -> tuple[list[int], float]:
    """Algorithm 1 written again from the paper: eta from G0^(1/2) V; returns S and the worst violation of
    'each pick raises the rank and has the largest eta among the rank-raising candidates'."""
    w, Q = np.linalg.eigh(G0)
    Vt = (Q * np.sqrt(w)) @ Q.T @ V
    eta = (Vt ** 2).sum(axis=1)
    S_, r, worst = [], 0, 0.0
    while r < V.shape[1]:
        cand = [c for c in range(V.shape[0]) if c not in S_ and
                np.linalg.matrix_rank(V[S_ + [c], :], tol=tol) > r]
        if not cand:
            break
        best = max(cand, key=lambda c: eta[c])
        worst = max(worst, max(eta[c] for c in cand) - eta[best])
        S_.append(best)
        r += 1
    return S_, worst


def main() -> int:
    SP._init()
    metric, emaps = SP._CTX["metric"], SP._CTX["emaps"]
    dz = np.load(T.DATA / "dictionaries.npz")
    dicts = {r: dz[f"D_{r}"][:, :T.C_ROLE[r]] for r in T.ROLES}
    split = pd.read_parquet(T.DATA / "split.parquet")
    held = split.run_id[~split.fit].to_numpy()
    feats = pd.read_parquet(T.DATA / "features.parquet")
    record("fit and held-out runs disjoint", float(len(set(split.run_id[split.fit]) & set(held))))
    record("every run in features.parquet is held out", float(len(set(feats.run_id) - set(held))))
    # sample: half from runs with embeddings and influencers, half at random
    emb_runs = set(feats.run_id[feats.signal == "emb_prop"])
    runs = pd.read_parquet(T.TABLES / "run.parquet", columns=["run_id", "role_mix"])
    runs = runs[runs.run_id.isin(set(held))]
    rng = np.random.default_rng(SEED)
    infl_emb = runs[runs.run_id.isin(emb_runs) & (runs.role_mix != "none")].run_id.to_numpy()
    pick = list(rng.choice(infl_emb, N_RUNS // 2, replace=False))
    rest = np.setdiff1d(held, pick)
    pick += list(rng.choice(rest, N_RUNS // 2, replace=False))
    payloads = T.load_payloads(pick)
    fidx = feats.set_index(["run_id", "round", "graph", "signal"]).sort_index()
    n_alg = 0
    for p in payloads:
        if p["agents"] is None:
            continue
        g = T.RunGraphs(p)
        for t in ROUNDS:
            if t > g.T:
                break
            st = g.state(t)
            if st is None:
                continue
            for graph in T.GRAPHS:
                for signal in T.SIGNALS:
                    if signal.startswith("emb") and graph.startswith("similar"):
                        continue
                    built = T.build(signal, st, graph, metric, emaps)
                    if built is None or not built[0].edges:
                        continue
                    sh, x = built
                    B, G0, G1 = sh.coboundary(), sh.G0(), sh.G1()
                    M = sh.stiffness()
                    BGB = B.T @ G1 @ B
                    scale = max(1.0, np.abs(BGB).max())
                    record("M from blocks equals B^T G1 B", np.abs(M - BGB).max() / scale)
                    record("M symmetric", np.abs(M - M.T).max() / scale)
                    L = sh.laplacian()
                    record("G0 L symmetric (L is G0-self-adjoint)", np.abs(G0 @ L - (G0 @ L).T).max() / scale)
                    gl = sla.eigh(M, G0, eigvals_only=True)
                    record("L positive semidefinite (min eigenvalue / max >= -1e-10)",
                           max(0.0, -gl.min() / max(gl.max(), 1e-12) - 1e-10))
                    tv_b = float((B @ x) @ G1 @ (B @ x))
                    tv_l = float(x @ G0 @ L @ x)
                    record("TV = |Bx|^2_G1 = <x, Lx>_G0", abs(tv_b - tv_l) / max(1.0, abs(tv_b)))
                    record("TV = sheaf.total_variation", abs(S.total_variation(M, x) - tv_b) / max(1.0, abs(tv_b)))
                    W = st.W[graph]
                    if signal == "ladder":
                        record("scalar ladder: L equals D - W", np.abs(L - (np.diag(W.sum(1)) - W)).max() / scale)
                    sp = S.spectrum(M, G0)
                    record("U^T G0 U = I", np.abs(sp.U.T @ G0 @ sp.U - np.eye(sh.D)).max())
                    record("L U = U Lambda", np.abs(L @ sp.U - sp.U * sp.lam).max() / scale)
                    kdim = int(np.sum(sp.lam <= 1e-9 * max(sp.lam[-1], 1)))
                    pk = predicted_kernel(signal, st.roles, W, dicts)
                    if pk >= 0:
                        record(f"kernel dimension equals global sections ({signal})", abs(kdim - pk))
                    # the stored features
                    key = (p["run"]["run_id"], t, graph, signal)
                    if key in fidx.index:
                        row = fidx.loc[key]
                        energy = float(x @ G0 @ x)
                        lam_max = sp.lam[-1]
                        c2 = sp.coefficients(x) ** 2
                        low_idx = np.concatenate([gr for gr, m in zip(sp.groups, sp.mu) if m <= SP.LOW * lam_max])
                        low = c2[low_idx].sum() / energy if energy > 1e-12 else 1.0
                        ntv = tv_b / (lam_max * energy) if energy > 1e-12 and lam_max > 0 else 0.0
                        err = max(abs(row.energy - energy) / max(1, energy), abs(row.tv - tv_b) / max(1, tv_b),
                                  abs(row.ntv - ntv), abs(row.lam_max - lam_max) / max(1, lam_max))
                        record("stored energy, tv, ntv, lam_max equal a recomputation", err)
                        # an eigenvalue at the band edge lambda_max / 4 (up to float noise) makes 'low' depend on noise
                        tie = bool(np.any(np.abs(sp.mu - SP.LOW * lam_max) <= 1e-9 * max(lam_max, 1)))
                        if tie:
                            record("cases with an eigenvalue at the band edge lambda_max/4 (count, reported)", 0.0)
                            res.setdefault("_low_err_at_edge", []).append(abs(row.low - low))
                        else:
                            record("stored low equals a recomputation (no eigenvalue at the band edge)",
                                   abs(row.low - low))
                    else:
                        record("every computed case has a stored feature row", 1.0)
                    # Algorithm 1 on real behaviour sheaves (low band)
                    if signal == "behaviour" and graph in ("reads", "order") and n_alg < 40:
                        ks = [k for k, m in enumerate(sp.mu) if m <= SP.LOW * sp.lam[-1]]
                        V = sp.band_basis(ks)
                        if 0 < V.shape[1] < sh.D:
                            n_alg += 1
                            Ssel = S.greedy_sampling(V, G0)
                            Sref, worst = algorithm1_reference(V, G0)
                            record("Algorithm 1: same set as the reference implementation",
                                   float(Ssel != Sref))
                            record("Algorithm 1: each pick has the largest eta among rank-raising candidates", worst)
                            record("Algorithm 1: b samples reach rank b (Eq. 54)",
                                   float(len(Ssel) != V.shape[1] or not S.recoverable(V, Ssel)))
                            xb = V @ rng.standard_normal(V.shape[1])
                            record("Algorithm 1: bandlimited signal recovered exactly (Eq. 55)",
                                   np.abs(S.recover(V, Ssel, xb[Ssel]) - xb).max() / max(1, np.abs(xb).max()))
    # Prop. III.2 on the fitted dictionaries, and the Procrustes maps
    for ri in T.ROLES:
        for rj in T.ROLES:
            if ri == rj:
                continue
            De, Ji, Jj = S.representation_maps(np.eye(768), dicts[ri], np.eye(768), dicts[rj])
            record("Prop. III.2 on fitted dictionaries: D_e J_i = D_i", max(np.abs(De @ Ji - dicts[ri]).max(),
                                                                          np.abs(De @ Jj - dicts[rj]).max()))
            record("D_e orthonormal", np.abs(De.T @ De - np.eye(De.shape[1])).max())
            Ji2, Jj2 = emaps["emb_prop"][(ri, rj)]
            record("team.embedding_maps uses the Prop. III.2 maps", max(np.abs(Ji2 - Ji).max(), np.abs(Jj2 - Jj).max()))
    pr = np.load(T.DATA / "procrustes.npz")
    for r in T.INFLUENCERS:
        R = pr[f"R_{r}"]
        record("Procrustes map has orthonormal rows", np.abs(R @ R.T - np.eye(R.shape[0])).max())
    bm = json.loads((T.DATA / "behaviour_metric.json").read_text())
    record("behaviour metric fit on the fit runs only (count)", abs(bm["fit_runs"] - int(split.fit.sum())))
    edge = np.array(res.pop("_low_err_at_edge", [0.0]))
    print(f"band-edge cases: {len(edge)}; of them with stored low differing by > 1e-8: {int(np.sum(edge > 1e-8))}; "
          f"largest difference {edge.max():.3g}")
    rows = []
    for name, errs in res.items():
        tol = 0 if ("same set" in name or "disjoint" in name or "held out" in name or "kernel" in name
                    or "count" in name or "has a stored" in name or "reach rank" in name) else TOL
        rows.append({"check": name, "cases": len(errs), "max_error": max(errs), "passed": bool(max(errs) <= tol)})
    out = pd.DataFrame(rows)
    out.to_csv(T.DATA / "check_math.csv", index=False)
    pd.set_option("display.width", 200)
    print(out.to_string(index=False))
    print(f"{int(out.passed.sum())} of {len(out)} checks passed; runs {len(payloads)}; Algorithm 1 cases {n_alg}")
    return 0 if out.passed.all() else 1


if __name__ == "__main__":
    raise SystemExit(main())
