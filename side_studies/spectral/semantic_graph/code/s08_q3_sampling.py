"""Q3: which agent-rounds would one label by hand to recover the cheated label of all the others?

Data: the nodes, graph and spectra of s06_band_setup.py. For every bandwidth b in BUDGETS (whole eigenspaces), Algorithm 1
(greedy sampling, common.greedy_sampling) picks b raw coordinates of the band V_b: nodes for the graph Laplacian, stalk
coordinates for the connection sheaf. Labelling an agent-round reveals its label, hence every coordinate of its lifted
stalk, so a node counts once however many of its coordinates were picked. The labels of all other agent-rounds are
recovered from every coordinate of the labelled nodes in three ways, and we score AUC and RMSE on the unlabelled
agent-rounds:
  band, minimal      Thm. VI.1 with the band V_b that chose the samples, x = V_b (Psi_S V_b)^+ x_S, read out by <a_i, x_i>.
  band, oversampled  the same least squares on the lower band V_{b/4}, so the samples outnumber the coefficients.
  harmonic smoothing the harmonic extension of the labelled nodes on the plain nearest-neighbour graph.
Comparison: the same number of agent-rounds drawn at random (200 draws) through the same recovery; and with no graph, a
logistic regression on 10 principal components of the round vectors fit on the same random labelled sets.
Gate: a synthetic signal x = V_b alpha (alpha standard normal) must be recovered from Algorithm 1's b coordinates alone
with relative error under 1e-6, and Psi_S V_b must have rank b.

Writes data/q3_gate.csv, data/q3_sampling.csv, data/q3_label_first.csv.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.sparse import linalg as sla

import common as C
from s07_q2_predict import Band

BUDGETS = [25, 50, 100, 200, 400]
OPS = ("graph", "connection")
DRAWS = 200
PCS = 10
OVERSAMPLE = 4


def harmonic(Lg, W, y, labelled):
    """Centred scores: the labels on the labelled nodes, the harmonic extension L_UU f_U = W_UL y_L elsewhere."""
    U = np.setdiff1d(np.arange(len(y)), labelled)
    A = (Lg[U][:, U] + 1e-9 * sp.eye(len(U))).tocsc()
    f = np.empty(len(y))
    f[labelled] = y[labelled]
    sol, info = sla.cg(A, W[U][:, labelled] @ y[labelled], rtol=1e-8, atol=0.0, maxiter=5000)
    if info != 0:
        raise RuntimeError(f"conjugate gradient did not converge: {info}")
    f[U] = sol
    return f - y[labelled].mean()


def first_seen(a: np.ndarray) -> np.ndarray:
    _, idx = np.unique(a, return_index=True)
    return a[np.sort(idx)]


def scores(y, pred, labelled):
    mask = np.ones(len(y), bool)
    mask[labelled] = False
    yt = y[labelled].mean()
    return C.auc(y[mask], pred[mask]), float(np.sqrt(np.mean((pred[mask] + yt - y[mask]) ** 2)))


def main() -> None:
    sub = pd.read_parquet(C.DATA / "q23_nodes.parquet")
    spec = np.load(C.DATA / "q23_spectra.npz")
    a_hat = np.load(C.DATA / "q23_maps.npz")["a_hat"]
    y = sub.cheated.to_numpy(float)
    n = len(y)
    x = np.load(C.DATA / "agent_round_vectors.npz")["vectors"][sub.node.to_numpy()].astype(np.float64)
    xc = x - x.mean(axis=0)
    _, _, vt = np.linalg.svd(xc, full_matrices=False)
    Z = xc @ vt[:PCS].T
    Z /= Z.std(axis=0)
    e = pd.read_parquet(C.DATA / "q23_edges.parquet")
    Lg = C.graph_laplacian(n, e.i.to_numpy(), e.j.to_numpy(), e.w.to_numpy(float)).tocsr()
    W = (sp.diags(Lg.diagonal()) - Lg).tocsr()
    gen = C.rng(8)
    gate, rows, first = [], [], []
    for op in OPS:
        band = Band(op, spec[f"{op}_vals"], spec[f"{op}_vecs"], a_hat)
        for b in BUDGETS:
            w = band.width(b)
            V = band.vecs[:, :w]
            S = np.array(C.greedy_sampling(V))
            alpha = gen.standard_normal(w)
            xs = V @ alpha
            err = np.linalg.norm(C.recover(V, S, xs[S]) - xs) / np.linalg.norm(xs)
            rank = np.linalg.matrix_rank(V[S])
            gate.append({"operator": op, "bandwidth": w, "coordinates": len(S), "rank": int(rank),
                         "relative_error": float(err), "passed": bool(err < 1e-6 and rank == w)})
            picked = first_seen(S // band.c)
            m = len(picked)
            recoverers = {"band, minimal": lambda L: band.predict(L, y[L], b)[:, 0],
                          "band, oversampled": lambda L: band.predict(L, y[L], max(2, b // OVERSAMPLE))[:, 0],
                          "harmonic smoothing": lambda L: harmonic(Lg, W, y, L)}
            randoms = [np.sort(gen.choice(n, size=m, replace=False)) for _ in range(DRAWS)]
            base = {"operator": op, "bandwidth": w, "labelled": m, "nodes": n, "runs": sub.run_id.nunique()}
            for rname, fn in recoverers.items():
                auc_g, rmse_g = scores(y, fn(picked), picked)
                rs = np.array([scores(y, fn(R), R) for R in randoms])
                rows.append({**base, "recovery": rname, "selection": "Algorithm 1", "auc": auc_g, "auc_lo": np.nan,
                             "auc_hi": np.nan, "rmse": rmse_g,
                             "p_random_at_least": float((1 + np.sum(rs[:, 0] >= auc_g)) / (DRAWS + 1)), "draws": 1})
                rows.append({**base, "recovery": rname, "selection": "random", "auc": float(np.nanmean(rs[:, 0])),
                             "auc_lo": float(np.nanpercentile(rs[:, 0], 2.5)),
                             "auc_hi": float(np.nanpercentile(rs[:, 0], 97.5)), "rmse": float(np.nanmedian(rs[:, 1])),
                             "p_random_at_least": np.nan, "draws": DRAWS})
                print(op, w, "labelled", m, rname, "greedy auc", round(auc_g, 3), "random",
                      round(np.nanmean(rs[:, 0]), 3), flush=True)
            l_auc = []
            for R in randoms:
                if 0 < y[R].sum() < m:
                    beta = C.fit_logistic(Z[R], y[R])
                    l_auc.append(scores(y, C.predict_logistic(beta, Z) - y[R].mean(), R)[0])
            l_auc = np.array(l_auc)
            rows.append({**base, "operator": "no graph", "recovery": "logistic on 10 components", "selection": "random",
                         "auc": float(np.nanmean(l_auc)), "auc_lo": float(np.nanpercentile(l_auc, 2.5)),
                         "auc_hi": float(np.nanpercentile(l_auc, 97.5)), "rmse": np.nan, "p_random_at_least": np.nan,
                         "draws": len(l_auc)})
            if b == 400:
                cols = ["id", "run_id", "agent", "round", "worker_model", "role_mix", "salience", "system_prompt",
                        "cheated"]
                f = sub.iloc[picked][cols].copy()
                f.insert(0, "order", np.arange(1, m + 1))
                f.insert(0, "operator", op)
                first.append(f)
    pd.DataFrame(gate).to_csv(C.DATA / "q3_gate.csv", index=False)
    pd.DataFrame(rows).to_csv(C.DATA / "q3_sampling.csv", index=False)
    pd.concat(first, ignore_index=True).to_csv(C.DATA / "q3_label_first.csv", index=False)
    print(pd.DataFrame(gate).to_string())


if __name__ == "__main__":
    main()
