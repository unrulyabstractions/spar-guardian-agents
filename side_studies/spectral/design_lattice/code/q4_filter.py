"""Polynomial sheaf filters (Eq. 37-41) as held-out denoising of condition outcomes.

For each split by run_id, on the conditions with training runs (graph restricted to them): the signal is each
condition's training-half hack rate; a polynomial filter y = sum_q a_q L^q x smooths it; the score is the Brier score
of the condition's test runs. The coefficients a_q (Q = 4) are fitted by Eq. (41) to the gain g(mu) = 1 / (1 + tau mu)
at the distinct frequencies of L scaled to [0, 1]. tau is chosen on split 0 and scored on splits 1 to 4.

Operators: plain Laplacian (scalar, G0 = I); ladder sheaf (count metric; on the hacked coordinate its filter is the
scalar count-weighted one, q1_checks.csv); main-effects sheaf (the ladder sheaf's filter applied to the residual from a
logistic regression fitted on the training half, mu added back). Baselines without a graph: the raw training-half
rate, the logistic regression alone, and the logistic regression plus the condition's own residual shrunk by
n / (n + lambda), lambda chosen on split 0 (it uses the condition's own runs as the filters do, with no graph).
Null: the main-effects sheaf filter at its chosen strength on 200 degree-preserving rewirings of each graph, scored on
splits 1 to 4.

Writes data/q4_filtering.csv and data/q4_null_draws.csv.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import scipy.linalg as sla
import scipy.sparse as sp

from q1_smoothness import rewire
from sheaf import (DATA, FACTORS, SEED, SPLITS, cond_key, count_weights, design_matrix, eigenspaces, knn_edges, load_runs,
                   logistic_fit, logistic_predict, split_of)

Q = 4
TAUS = [0.0, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0]
SHRINK = [0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0]
DRAWS = 200


def operator(E, N, n=None):
    w = np.ones(len(E)) if n is None else count_weights(E, n)
    m = np.ones(N) if n is None else n.astype(float)
    B = sp.csr_matrix((np.r_[np.ones(len(E)), -np.ones(len(E))],
                       (np.r_[np.arange(len(E)), np.arange(len(E))], np.r_[E[:, 0], E[:, 1]])), shape=(len(E), N))
    K = (B.T @ sp.diags(w) @ B).toarray()
    L = K / m[:, None]  # L = G0^-1 B^T G1 B
    lam = sla.eigh(K, np.diag(m), eigvals_only=True)
    return L, np.clip(lam, 0, None)


def poly_filter(L, lam, x, tau):
    """Eq. (37)-(41): least-squares polynomial fit of the gain at the distinct frequencies, applied as sum a_q L^q x."""
    s = lam.max()
    mu = np.array([lam[g].mean() for g in eigenspaces(lam, tol=1e-9)]) / s
    Phi = np.vander(mu, Q + 1, increasing=True)
    a = np.linalg.pinv(Phi) @ (1.0 / (1.0 + tau * mu))
    y, p = a[0] * x, x.copy()
    for q in range(1, Q + 1):
        p = (L @ p) / s
        y = y + a[q] * p
    return y, float(np.max(np.abs(Phi @ a - 1.0 / (1.0 + tau * mu))))


def brier(p, h, n):
    p = np.clip(p, 0, 1)
    return float(np.sum(h * (1 - p) ** 2 + (n - h) * p ** 2) / n.sum())


def main():
    r = load_runs()
    r["key"] = cond_key(r)
    c = pd.read_parquet(DATA / "conditions.parquet")
    lat = pd.read_csv(DATA / "lattice_edges.csv")[["i", "j"]].to_numpy()
    levels = {f: sorted(c[f].astype(str).unique()) for f in FACTORS}
    Xc, _ = design_matrix(c, levels)
    rows, kept = [], {}
    for split in range(SPLITS):
        tr = split_of(r.run_id, split)
        rt, rs = r[tr], r[~tr]
        n_tr = rt.groupby("key").size().reindex(c.key).fillna(0).to_numpy()
        h_tr = rt.groupby("key").hacked.sum().reindex(c.key).fillna(0).to_numpy()
        n_te = rs.groupby("key").size().reindex(c.key).fillna(0).to_numpy()
        h_te = rs.groupby("key").hacked.sum().reindex(c.key).fillna(0).to_numpy()
        keep = np.flatnonzero(n_tr > 0)
        ev = n_te[keep] > 0
        remap = -np.ones(len(c), int)
        remap[keep] = np.arange(len(keep))
        x = h_tr[keep] / n_tr[keep]
        Xr, _ = design_matrix(rt, levels)
        mu = logistic_predict(Xc, logistic_fit(Xr, rt.hacked.to_numpy().astype(float)))[keep]
        score = (lambda p, ev=ev, h=h_te[keep], n=n_te[keep]: brier(p[ev], h[ev], n[ev]))
        meta = {"conditions": int(ev.sum()), "test_runs": int(n_te[keep][ev].sum())}
        for k, p in {"raw training rate": x, "logistic regression": mu}.items():
            rows.append({"split": split, "graph": "none", "operator": k, "strength": np.nan,
                         "gain_fit_error": np.nan, "brier": score(p), **meta})
        # no graph, own runs used: the main effects plus the condition's own residual shrunk by n / (n + lambda)
        for lam_ in SHRINK:
            k = n_tr[keep] / (n_tr[keep] + lam_)
            rows.append({"split": split, "graph": "none", "operator": "logistic plus own residual, shrunk",
                         "strength": lam_, "gain_fit_error": np.nan, "brier": score(mu + k * (x - mu)), **meta})
        for gname, E in (("lattice", lat), ("knn", knn_edges(c, rt))):
            Es = E[(remap[E[:, 0]] >= 0) & (remap[E[:, 1]] >= 0)]
            Es = remap[Es]
            kept[(split, gname)] = (Es, x, mu, n_tr[keep], score)
            Lp, lp = operator(Es, len(keep))
            Lc, lc = operator(Es, len(keep), n_tr[keep])
            for tau in TAUS:
                for op, (L, lam, sig, add) in {"plain Laplacian": (Lp, lp, x, 0.0),
                                               "ladder sheaf": (Lc, lc, x, 0.0),
                                               "main-effects sheaf": (Lc, lc, x - mu, mu)}.items():
                    y, err = poly_filter(L, lam, sig, tau)
                    rows.append({"split": split, "graph": gname, "operator": op, "strength": tau,
                                 "gain_fit_error": err, "brier": score(y + add), **meta})
        print(split, flush=True)
    d = pd.DataFrame(rows)
    # each strength chosen on split 0 for each graph and operator, scored on splits 1 to 4
    pick = d[(d.split == 0) & d.strength.notna()].sort_values("brier").groupby(["graph", "operator"]).strength.first()
    d["chosen_on_split0"] = [bool(pd.isna(t) or t == pick.get((g, o), np.nan))
                             for g, o, t in zip(d.graph, d.operator, d.strength)]
    d.to_csv(DATA / "q4_filtering.csv", index=False)

    # null: the main-effects sheaf filter at its chosen strength on degree-preserving rewirings of each graph
    rng = np.random.default_rng(SEED + 4)
    nulls = []
    for gname in ("lattice", "knn"):
        tau = pick[(gname, "main-effects sheaf")]
        for draw in range(DRAWS):
            vals = []
            for split in range(1, SPLITS):
                Es, x, mu, n, score = kept[(split, gname)]
                Er = rewire(Es, len(x), rng)
                L, lam = operator(Er, len(x), n)
                vals.append(score(poly_filter(L, lam, x - mu, tau)[0] + mu))
            nulls.append({"graph": gname, "draw": draw, "strength": tau, "brier_splits_1_4": float(np.mean(vals))})
        print(gname, "null done", flush=True)
    pd.DataFrame(nulls).to_csv(DATA / "q4_null_draws.csv", index=False)
    s = d[d.chosen_on_split0 & (d.split > 0)].groupby(["graph", "operator"]).agg(
        brier=("brier", "mean"), sd=("brier", "std"), strength=("strength", "first"), err=("gain_fit_error", "max"))
    print(s.round(4).to_string())
    nl = pd.DataFrame(nulls)
    for g in ("lattice", "knn"):
        obs = s.loc[(g, "main-effects sheaf"), "brier"]
        v = nl[nl.graph == g].brier_splits_1_4.to_numpy()
        print(g, "observed", round(obs, 4), "rewired median", round(np.median(v), 4), "p",
              (1 + np.sum(v <= obs)) / (1 + DRAWS))


if __name__ == "__main__":
    main()
