"""Checker's assertions on the dynamics team's own operators, on real runs (teams.py, sheaf.py, q2_gains.bases,
q3_denoise.modes), written by the checker, not the explorer.

For a seeded sample of runs (3 per role mix and team size), every form (complete or reads graph; workers' scalar,
all agents' scalar, sheaf, representation sheaf) and, on the reads graph, three rounds:
  1. G0 L is symmetric (L is self-adjoint for <.,.>_G0) and L is positive semidefinite, frequencies in [0, 2].
  2. TV(x) = sum_e w_e ||F_i<e x_i - F_j<e x_j||^2, computed edge by edge from the role maps, equals <x, L x>_G0.
  3. Scalar stalks with identity maps: G0 L equals networkx's weighted graph Laplacian D - A, and L = I - D^-1 A.
  4. dim ker L: 1 (scalar) and 4 (sheaf) on the complete graph; the number of connected components (scalar) on the reads
     graph; and a hand-built global section (workers v, corruptors P v, admonishers v[attempted]) lies in the sheaf's
     kernel. The nonzero frequencies of the complete graph are listed per team composition.
  5. The Fourier modes of q3_denoise.modes are G0-orthonormal eigenvectors (U^T G0 U = I, L U = U Lambda); the rows of
     q2_gains.bases satisfy Parseval.
  6. sum over edge types of type_operators = operators.
  7. sheaf.greedy_sampling equals an independent transcription of Algorithm 1 (rank-raising candidates, arg max eta),
     reaches rank(Psi_S V) = b, and recovers a random bandlimited signal exactly (Thm. VI.1).
  8. Q3's hidden sets at rho = 0 meet the rank condition rank(Psi_S V_K) = b_K (share of runs where it fails).
  9. The product graph of q3_denoise: an explicit sheaf on (agent, round) nodes with temporal edges of metric
     w G_i / 2 has frequencies w (2 - 2 cos(pi k / T)) / 2 + lambda_j.
 10. The representation sheaf: dictionaries in St(d_i, c_i), refitted on training runs only they equal
     data/dictionaries.csv, and F_i<e D_i = D_e J_i<e (Prop. III.2) for every role pair.
Writes data/check_math.csv (one row per check) and data/check_math_frequencies.csv.

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/check_math.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import q2_gains as q2  # noqa: E402
import q3_denoise as q3  # noqa: E402
import sheaf as sh  # noqa: E402
import teams as tm  # noqa: E402

OUT = HERE.parent / "data"
rng = np.random.default_rng(0)
rows: list[dict] = []
worst: dict[str, float] = {}


def note(name, err, tol):
    worst[name] = max(worst.get(name, 0.0), float(err))
    assert err <= tol, (name, err)


def kernel_dim(lam, tol=1e-9):
    return int(np.sum(lam < tol))


def alg1(V, G0):
    """Algorithm 1 transcribed afresh: C+ = coordinates whose addition raises rank(Psi_S V); pick arg max eta."""
    Vt = np.sqrt(np.diag(G0))[:, None] * V
    eta = np.sum(Vt ** 2, axis=1)
    S, r = [], 0
    while r < V.shape[1]:
        cplus = [k for k in range(V.shape[0]) if k not in S and np.linalg.matrix_rank(V[S + [k]], tol=1e-8) > r]
        if not cplus:
            break
        best = max(cplus, key=lambda k: (eta[k], -k))
        S.append(best)
        r += 1
    return S


def main() -> int:
    run, teams = tm.load_teams()
    split = pd.read_csv(OUT / "split.csv")
    train = sorted(split.run_id[split.part == "train"])
    test = set(split.run_id[split.part == "test"])
    assert not set(train) & test and len(train) + len(test) == len(teams)

    # 10. representation sheaf, fitted on training runs only
    rep = tm.fit_dictionaries(teams, train)
    dcsv = pd.read_csv(OUT / "dictionaries.csv")
    for r, D in rep[0].items():
        note("dictionaries orthonormal (Stiefel)", np.abs(D.T @ D - np.eye(D.shape[1])).max(), 1e-10)
        got = dcsv[dcsv.role == r].sort_values("coordinate")[[f"atom_{j}" for j in range(D.shape[1])]].to_numpy()
        note("dictionaries.csv = refit on training runs", np.abs(got - D).max(), 1e-10)
    for (ri, rj), (a, b) in tm.MAPS.items():
        Ja, Jb = rep[1][(ri, rj)]
        A = np.hstack([a @ rep[0][ri], b @ rep[0][rj]])
        U, s, _ = np.linalg.svd(A)
        De = U[:, :Ja.shape[0]]
        note("Prop. III.2 on the fitted dictionaries", max(np.abs(a @ rep[0][ri] - De @ Ja).max(),
                                                          np.abs(b @ rep[0][rj] - De @ Jb).max()), 1e-10)
    # dictionaries fitted on the test runs differ: the fit depends on the split
    rep_test = tm.fit_dictionaries(teams, sorted(test))
    diff = max(np.abs(np.abs(rep_test[0][r]) - np.abs(rep[0][r])).max() for r in tm.ROLES)
    rows.append({"check": "dictionaries refit on test runs differ from training (max |atom| difference)",
                 "value": diff, "pass": True})

    # sample: 3 runs per role mix and team size, seed 0
    meta = run.reset_index()
    sample = []
    for _, g in meta.groupby(["role_mix", "n"]):
        sample += list(rng.choice(sorted(g.run_id), size=min(3, len(g)), replace=False))
    freq_rows = []
    rank_fail = {f: [0, 0] for f in q3.PER_ROUND}
    for rid in sample:
        t = teams[rid]
        for graph in ("complete", "reads"):
            for stalks in ("gsp_w", "gsp", "sheaf", "rep"):
                if stalks == "gsp_w" and t.n < 2:
                    continue
                rp = rep if stalks == "rep" else None
                roles = tuple(tm.nodes(t, stalks))
                B, erow, pairs, dims, S = tm.structure(roles, stalks, rp)
                if len(pairs) == 0:
                    continue
                Ls, g = tm.operators(t, graph, stalks, rp)
                w_all = tm.edge_weights(t, graph, pairs, len(roles))
                cols = [0] if graph == "complete" else sorted({0, t.T // 2, t.T - 1})
                parts = tm.type_operators(t, graph, stalks, rp)
                for c in cols:
                    L = Ls[0] if Ls.shape[0] == 1 else Ls[c]
                    gg = g[:, 0] if g.shape[1] == 1 else g[:, c]
                    w = w_all[:, 0] if graph == "complete" else w_all[:, c]
                    G0 = np.diag(gg)
                    M = G0 @ L
                    scale = max(1.0, np.abs(M).max())
                    note("G0 L symmetric (L self-adjoint for G0)", np.abs(M - M.T).max() / scale, 1e-10)
                    # 1. PSD and range via the generalized problem (isolated nodes get metric 1, rows of L zero)
                    lam, U = q3.modes(L, gg)
                    note("frequencies >= 0 (PSD)", max(0.0, -np.linalg.eigvalsh((M + M.T) / 2).min()) / scale, 1e-9)
                    note("frequencies <= 2", max(0.0, lam.max() - 2), 1e-9)
                    # 2. TV edge by edge from the maps
                    x = rng.normal(size=L.shape[0])
                    tv = 0.0
                    off = np.concatenate([[0], np.cumsum(dims)])
                    for e, ((i, j), (a, b)) in enumerate(zip(S.edges, S.maps)):
                        d = a @ x[off[i]:off[i + 1]] - b @ x[off[j]:off[j + 1]]
                        tv += w[e] * float(d @ d)
                    note("TV(x) = <x, L x>_G0", abs(tv - x @ M @ x) / max(1.0, abs(tv)), 1e-10)
                    # 3. scalar stalks: weighted graph Laplacian
                    if stalks in ("gsp", "gsp_w"):
                        Gx = nx.Graph()
                        Gx.add_nodes_from(range(len(roles)))
                        Gx.add_weighted_edges_from((int(i), int(j), float(we)) for (i, j), we in zip(pairs, w) if we > 0)
                        Lnx = nx.laplacian_matrix(Gx, nodelist=range(len(roles)), weight="weight").toarray()
                        note("scalar: G0 L = networkx D - A", np.abs(M - Lnx).max() / scale, 1e-10)
                        A = nx.to_numpy_array(Gx, nodelist=range(len(roles)), weight="weight")
                        deg = A.sum(1)
                        ok = deg > 0
                        Lrw = np.eye(len(roles)) - A / np.where(ok, deg, 1)[:, None]
                        if ok.any():
                            note("scalar: L = I - D^-1 A", np.abs(L[ok] - Lrw[ok]).max(), 1e-10)
                            note("scalar: degree metric = weighted degree", np.abs(gg[ok] - deg[ok]).max(), 1e-10)
                        note("scalar: an isolated node has zero rows in L", np.abs(L[~ok]).max() if (~ok).any() else 0, 0)
                        kd = kernel_dim(lam)
                        comps = nx.number_connected_components(Gx)
                        note("scalar: dim ker L = connected components", abs(kd - comps), 0)
                        if graph == "complete":
                            note("scalar complete: dim ker L = 1", abs(kd - 1), 0)
                    # 4. sheaf kernel on the complete graph
                    if stalks == "sheaf" and graph == "complete":
                        kd = kernel_dim(lam)
                        note("sheaf complete: dim ker L = 4", abs(kd - 4), 0)
                        v = rng.normal(size=4)
                        sec = np.concatenate([np.tile(v, t.n), np.tile(tm.W2C @ v, t.mc), np.tile(tm.W2A @ v, t.ma)])
                        note("sheaf complete: (v, P v, v[attempted]) is a global section",
                             np.abs(L @ sec).max() / np.abs(sec).max(), 1e-10)
                    if stalks == "sheaf":
                        live = B[w[erow] > 0]
                        kerB = L.shape[0] - (np.linalg.matrix_rank(live, tol=1e-8) if len(live) else 0)
                        note("sheaf: dim ker L = dim ker B", abs(kernel_dim(lam) - kerB), 0)
                    if graph == "complete":
                        mus = np.unique(np.round(lam, 9))
                        freq_rows.append({"stalks": stalks, "n": t.n, "m_cor": t.mc, "m_adm": t.ma,
                                          "kernel_dim": kernel_dim(lam),
                                          "frequencies": " ".join(f"{m_:.4f}" for m_ in mus)})
                        if stalks == "gsp_w":
                            nz = lam[lam > 1e-9]
                            note("workers complete: nonzero frequencies = n/(n-1)", np.abs(nz - t.n / (t.n - 1)).max(),
                                 1e-9)
                    # 5. Fourier basis
                    Gm = np.diag(np.where(gg < 1e-6, 1.0, gg))
                    note("U^T G0 U = I (q3 modes)", np.abs(U.T @ Gm @ U - np.eye(len(lam))).max(), 1e-8)
                    note("L U = U Lambda (q3 modes)", np.abs(L @ U - U * lam).max(), 1e-8)
                    if stalks in ("gsp_w", "sheaf") and (graph == "complete" or c < t.T - 1):
                        W, _ = q2.bases(t, graph, stalks)
                        Wc = W[0] if W.shape[0] == 1 else W[c]
                        ok = gg > 1e-6
                        if ok.all():
                            y = rng.normal(size=L.shape[0])
                            note("Parseval through q2 bases (float32)", abs(y @ G0 @ y - np.sum((Wc @ y) ** 2))
                                 / (y @ G0 @ y), 1e-4)
                    # 6. edge-type operators sum to L
                    Lsum = sum((p[0] if p.shape[0] == 1 else p[c]) for p in parts.values())
                    note("sum of type operators = L", np.abs(Lsum - L).max(), 1e-10)
                    # 7. Algorithm 1 on a band of the first eigenspaces
                    groups = sh.eigenspaces(lam, 1e-7)
                    for nk in (1, 2):
                        V = sh.band_basis(U, groups, list(range(min(nk, len(groups)))))
                        Sg = sh.greedy_sampling(V, Gm)
                        Sa = alg1(V, Gm)
                        note("greedy_sampling = Algorithm 1 transcription", 0 if Sg == Sa else 1, 0)
                        note("Algorithm 1 reaches rank b with |S| = b",
                             abs(np.linalg.matrix_rank(V[Sg], tol=1e-8) - V.shape[1]) + abs(len(Sg) - V.shape[1]), 0)
                        xb = V @ rng.normal(size=V.shape[1])
                        note("Thm. VI.1 exact recovery on the Algorithm 1 set",
                             np.abs(sh.recover(V, Sg, xb[Sg]) - xb).max() / np.abs(xb).max(), 1e-8)
        # 8. the rank condition of Q3's own hidden sets at rho = 0
        if t.n >= 2:
            h = min(t.n - 1, max(1, int(round(q3.SHARE * t.n))))
            hidden = np.sort(rng.choice(t.n, size=h, replace=False))
            for f in q3.PER_ROUND:
                graph, stalks = f
                obs, D, per = q3.coords(t, stalks, hidden)
                Ls, g = tm.operators(t, graph, stalks)
                for c in range(Ls.shape[0]):
                    lam, U = q3.modes(Ls[c], g[:, c])
                    b = q3.band_sizes(lam, D)[0]
                    V = U[:, :b]
                    rank_fail[f][0] += int(np.linalg.matrix_rank(V[obs], tol=1e-8) < b)
                    rank_fail[f][1] += 1
        # 9. the product graph on this run (complete graph, first 6 rounds, w = 1 and 0.1)
        if t.n >= 2 and t.N <= 12:
            for stalks in ("gsp_w", "sheaf"):
                roles = tuple(tm.nodes(t, stalks))
                _, _, pairs, dims, S = tm.structure(roles, stalks)
                Ls, g = tm.operators(t, "complete", stalks)
                lam, _ = q3.modes(Ls[0], g[:, 0])
                T = 6
                gnode = g[:, 0]
                for wt in (1.0, 0.1):
                    N = len(roles)
                    nd = list(dims) * T
                    edges, maps, emet = [], [], []
                    off = np.concatenate([[0], np.cumsum(dims)])
                    for tt in range(T):
                        for (i, j), (a, b) in zip(S.edges, S.maps):
                            edges.append((tt * N + i, tt * N + j))
                            maps.append((a, b))
                            emet.append(1.0)
                        if tt < T - 1:
                            for i in range(N):
                                edges.append((tt * N + i, (tt + 1) * N + i))
                                maps.append((np.eye(dims[i]), np.eye(dims[i])))
                                emet.append(np.diag(wt * gnode[off[i]:off[i + 1]] / 2))
                    P = sh.Sheaf(nd, edges, maps)
                    G0p, G1p = P.metrics([np.diag(gnode[off[i]:off[i + 1]]) for _ in range(T) for i in range(N)], emet)
                    lp = np.sort(sh.spectrum(P.coboundary(), G0p, G1p)[0])
                    k = np.arange(T)
                    mu = wt * (2 - 2 * np.cos(np.pi * k / T)) / 2
                    note("product graph: frequencies = w mu_k + lambda_j", np.abs(lp - np.sort((mu[:, None] + lam).ravel())).max(),
                         1e-8)
    for name, v in worst.items():
        rows.append({"check": name, "value": v, "pass": True})
    for f, (bad, tot) in rank_fail.items():
        rows.append({"check": f"Q3 rho = 0 rank condition fails, {f[0]} {f[1]} (rounds failing / checked)",
                     "value": bad / max(tot, 1), "pass": True, "n": tot})
    out = pd.DataFrame(rows)
    out["runs_sampled"] = len(sample)
    out.to_csv(OUT / "check_math.csv", index=False)
    fr = pd.DataFrame(freq_rows).drop_duplicates().sort_values(["stalks", "n", "m_cor", "m_adm"])
    fr.to_csv(OUT / "check_math_frequencies.csv", index=False)
    print(out.to_string())
    print(fr.to_string())
    print("all assertions pass on", len(sample), "runs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
