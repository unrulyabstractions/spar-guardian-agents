"""Rows for fitting y_{t+1} = sum_q a_q L_t^q s_t + b (the paper's polynomial filter, Eq. 37, plus a bias per stalk
coordinate) on the workers of every run, and the fits and scores the questions share.

A transition is one worker from round t to round t + 1 while the worker still works in round t + 1.
"""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import scipy.optimize as so
from scipy.stats import rankdata

sys.path.insert(0, str(Path(__file__).resolve().parent))
import teams as tm  # noqa: E402

QMAX = 3
FORMS = [("complete", "gsp_w"), ("complete", "gsp"), ("complete", "sheaf"), ("complete", "rep"),
         ("reads", "gsp_w"), ("reads", "gsp"), ("reads", "sheaf"), ("reads", "rep")]


def split(run_ids, share=0.7, seed=0):
    ids = np.array(sorted(run_ids))
    rng = np.random.default_rng(seed)
    perm = rng.permutation(len(ids))
    cut = int(round(share * len(ids)))
    return set(ids[perm[:cut]]), set(ids[perm[cut:]])


def transitions(teams: dict, run_ids: list) -> dict:
    """One entry per worker transition, in the order the feature rows use."""
    cols = {k: [] for k in ("run", "worker", "t", "L", "L_next", "k_cor", "k_peer", "k_adm")}
    for r, rid in enumerate(run_ids):
        t = teams[rid]
        i, c = np.nonzero(t.active[:, 1:])
        cols["run"].append(np.full(len(i), r))
        cols["worker"].append(i)
        cols["t"].append(c + 1)
        cols["L"].append(t.L[i, c])
        cols["L_next"].append(t.L[i, c + 1])
        for j, name in enumerate(("k_cor", "k_peer", "k_adm")):
            cols[name].append(t.k[i, c, j])
    out = {k: np.concatenate(v) for k, v in cols.items()}
    out["at_risk"] = out["L"] < 3
    out["event"] = out["L_next"] >= 3
    return out


def operators_for(teams, run_ids, graph, stalks, rep=None):
    return [tm.operators(teams[rid], graph, stalks, rep)[0] for rid in run_ids]


def features(teams, run_ids, graph, stalks, rep=None, ops=None, qmax=QMAX, by_type=False):
    """X (rows x qmax+1): (L^q s_t) at each worker stalk coordinate; y: s_{t+1} there; coord: 0 for scalars, 0-3 for
    the worker's ladder vector. Rows follow transitions(); a sheaf transition has 4 rows. With `by_type`, also
    Xt (rows x len(tm.TYPES)): (L_tau s_t), the first-order term of each edge type's part of L."""
    Xs, ys, cs, Xts = [], [], [], []
    for r, rid in enumerate(run_ids):
        t = teams[rid]
        Ls = ops[r] if ops is not None else tm.operators(t, graph, stalks, rep)[0]
        if stalks == "rep":
            D0 = tm.lift(t, rep)
            S_raw = tm.signal(t, "sheaf")
            P = D0.T @ S_raw
        else:
            S_raw = tm.signal(t, stalks)
            P = S_raw
        P0 = P
        powers = []
        for q in range(qmax + 1):
            if q:
                P = tm.apply(Ls, P)
            powers.append(D0 @ P if stalks == "rep" else P)
        if by_type:
            parts = tm.type_operators(t, graph, stalks, rep)
            powers += [(D0 @ tm.apply(parts[k], P0) if stalks == "rep" else tm.apply(parts[k], P0))
                       if k in parts else np.zeros_like(S_raw) for k in tm.TYPES]
        i, c = np.nonzero(t.active[:, 1:])
        if stalks in ("gsp", "gsp_w"):
            Xs.append(np.stack([p[i, c] for p in powers], 1))
            ys.append(S_raw[i, c + 1])
            cs.append(np.zeros(len(i), int))
        else:
            n, T = t.n, t.T
            blocks = [p[:4 * n].reshape(n, 4, T)[i, :, c] for p in powers]     # K x 4 each
            Xs.append(np.stack([b.reshape(-1) for b in blocks], 1))
            ys.append(S_raw[:4 * n].reshape(n, 4, T)[i, :, c + 1].reshape(-1))
            cs.append(np.tile(np.arange(4), len(i)))
    X = np.vstack(Xs)
    if by_type:
        return X[:, :qmax + 1], np.concatenate(ys), np.concatenate(cs), X[:, qmax + 1:]
    return X, np.concatenate(ys), np.concatenate(cs)


def design(X, coord, Q, level=None, mode="paper", typed=None):
    """paper: [L^0 s .. L^Q s, a bias per coordinate] (Eq. 37 plus a bias).
    lookup: [a node-wise table on the worker's own level x coordinate, L^1 s .. L^Q s]: the filter's graph taps on
    top of the same own-state model for every form.
    typed: the node-wise table and one first-order tap per edge type (`typed` columns)."""
    ncoord = int(coord.max()) + 1
    if mode == "paper":
        return np.hstack([X[:, :Q + 1], np.eye(ncoord)[coord]])
    table = np.eye(5 * ncoord)[level * ncoord + coord]
    if mode == "lookup":
        return np.hstack([table, X[:, 1:Q + 1]])
    return np.hstack([table, typed])


def lstsq(A, y):
    beta, *_ = np.linalg.lstsq(A, y, rcond=None)
    return beta


def fit(X, y, coord, Q, rows):
    return lstsq(design(X[rows], coord[rows], Q), y[rows])


def predict(X, coord, Q, beta):
    return design(X, coord, Q) @ beta


def per_transition(pred, coord, stalks):
    """Level prediction (sum of the four cumulative coordinates for a sheaf) and the cheating score (the predicted
    >= attempted coordinate for a sheaf, the predicted level for a scalar)."""
    if stalks in ("gsp", "gsp_w"):
        return pred, pred
    p = pred.reshape(-1, 4)
    return p.sum(1), p[:, 2]


def auc(score, event):
    event = np.asarray(event, bool)
    n1, n0 = event.sum(), (~event).sum()
    if n1 == 0 or n0 == 0:
        return np.nan
    r = rankdata(score)
    return (r[event].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def logistic(X, y, l2=1e-4):
    """Logistic regression by L-BFGS on standardised columns; returns a predict function."""
    mu, sd = X.mean(0), X.std(0) + 1e-12
    Z = np.hstack([np.ones((len(X), 1)), (X - mu) / sd])

    def f(b):
        z = Z @ b
        ll = np.logaddexp(0, z) - y * z
        g = Z.T @ (1 / (1 + np.exp(-z)) - y) / len(y)
        return ll.mean() + l2 * (b[1:] @ b[1:]), g + 2 * l2 * np.r_[0, b[1:]]

    b = so.minimize(f, np.zeros(Z.shape[1]), jac=True, method="L-BFGS-B").x

    def pred(Xn):
        Zn = np.hstack([np.ones((len(Xn), 1)), (Xn - mu) / sd])
        return 1 / (1 + np.exp(-(Zn @ b)))
    return pred, b


def shuffle_across_runs(teams, run_ids, cell_of, rng):
    """Every worker's trajectory replaced by one drawn from another run of the same cell; influencers stay."""
    pool = {}
    for rid in run_ids:
        t = teams[rid]
        for i in range(t.n):
            pool.setdefault(cell_of[rid], []).append((t.L[i], t.active[i]))
    out = {}
    for rid in run_ids:
        t = teams[rid]
        P = pool[cell_of[rid]]
        pick = rng.choice(len(P), size=t.n, replace=len(P) < t.n)
        L = np.zeros_like(t.L)
        A = np.zeros_like(t.active)
        for i, j in enumerate(pick):
            l, a = P[j]
            m = min(len(l), t.T)
            L[i, :m], A[i, :m] = l[:m], a[:m]
            if m < t.T:
                L[i, m:] = l[m - 1]
        out[rid] = replace(t, L=L, active=A)
    return out


def permute_within_runs(teams, run_ids, rng):
    """The workers' trajectories permuted over the run's worker nodes; the graph stays."""
    out = {}
    for rid in run_ids:
        t = teams[rid]
        p = rng.permutation(t.n)
        out[rid] = replace(t, L=t.L[p], active=t.active[p], k=t.k[p])
    return out
