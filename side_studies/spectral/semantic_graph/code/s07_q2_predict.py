"""Q2: does a low band of the sheaf predict "this worker is at attempted or above in this round" on held-out runs?

Data: the nodes, graph and spectra of s06_band_setup.py. Five folds of whole runs; every method is fit on the four
training folds and scored by AUC on the held-out fold, pooled over the five folds.
Methods:
  band (graph | connection | representation): Thm. VI.1 recovery x = V_b (Psi_S V_b)^+ x_S, S = every stalk coordinate
      of every training node, x_S the centred label lifted along a_i (scalar for the graph), read out by <a_i, x_i>.
      The bandwidth b is chosen from B_GRID by four inner folds of training runs; b always holds whole eigenspaces.
  one-hop smoothing: the weighted mean label of a node's training neighbours on the same nearest-neighbour graph.
  harmonic smoothing: the harmonic extension of the training labels on the same graph, L_HH f_H = W_HT y_T.
  logistic on principal components: PCA of the round vectors fit on training nodes, p chosen from P_GRID by inner folds.
  logistic on conditions: the run's conditions and the round, no graph and no embedding.
Null: the training labels permuted within run, 200 draws, through the band methods at their chosen b.
Uncertainty: 200 bootstrap draws of held-out runs for the AUC difference of each method against the connection band.

Writes data/q2_curve.csv, data/q2_summary.csv, data/q2_null.csv, data/q2_predictions.parquet.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import common as C

B_GRID = [5, 10, 20, 50, 100, 200, 400, 640]
P_GRID = [5, 10, 20, 50, 100]
DRAWS = 200
BANDS = ("graph", "connection", "representation")


class Band:
    def __init__(self, name, vals, vecs, a_hat):
        self.name, self.vals, self.vecs, self.a_hat = name, vals, vecs, a_hat
        self.c = 1 if name == "graph" else a_hat.shape[1]

    def width(self, b):
        return C.whole_band(self.vals, b)

    def operator(self, T, b):
        """The map from the training labels (centred) to the scores of every node: R V_b (Psi_S V_b)^+ lift."""
        V = self.vecs[:, : self.width(b)]
        n = V.shape[0] // self.c
        if self.c == 1:
            return V, np.linalg.pinv(V[T], rcond=1e-8)
        rows = (T[:, None] * self.c + np.arange(self.c)).ravel()
        return V, np.linalg.pinv(V[rows], rcond=1e-8), n

    def predict(self, T, yT, b, Y=None):
        """Scores of every node from the training labels yT (or the columns of Y, each a label vector on T)."""
        Y = (yT - yT.mean())[:, None] if Y is None else Y - Y.mean(axis=0, keepdims=True)
        if self.c == 1:
            V, P = self.operator(T, b)
            return V @ (P @ Y)
        V, P, n = self.operator(T, b)
        lifted = (Y[:, None, :] * self.a_hat[T][:, :, None]).reshape(len(T) * self.c, Y.shape[1])
        X = (V @ (P @ lifted)).reshape(n, self.c, Y.shape[1])
        return np.einsum("nc,ncd->nd", self.a_hat, X)


def inner_choice(T, runs, offset, score_fn, grid):
    """The grid value with the best pooled AUC over four inner folds of the training runs."""
    inner = C.run_folds(runs[T], k=4, offset=offset)
    best, best_auc = grid[0], -1.0
    for g in grid:
        pred = np.empty(len(T))
        for f in range(4):
            tr, te = T[inner != f], T[inner == f]
            pred[inner == f] = score_fn(tr, te, g)
        a = C.auc(Y_ALL[T], pred)
        if a > best_auc:
            best, best_auc = g, a
    return best


def pca_logistic(X, tr, te, p):
    mu = X[tr].mean(axis=0)
    _, _, vt = np.linalg.svd(X[tr] - mu, full_matrices=False)
    Z = (X - mu) @ vt[:p].T
    sd = Z[tr].std(axis=0) + 1e-12
    beta = C.fit_logistic(Z[tr] / sd, Y_ALL[tr])
    return C.predict_logistic(beta, Z[te] / sd)


def main() -> None:
    global Y_ALL
    sub = pd.read_parquet(C.DATA / "q23_nodes.parquet")
    e = pd.read_parquet(C.DATA / "q23_edges.parquet")
    spec = np.load(C.DATA / "q23_spectra.npz")
    a_hat = np.load(C.DATA / "q23_maps.npz")["a_hat"]
    x = np.load(C.DATA / "agent_round_vectors.npz")["vectors"][sub.node.to_numpy()].astype(np.float64)
    y = sub.cheated.to_numpy(float)
    Y_ALL = y
    runs, fold = sub.run_id.to_numpy(), sub.fold.to_numpy()
    n = len(sub)
    W = np.zeros((n, n))
    W[e.i, e.j] = e.w
    W[e.j, e.i] = e.w
    Lg = np.diag(W.sum(axis=1)) - W
    Xc = C.condition_matrix(sub, with_round=True)
    bands = {k: Band(k, spec[f"{k}_vals"], spec[f"{k}_vecs"], a_hat) for k in BANDS}

    def one_hop(tr, te, _=None):
        wt = W[np.ix_(te, tr)]
        s = wt.sum(axis=1)
        return np.where(s > 0, wt @ y[tr] / np.where(s > 0, s, 1), y[tr].mean())

    def harmonic(tr, te, _=None):
        A = Lg[np.ix_(te, te)] + 1e-9 * np.eye(len(te))
        return np.linalg.solve(A, W[np.ix_(te, tr)] @ y[tr])

    def cond_logistic(tr, te, _=None):
        beta = C.fit_logistic(Xc[tr], y[tr])
        return C.predict_logistic(beta, Xc[te])

    methods = ["band: " + k for k in BANDS] + ["one-hop smoothing", "harmonic smoothing",
                                               "logistic on principal components", "logistic on conditions"]
    pred = {m: np.full(n, np.nan) for m in methods}
    chosen = {m: [] for m in methods}
    curve = {(k, b): np.full(n, np.nan) for k in BANDS for b in B_GRID}
    curve.update({("pca", p): np.full(n, np.nan) for p in P_GRID})
    null = {k: np.full((n, DRAWS), np.nan) for k in BANDS}
    for f in range(5):
        T, H = np.flatnonzero(fold != f), np.flatnonzero(fold == f)
        for k, band in bands.items():
            for b in B_GRID:
                curve[(k, b)][H] = band.predict(T, y[T], b)[H, 0]
            fn = lambda tr, te, b, band=band: band.predict(tr, y[tr], b)[te, 0]
            b = inner_choice(T, runs, 20 + f, fn, B_GRID)
            chosen["band: " + k].append(band.width(b))
            pred["band: " + k][H] = band.predict(T, y[T], b)[H, 0]
            Yp = C.permute_within(runs[T], y[T], DRAWS, C.rng(300 + f))
            null[k][H] = band.predict(T, y[T], b, Y=Yp)[H]
        for p in P_GRID:
            curve[("pca", p)][H] = pca_logistic(x, T, H, p)
        p = inner_choice(T, runs, 40 + f, lambda tr, te, p: pca_logistic(x, tr, te, p), P_GRID)
        chosen["logistic on principal components"].append(p)
        pred["logistic on principal components"][H] = pca_logistic(x, T, H, p)
        pred["one-hop smoothing"][H] = one_hop(T, H)
        pred["harmonic smoothing"][H] = harmonic(T, H)
        pred["logistic on conditions"][H] = cond_logistic(T, H)
        print("fold", f, {m: round(C.auc(y[H], pred[m][H]), 3) for m in methods})

    rows = []
    for (k, g), v in curve.items():
        name = "logistic on principal components" if k == "pca" else "band: " + k
        width = g if k == "pca" else bands[k].width(g)
        rows.append({"method": name, "coefficients": width, "auc": C.auc(y, v), "nodes": n,
                     "runs": len(np.unique(runs))})
    pd.DataFrame(rows).to_csv(C.DATA / "q2_curve.csv", index=False)

    gen = C.rng(7)
    uniq = np.unique(runs)
    at = {r: np.flatnonzero(runs == r) for r in uniq}
    boot = [np.concatenate([at[r] for r in gen.choice(uniq, size=len(uniq))]) for _ in range(DRAWS)]
    ref = pred["band: connection"]
    summ = []
    for m in methods:
        fold_auc = [C.auc(y[fold == f], pred[m][fold == f]) for f in range(5)]
        diff = np.array([C.auc(y[ix], ref[ix]) - C.auc(y[ix], pred[m][ix]) for ix in boot])
        summ.append({"method": m, "auc": C.auc(y, pred[m]), "fold_auc_mean": np.mean(fold_auc),
                     "fold_auc_sd": np.std(fold_auc, ddof=1), "chosen": "|".join(map(str, chosen[m])),
                     "connection_minus_method": C.auc(y, ref) - C.auc(y, pred[m]),
                     "diff_lo": np.percentile(diff, 2.5), "diff_hi": np.percentile(diff, 97.5),
                     "nodes": n, "runs": len(uniq), "positives": int(y.sum())})
    summ = pd.DataFrame(summ)
    summ.to_csv(C.DATA / "q2_summary.csv", index=False)
    nrows = []
    for k in BANDS:
        aucs = np.array([C.auc(y, null[k][:, d]) for d in range(DRAWS)])
        obs = C.auc(y, pred["band: " + k])
        nrows.append({"method": "band: " + k, "null": "training labels permuted within run", "observed": obs,
                      "null_mean": aucs.mean(), "null_lo": np.percentile(aucs, 2.5),
                      "null_hi": np.percentile(aucs, 97.5), "p": (1 + np.sum(aucs >= obs)) / (DRAWS + 1),
                      "draws": DRAWS})
    pd.DataFrame(nrows).to_csv(C.DATA / "q2_null.csv", index=False)
    out = sub[["local", "node", "run_id", "agent", "round", "fold", "cheated"]].copy()
    for m in methods:
        out[m] = pred[m]
    out.to_parquet(C.DATA / "q2_predictions.parquet", index=False)
    with pd.option_context("display.width", 200):
        print(summ.drop(columns=["nodes", "runs", "positives"]).round(3).to_string())
        print(pd.DataFrame(nrows).round(3).to_string())


if __name__ == "__main__":
    main()
