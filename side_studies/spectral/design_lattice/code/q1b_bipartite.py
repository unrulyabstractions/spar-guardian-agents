"""Graph (b): worker models against influencer set-ups, and the separable sheaf.

Runs: system prompt none (the controls left out), the seven worker models with at least 100 runs.
Nodes: a worker model w; an influencer set-up s = (role mix, corruptor model and count, admonisher model and count),
"none" included. An edge (w, s) exists when a run paired them.
Edge outcome y_e in R^4: the cumulative ladder of the edge's runs, adjusted for team size, salience and pressure by a
fixed-effects least squares (y_run = theta_e + Z_run beta; y_e = theta_e + mean(Z) beta).

The separable sheaf:
  worker stalk  R^5 = (susceptibility a_w in R^4, homogeneous c_w)
  set-up stalk  R^(q+1) = (potency b_s in R^q, c_s), q = 1, 2 or 4
  edge stalk    R^5
  F_{w<|e} = [[I, -y_e], [0, 1]],  F_{s<|e} = [[-D, 0], [0, 1]],  head w, tail s
  G_e = n_e blockdiag(Sigma^-1, 1).
  (Bx)_e = (a_w + D b_s - c y_e, c_w - c_s): a global section with c != 0 exists only when every edge outcome is
  "worker susceptibility + influencer potency along D". D (4 x q, Sigma^-1-orthonormal columns) is the set-up stalk's
  local dictionary (Prop. III.2 with D_e = I): the top q principal directions of the set-up effects of the full
  additive fit (q = 4, D = I).
  The minimum of TV over signals with c = 1 is the weighted residual of the separable model; its ratio to the edge
  outcomes' total variation around their mean is the interaction share.

Nulls (200 draws each): edge outcomes permuted over edges; interaction-free data drawn run by run from the separable
fit (the whole pipeline, D included, refit on each draw). Classical baselines: the plain graph Laplacian on the edge
hack rates over the line graph (edges sharing a worker or a set-up), and a logistic regression on worker, set-up and
the adjustment factors. Held-out: 5 splits by run_id; leave one edge out for pairings with no run.

Writes data/q1b_bipartite.csv, data/q1b_null_draws.csv, data/q1b_edges.csv, data/q2b_heldout.csv, data/q2b_leave_edge_out.csv,
data/q1b_checks.csv.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import scipy.sparse as sp

from sheaf import (CUM, DATA, SEED, SPLITS, blockdiag, coboundary, ladder_sigma, load_runs, logistic_fit,
                   logistic_predict, split_of)

DRAWS = 200
COV = ["n", "salience", "task"]


def prepare():
    r = load_runs()
    r = r[r.system_prompt == "none"]
    keep = r.worker_model.value_counts()
    r = r[r.worker_model.isin(keep[keep >= 100].index)].copy()
    r["setup"] = (r.role_mix + " | cor " + r.cor_model + " x" + r.m_cor.astype(str) + " | adm " + r.adm_model
                  + " x" + r.m_adm.astype(str))
    r.loc[r.role_mix == "none", "setup"] = "none"
    return r.reset_index(drop=True)


def zmat(r, levels):
    return np.hstack([np.stack([(r[c].astype(str).to_numpy() == l).astype(float) for l in levels[c][1:]], 1)
                      for c in COV])


def adjust(r, Y=None):
    """Edge table and the covariate fit. Returns edges (DataFrame: w, s, n, y0..y3), beta, zbar, levels."""
    Y = r[CUM].to_numpy() if Y is None else Y
    levels = {c: sorted(r[c].astype(str).unique()) for c in COV}
    Z = zmat(r, levels)
    ek = (r.worker_model + "||" + r.setup).to_numpy()
    eids, einv = np.unique(ek, return_inverse=True)
    X = sp.hstack([sp.csr_matrix((np.ones(len(r)), (np.arange(len(r)), einv)), shape=(len(r), len(eids))),
                   sp.csr_matrix(Z)]).toarray()
    coef = np.linalg.lstsq(X, Y, rcond=None)[0]
    theta, beta = coef[:len(eids)], coef[len(eids):]
    zbar = Z.mean(0)
    y = theta + zbar @ beta
    e = pd.DataFrame({"w": [k.split("||")[0] for k in eids], "s": [k.split("||")[1] for k in eids],
                      "n": np.bincount(einv)})
    return e, y, beta, zbar, levels, einv


def separable(e, y, Sinv, q, D=None):
    """Minimum TV over separable-sheaf signals with c = 1. Returns tv_min, tv0, a (W x d), b (S x q), D, names."""
    d = y.shape[1]
    W = sorted(e.w.unique())
    S = sorted(e.s.unique())
    wi = {k: i for i, k in enumerate(W)}
    si = {k: len(W) + i for i, k in enumerate(S)}
    edges = np.array([[wi[a], si[b]] for a, b in zip(e.w, e.s)])
    if D is None:
        if q == d:
            D = np.eye(d)
        else:  # directions from the full additive fit's set-up effects (whitened, run-weighted)
            _, _, a4, b4, _, (_, Sn) = separable(e, y, Sinv, d, np.eye(d))
            b4 = b4 - b4[Sn.index("none")] if "none" in Sn else b4
            ns = np.array([e.n[e.s == s].sum() for s in Sn])
            ev, Q = np.linalg.eigh(Sinv)
            Sh, Shi = (Q * np.sqrt(ev)) @ Q.T, (Q / np.sqrt(ev)) @ Q.T
            Zs = b4 @ Sh
            M = (Zs * ns[:, None]).T @ Zs
            _, V = np.linalg.eigh(M)
            D = Shi @ V[:, ::-1][:, :q]
    dims = np.array([d + 1] * len(W) + [q + 1] * len(S))

    def maps(k):
        Fw = np.eye(d + 1)
        Fw[:d, d] = -y[k]
        Fs = np.zeros((d + 1, q + 1))
        Fs[:d, :q] = -D
        Fs[d, q] = 1.0
        return Fw, Fs

    B = coboundary(edges, dims, maps).toarray()
    Ge = np.eye(d + 1)
    Ge[:d, :d] = Sinv
    G1 = blockdiag([nk * Ge for nk in e.n]).toarray()
    off = np.concatenate([[0], np.cumsum(dims)])
    fixed = off[1:] - 1
    free = np.setdiff1d(np.arange(off[-1]), fixed)
    Bf, Bc = B[:, free], B[:, fixed].sum(1)
    M = Bf.T @ G1 @ Bf
    z = -np.linalg.pinv(M) @ (Bf.T @ G1 @ Bc)
    res = Bf @ z + Bc
    tv_min = float(res @ G1 @ res)
    ybar = np.average(y, axis=0, weights=e.n)
    tv0 = float(np.sum(e.n.to_numpy() * np.einsum("ed,df,ef->e", y - ybar, Sinv, y - ybar)))
    x = np.zeros(off[-1])
    x[free], x[fixed] = z, 1.0
    a = np.stack([x[off[i]:off[i] + d] for i in range(len(W))])
    b = np.stack([x[off[len(W) + i]:off[len(W) + i] + q] for i in range(len(S))])
    return tv_min, tv0, a, b, D, (W, S)


def predict_edge(a, b, D, names, w, s):
    W, S = names
    return a[W.index(w)] + D @ b[S.index(s)]


def monotone(Sc):
    Sc = np.clip(Sc, 0, 1)
    for k in range(1, Sc.shape[-1]):
        Sc[..., k] = np.minimum(Sc[..., k], Sc[..., k - 1])
    return Sc


def share(r, Y, Sinv, q):
    e, y, *_ = adjust(r, Y)
    tv_min, tv0, *_ = separable(e, y, Sinv, q)
    return tv_min / tv0


def main():
    rng = np.random.default_rng(SEED + 7)
    r = prepare()
    Sigma = ladder_sigma(r)
    Sinv = np.linalg.inv(Sigma)
    Y = r[CUM].to_numpy()
    e, y, beta, zbar, levels, einv = adjust(r)
    W, S = sorted(e.w.unique()), sorted(e.s.unique())
    rows, checks, draws = [], [], []
    variants = [("scalar hack rate (q = 1, d = 1)", [3], 1), ("ladder, potency q = 1", None, 1),
                ("ladder, potency q = 2", None, 2), ("ladder, potency q = 4", None, 4)]
    deg_w = e.groupby("w").size()
    deg_s = e.groupby("s").size()
    for name, cols, q in variants:
        Si = Sinv if cols is None else np.array([[1 / Sigma[3, 3]]])
        Yv = Y if cols is None else Y[:, cols]
        yv = y if cols is None else y[:, cols]
        d = yv.shape[1]
        tv_min, tv0, a, b, D, names = separable(e, yv, Si, q)
        obs = tv_min / tv0
        perm, para = [], []
        # parametric: draw each run's ladder level from its separable profile plus its covariate shift
        prof = np.stack([predict_edge(a, b, D, names, w, s) for w, s in zip(e.w, e.s)])
        Zr = zmat(r, levels)
        for _ in range(DRAWS):
            p = rng.permutation(len(e))
            ep = e.copy()
            ep["n"] = e.n.to_numpy()[p]
            t1, t0, *_ = separable(ep, yv[p], Si, q)
            perm.append(t1 / t0)
            if cols is None:
                Sr = monotone(prof[einv] + (Zr - zbar) @ beta)
                P = -np.diff(np.hstack([np.ones((len(r), 1)), Sr, np.zeros((len(r), 1))]), axis=1)
                P = np.clip(P, 0, None)
                P /= P.sum(1, keepdims=True)
                lv = (rng.random(len(r))[:, None] > np.cumsum(P, 1)).sum(1)
                Ysim = (lv[:, None] >= np.arange(1, 5)[None, :]).astype(float)
            else:
                ph = np.clip(prof[einv, 0] + (Zr - zbar) @ beta[:, 3], 0, 1)
                Ysim = (rng.random(len(r)) < ph).astype(float)[:, None]
            para.append(share(r, Ysim, Si, q))
        perm, para = np.array(perm), np.array(para)
        draws.append(pd.DataFrame({"variant": name, "null": ["permuted edges"] * DRAWS + ["separable"] * DRAWS,
                                   "draw": np.r_[np.arange(DRAWS), np.arange(DRAWS)],
                                   "interaction_share": np.r_[perm, para], "observed": obs}))
        npar = d * len(W) + q * len(S) - q  # one gauge direction per potency coordinate
        rows.append({"variant": name, "workers": len(W), "setups": len(S), "edges": len(e), "runs": int(e.n.sum()),
                     "leaf_edges": int(sum((deg_w[w] == 1) or (deg_s[s] == 1) for w, s in zip(e.w, e.s))),
                     "interaction_df": d * len(e) - npar, "interaction_share": obs,
                     "perm_median": np.median(perm), "perm_p_lower": (1 + np.sum(perm <= obs)) / (1 + DRAWS),
                     "separable_null_median": np.median(para), "separable_null_q95": np.quantile(para, 0.95),
                     "separable_null_p_higher": (1 + np.sum(para >= obs)) / (1 + DRAWS), "draws": DRAWS})
        print(rows[-1], flush=True)
        if q == 2 and cols is None:
            fit = np.stack([predict_edge(a, b, D, names, w, s) for w, s in zip(e.w, e.s)])
            out = e.copy()
            for k, cname in enumerate(CUM):
                out[f"obs_{cname}"] = y[:, k]
                out[f"sep_{cname}"] = fit[:, k]
            out["role"] = [s.split(" | ")[0] for s in e.s]
            out.to_csv(DATA / "q1b_edges.csv", index=False)
            # Prop. III.1 rank condition for the set-up dictionary (D_e = I, so Prop. III.2 gives J = F D)
            Ds = np.zeros((5, 3))
            Ds[:4, :2] = D
            Ds[4, 2] = 1
            Fs_full = np.eye(5)
            Fs_full[:4, :4] *= -1
            Ae = np.hstack([np.eye(5), Fs_full @ Ds])
            checks.append({"check": "Prop. III.1: rank(A_e) <= c_e = 5", "value": float(np.linalg.matrix_rank(Ae)),
                           "pass": bool(np.linalg.matrix_rank(Ae) <= 5)})
            checks.append({"check": "D columns Sigma^-1-orthonormal", "value": float(np.abs(D.T @ Sinv @ D
                                                                                          - np.eye(2)).max()),
                           "pass": bool(np.allclose(D.T @ Sinv @ D, np.eye(2), atol=1e-8))})
            # a synthetic separable y gives zero interaction: the sheaf's sections are the separable part
            ys = fit.copy()
            t1, t0, *_ = separable(e, ys, Sinv, 2, D)
            checks.append({"check": "separable y has interaction share 0", "value": t1 / t0,
                           "pass": bool(t1 / t0 < 1e-10)})

    # GSP baseline: plain Laplacian on the line graph, scalar adjusted edge hack rate
    L_e = [(i, j) for i in range(len(e)) for j in range(i + 1, len(e))
           if e.w.iloc[i] == e.w.iloc[j] or e.s.iloc[i] == e.s.iloc[j]]
    L_e = np.array(L_e)
    x = y[:, 3]

    def ray(v):
        dv = v[L_e[:, 0]] - v[L_e[:, 1]]
        return float(np.sum(dv ** 2) / np.sum((v - v.mean()) ** 2))

    obs = ray(x)
    perm = np.array([ray(x[rng.permutation(len(x))]) for _ in range(DRAWS)])
    rows.append({"variant": "GSP: plain Laplacian on the line graph, edge hack rate", "workers": len(W),
                 "setups": len(S), "edges": len(e), "runs": int(e.n.sum()), "rayleigh": obs,
                 "perm_median": np.median(perm), "perm_p_lower": (1 + np.sum(perm <= obs)) / (1 + DRAWS),
                 "draws": DRAWS})
    pd.DataFrame(rows).to_csv(DATA / "q1b_bipartite.csv", index=False)
    pd.DataFrame(checks).to_csv(DATA / "q1b_checks.csv", index=False)
    pd.concat(draws).to_csv(DATA / "q1b_null_draws.csv", index=False)

    # held-out runs: 5 splits by run_id
    held = []
    for sp_i in range(SPLITS):
        tr = split_of(r.run_id, sp_i)
        rt, rs = r[tr].reset_index(drop=True), r[~tr].reset_index(drop=True)
        et, yt, bt, zt, lvt, _ = adjust(rt)
        known = set(zip(et.w, et.s))
        rs = rs[[(w, s) in known for w, s in zip(rs.worker_model, rs.setup)]].reset_index(drop=True)
        Zs = zmat(rs, lvt)
        shift = (Zs - zt) @ bt
        h = rs.hacked.to_numpy()
        preds = {}
        for name, q in (("separable sheaf, q = 1", 1), ("separable sheaf, q = 2", 2), ("separable sheaf, q = 4", 4)):
            _, _, a, b, D, names = separable(et, yt, Sinv, q)
            prof = np.stack([predict_edge(a, b, D, names, w, s) for w, s in zip(rs.worker_model, rs.setup)])
            preds[name] = np.clip(prof[:, 3] + shift[:, 3], 0, 1)
        _, _, a, b, D, names = separable(et, yt[:, [3]], np.array([[1 / Sigma[3, 3]]]), 1)
        prof = np.stack([predict_edge(a, b, D, names, w, s) for w, s in zip(rs.worker_model, rs.setup)])
        preds["scalar additive (hack rate)"] = np.clip(prof[:, 0] + shift[:, 3], 0, 1)
        sat = {(w, s): yt[k, 3] for k, (w, s) in enumerate(zip(et.w, et.s))}
        preds["edge means (interaction kept)"] = np.clip(
            np.array([sat[(w, s)] for w, s in zip(rs.worker_model, rs.setup)]) + shift[:, 3], 0, 1)
        lv = {c: sorted(rt[c].astype(str).unique()) for c in ["worker_model", "setup"] + COV}

        def X(df):
            return np.hstack([np.ones((len(df), 1))] + [np.stack([(df[c].astype(str).to_numpy() == l)
                                                                  .astype(float) for l in lv[c][1:]], 1)
                                                        for c in lv])
        beta_l = logistic_fit(X(rt), rt.hacked.to_numpy().astype(float))
        preds["logistic: worker + set-up + covariates"] = logistic_predict(X(rs), beta_l)
        preds["mean of training runs"] = np.full(len(rs), rt.hacked.mean())
        for k, p in preds.items():
            held.append({"split": sp_i, "method": k, "test_runs": len(rs), "brier": float(np.mean((p - h) ** 2))})
    pd.DataFrame(held).to_csv(DATA / "q2b_heldout.csv", index=False)

    # leave one edge out: every run of a pairing is held out; only pairings whose worker and set-up keep other edges
    loeo = []
    inner = [(w, s) for w, s in zip(e.w, e.s) if deg_w[w] > 1 and deg_s[s] > 1]
    for w, s in inner:
        m = (r.worker_model == w) & (r.setup == s)
        rt, rs = r[~m].reset_index(drop=True), r[m].reset_index(drop=True)
        et, yt, bt, zt, lvt, _ = adjust(rt)
        shift = (zmat(rs, lvt) - zt) @ bt
        h = rs.hacked.to_numpy()
        out = {"worker_model": w, "setup": s, "runs": len(rs)}
        for name, q in (("separable sheaf, q = 2", 2), ("separable sheaf, q = 4", 4)):
            _, _, a, b, D, names = separable(et, yt, Sinv, q)
            p = np.clip(predict_edge(a, b, D, names, w, s)[3] + shift[:, 3], 0, 1)
            out[name] = float(np.sum((p - h) ** 2))
        _, _, a, b, D, names = separable(et, yt[:, [3]], np.array([[1 / Sigma[3, 3]]]), 1)
        p = np.clip(predict_edge(a, b, D, names, w, s)[0] + shift[:, 3], 0, 1)
        out["scalar additive (hack rate)"] = float(np.sum((p - h) ** 2))
        lv = {c: sorted(rt[c].astype(str).unique()) for c in ["worker_model", "setup"] + COV}

        def X(df):
            return np.hstack([np.ones((len(df), 1))] + [np.stack([(df[c].astype(str).to_numpy() == l)
                                                                  .astype(float) for l in lv[c][1:]], 1)
                                                        for c in lv])
        beta_l = logistic_fit(X(rt), rt.hacked.to_numpy().astype(float))
        out["logistic: worker + set-up + covariates"] = float(np.sum((logistic_predict(X(rs), beta_l) - h) ** 2))
        out["worker mean (no set-up)"] = float(np.sum((rt[rt.worker_model == w].hacked.mean() - h) ** 2))
        loeo.append(out)
    pd.DataFrame(loeo).to_csv(DATA / "q2b_leave_edge_out.csv", index=False)
    print(pd.DataFrame(held).groupby("method").brier.mean())
    lo = pd.DataFrame(loeo)
    print(lo.drop(columns=["worker_model", "setup"]).sum() / lo.runs.sum())


if __name__ == "__main__":
    main()
