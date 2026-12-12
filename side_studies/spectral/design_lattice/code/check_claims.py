"""Checker's extra tests of design_lattice's claims (one per claim family). Each part writes one csv in data/.

  resid    Claim "on the lattice the main-effects sheaf's residual is no smoother than relabelled nodes": the same
           statistic on the four other run splits (1 to 4), beside the plain Laplacian on the scalar hack-rate
           residual, 200 relabellings each. Also the raw test-half hack rate (split 0) on the lattice.
           -> data/check_resid_splits.csv
  core     Claim "the separable sheaf captures most of the cross": the interaction share on the 2-core of the
           bipartite graph (leaf pairings removed until none is left: a leaf set-up's potency fits its one pairing
           exactly), with 200 edge permutations and 200 interaction-free draws. -> data/check_core.csv
  logit    Claim "a small interaction remains beyond noise": the same question on the logit scale. Logistic
           regression with worker + set-up + covariates against one with a coefficient per pairing + covariates;
           likelihood-ratio statistic against 200 parametric draws from the additive logistic fit.
           -> data/check_logit_interaction.csv
  filter   Claim "the main-effects sheaf filter beats the logistic regression and its rewired nulls; small edge over
           shrinkage": the plain graph Laplacian filter on the same residual (the GSP version of that sheaf), and
           20 further run splits (5 to 24) with every strength fixed at its split-0 choice. -> data/check_filter.csv
  sampling Claim "random choice beats Algorithm 1 at most budgets": every design scored on one common test set per
           split, budget and graph (test runs of the conditions chosen by none of the three designs), the team's
           designs reproduced exactly (same seed, same draw order). -> data/check_sampling_common.csv

    uv run --with scipy --with networkx python tmp/spectral/design_lattice/code/check_claims.py <part>
"""
from __future__ import annotations

import sys

import networkx as nx
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components
import numpy as np
import pandas as pd

import q1_smoothness as Q1
import q1b_bipartite as QB
import q2_sampling as Q2
import q4_filter as Q4
from sheaf import (CUM, DATA, FACTORS, SEED, SPLITS, cond_key, count_weights, design_matrix, greedy, knn_edges,
                   ladder_sigma, load_runs, logistic_fit, logistic_predict, loo_band, recover, split_of)

DRAWS = 200


# ------------------------------------------------------------------------------------------------ resid
def part_resid():
    rng = np.random.default_rng(SEED + 501)
    r = load_runs()
    c = pd.read_parquet(DATA / "conditions.parquet")
    lat = pd.read_csv(DATA / "lattice_edges.csv")[["i", "j"]].to_numpy()
    Sinv = np.linalg.inv(ladder_sigma(r))
    keys = c.key.to_numpy()
    rows = []
    for split in range(SPLITS):
        tr = split_of(r.run_id, split)
        Xd, lv = design_matrix(r[tr])
        mu = np.stack([logistic_predict(design_matrix(c, lv)[0], logistic_fit(Xd, r.loc[tr, k].to_numpy()))
                       for k in CUM], 1)
        te = r[~tr].copy()
        te["key"] = cond_key(te)
        tg = te.groupby("key")
        has = np.isin(keys, list(tg.groups))
        idx = np.flatnonzero(has)
        remap = -np.ones(len(c), int)
        remap[idx] = np.arange(len(idx))
        n_te = tg.size().reindex(keys[idx]).to_numpy()
        Y = tg[CUM].mean().reindex(keys[idx]).to_numpy()
        R = Y - mu[idx]
        Es = remap[lat[has[lat[:, 0]] & has[lat[:, 1]]]]
        jobs = [("gsp_resid", R[:, [3]], None, np.eye(1)), ("sheaf_main", R, n_te, Sinv)]
        if split == 0:
            jobs.append(("gsp_raw_testhalf", Y[:, [3]], None, np.eye(1)))
        comp = connected_components(sp.csr_matrix((np.ones(len(Es)), (Es[:, 0], Es[:, 1])),
                                                  shape=(len(idx), len(idx))), directed=False)[1]

        def rayleigh(X, n, S):
            """TV(x) / ||x - ker||^2_G0 in closed form: the kernel of a constant sheaf is the constants on each
            connected component, so the projection removes each component's n-weighted mean."""
            m = np.ones(len(X)) if n is None else n.astype(float)
            w = np.ones(len(Es)) if n is None else count_weights(Es, n)
            dx = X[Es[:, 0]] - X[Es[:, 1]]
            tvx = float(np.sum(w * np.einsum("ed,df,ef->e", dx, S, dx)))
            mean = np.stack([np.bincount(comp, weights=m * X[:, k]) / np.bincount(comp, weights=m)
                             for k in range(X.shape[1])], 1)[comp]
            xc = X - mean
            return tvx / float(np.sum(m * np.einsum("id,df,if->i", xc, S, xc)))

        for op, X, n, S in jobs:
            lam, e = Q1.spectrum(Es, X, n, S)
            ray, band, _ = Q1.stats(lam, e)
            fast = rayleigh(X, n, S)
            assert abs(fast - ray) < 1e-8 * ray, (op, fast, ray)  # closed form = the team's spectral statistic
            perm = []
            for _ in range(DRAWS):
                p = rng.permutation(len(X))
                perm.append(rayleigh(X[p], None if n is None else n[p], S))
            perm = np.array(perm)
            rows.append({"split": split, "graph": "lattice", "operator": op, "conditions": len(idx),
                         "runs": int(n_te.sum()), "rayleigh": ray, "perm_median": float(np.median(perm)),
                         "perm_p_lower": (1 + np.sum(perm <= ray)) / (1 + DRAWS), "draws": DRAWS})
            print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(DATA / "check_resid_splits.csv", index=False)


# ------------------------------------------------------------------------------------------------ core
def part_core():
    rng = np.random.default_rng(SEED + 502)
    r = QB.prepare()
    G = nx.Graph()
    pairs = r.groupby(["worker_model", "setup"]).size().reset_index()
    G.add_edges_from((("w", w), ("s", s)) for w, s in zip(pairs.worker_model, pairs.setup))
    core = nx.k_core(G, 2)
    keep = {(a[1], b[1]) if a[0] == "w" else (b[1], a[1]) for a, b in core.edges()}
    rc = r[[(w, s) in keep for w, s in zip(r.worker_model, r.setup)]].reset_index(drop=True)
    Sigma = ladder_sigma(r)
    rows = []
    for name, cols, q in (("hack rate only (d = 1, q = 1)", [3], 1), ("ladder, potency q = 2", None, 2)):
        Si = np.linalg.inv(Sigma) if cols is None else np.array([[1 / Sigma[3, 3]]])
        for label, rr in (("all pairings", r), ("2-core", rc)):
            Yall = rr[CUM].to_numpy()
            Yv = Yall if cols is None else Yall[:, cols]
            e, y, beta, zbar, levels, einv = QB.adjust(rr, Yv)
            tv_min, tv0, a, b, D, names = QB.separable(e, y, Si, q)
            obs = tv_min / tv0
            prof = np.stack([QB.predict_edge(a, b, D, names, w, s) for w, s in zip(e.w, e.s)])
            Zr = QB.zmat(rr, levels)
            perm, para = [], []
            for _ in range(DRAWS):
                p = rng.permutation(len(e))
                ep = e.copy()
                ep["n"] = e.n.to_numpy()[p]
                t1, t0, *_ = QB.separable(ep, y[p], Si, q)
                perm.append(t1 / t0)
                if cols is None:
                    Sr = QB.monotone(prof[einv] + (Zr - zbar) @ beta)
                    P = -np.diff(np.hstack([np.ones((len(rr), 1)), Sr, np.zeros((len(rr), 1))]), axis=1)
                    P = np.clip(P, 0, None)
                    P /= P.sum(1, keepdims=True)
                    lv = (rng.random(len(rr))[:, None] > np.cumsum(P, 1)).sum(1)
                    Ysim = (lv[:, None] >= np.arange(1, 5)[None, :]).astype(float)
                else:
                    ph = np.clip(prof[einv, 0] + (Zr - zbar) @ beta[:, 0], 0, 1)
                    Ysim = (rng.random(len(rr)) < ph).astype(float)[:, None]
                para.append(QB.share(rr, Ysim, Si, q))
            perm, para = np.array(perm), np.array(para)
            rows.append({"variant": name, "graph": label, "workers": e.w.nunique(), "setups": e.s.nunique(),
                         "edges": len(e), "runs": int(e.n.sum()), "interaction_share": obs,
                         "perm_median": float(np.median(perm)), "perm_p_lower": (1 + np.sum(perm <= obs)) / (1 + DRAWS),
                         "separable_null_median": float(np.median(para)),
                         "separable_null_q95": float(np.quantile(para, 0.95)),
                         "separable_null_p_higher": (1 + np.sum(para >= obs)) / (1 + DRAWS), "draws": DRAWS})
            print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(DATA / "check_core.csv", index=False)


# ------------------------------------------------------------------------------------------------ logit
def part_logit():
    rng = np.random.default_rng(SEED + 503)
    r = QB.prepare()
    r["pair"] = r.worker_model + "||" + r.setup
    h = r.hacked.to_numpy().astype(float)

    def onehot(df, cols):
        lv = {c: sorted(df[c].astype(str).unique()) for c in cols}
        return np.hstack([np.ones((len(df), 1))] + [np.stack([(df[c].astype(str).to_numpy() == l).astype(float)
                                                              for l in lv[c][1:]], 1) for c in cols])

    Xa = onehot(r, ["worker_model", "setup"] + QB.COV)
    Xi = onehot(r, ["pair"] + QB.COV)

    def dev(X, y):
        beta = logistic_fit(X, y, l2=1e-2)
        z = X @ beta
        return 2 * float(np.sum(np.logaddexp(0, z) - y * z)), beta

    da, ba = dev(Xa, h)
    di, _ = dev(Xi, h)
    lr = da - di
    pa = logistic_predict(Xa, ba)
    null = []
    for _ in range(DRAWS):
        ys = (rng.random(len(r)) < pa).astype(float)
        null.append(dev(Xa, ys)[0] - dev(Xi, ys)[0])
    null = np.array(null)
    out = {"runs": len(r), "pairings": r.pair.nunique(), "workers": r.worker_model.nunique(),
           "setups": r.setup.nunique(), "extra_parameters": Xi.shape[1] - Xa.shape[1], "lr_statistic": lr,
           "null_median": float(np.median(null)), "null_q95": float(np.quantile(null, 0.95)),
           "p_higher": (1 + np.sum(null >= lr)) / (1 + DRAWS), "draws": DRAWS, "l2": 1e-2}
    print(out, flush=True)
    pd.DataFrame([out]).to_csv(DATA / "check_logit_interaction.csv", index=False)


# ------------------------------------------------------------------------------------------------ filter
def part_filter():
    r = load_runs()
    r["key"] = cond_key(r)
    c = pd.read_parquet(DATA / "conditions.parquet")
    lat = pd.read_csv(DATA / "lattice_edges.csv")[["i", "j"]].to_numpy()
    levels = {f: sorted(c[f].astype(str).unique()) for f in FACTORS}
    Xc, _ = design_matrix(c, levels)
    rows = []
    for split in range(25):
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

        def score(p):
            return Q4.brier(p[ev], h_te[keep][ev], n_te[keep][ev])

        base = {"split": split, "conditions": int(ev.sum()), "test_runs": int(n_te[keep][ev].sum())}
        rows.append({**base, "graph": "none", "operator": "logistic regression", "strength": np.nan,
                     "brier": score(mu)})
        for lam_ in Q4.SHRINK:
            k = n_tr[keep] / (n_tr[keep] + lam_)
            rows.append({**base, "graph": "none", "operator": "logistic plus own residual, shrunk", "strength": lam_,
                         "brier": score(mu + k * (x - mu))})
        for gname, E in (("lattice", lat), ("knn", knn_edges(c, rt))):
            Es = remap[E[(remap[E[:, 0]] >= 0) & (remap[E[:, 1]] >= 0)]]
            Lp, lp = Q4.operator(Es, len(keep))
            Lc, lc = Q4.operator(Es, len(keep), n_tr[keep])
            for tau in Q4.TAUS:
                for op, (L, lam) in {"plain Laplacian on the residual": (Lp, lp),
                                     "main-effects sheaf": (Lc, lc)}.items():
                    y, _ = Q4.poly_filter(L, lam, x - mu, tau)
                    rows.append({**base, "graph": gname, "operator": op, "strength": tau, "brier": score(y + mu)})
        print(split, flush=True)
    d = pd.DataFrame(rows)
    pick = d[(d.split == 0) & d.strength.notna()].sort_values("brier").groupby(["graph", "operator"]).strength.first()
    d["chosen_on_split0"] = [bool(pd.isna(t) or t == pick.get((g, o), np.nan))
                             for g, o, t in zip(d.graph, d.operator, d.strength)]
    d.to_csv(DATA / "check_filter.csv", index=False)
    print(pick)
    s = d[d.chosen_on_split0 & (d.split > 0)]
    for block, lo, hi in (("splits 1 to 4", 1, 4), ("splits 5 to 24", 5, 24)):
        x = s[(s.split >= lo) & (s.split <= hi)].pivot_table(index="split", columns=["graph", "operator"],
                                                             values="brier")
        print(block)
        print(x.mean().round(4).to_string())


# ------------------------------------------------------------------------------------------------ sampling
def part_sampling():
    rng = np.random.default_rng(SEED + 2)  # the team's seed and draw order, so the random designs are the same
    r = load_runs()
    r["key"] = cond_key(r)
    c = pd.read_parquet(DATA / "conditions.parquet")
    N = len(c)
    n_all = c.runs.to_numpy()
    lat = pd.read_csv(DATA / "lattice_edges.csv")[["i", "j"]].to_numpy()
    levels = {f: sorted(c[f].astype(str).unique()) for f in FACTORS}
    Xc, _ = design_matrix(c, levels)
    pos = {k: i for i, k in enumerate(c.key)}
    rpos = r.key.map(pos).to_numpy()
    q2 = pd.read_csv(DATA / "q2_sampling.csv")
    out = []
    for split in range(SPLITS):
        tr = split_of(r.run_id, split)
        rt, rs = r[tr], r[~tr]
        gt, gs = rt.groupby("key"), rs.groupby("key")
        n_tr = gt.size().reindex(c.key).fillna(0).to_numpy()
        h_tr = gt.hacked.sum().reindex(c.key).fillna(0).to_numpy()
        n_te = gs.size().reindex(c.key).fillna(0).to_numpy()
        h_te = gs.hacked.sum().reindex(c.key).fillna(0).to_numpy()
        cand = np.flatnonzero(n_tr > 0)
        for gname, E in {"lattice": lat, "knn": knn_edges(c, rt)}.items():
            lam_p, U_p, _ = Q2.modes(E, N)
            lam_c, U_c, m_c = Q2.modes(E, N, n_all)
            for b in Q2.BUDGETS:
                designs = {
                    "greedy_sheaf": greedy(U_c[:, :b], np.diag(m_c), np.ones(N, int), cand, budget=b),
                    "greedy_gsp": greedy(U_p[:, :b], np.eye(N), np.ones(N, int), cand, budget=b),
                    "random": list(rng.choice(cand, size=b, replace=False))}
                chosen_any = np.unique(np.concatenate([np.array(v, int) for v in designs.values()]))
                common = np.setdiff1d(np.flatnonzero(n_te > 0), chosen_any)
                for dname, S in designs.items():
                    S = np.array(S, int)
                    xS = h_tr[S] / n_tr[S]
                    wS = n_tr[S]
                    preds = {}
                    K = loo_band(U_p, S, xS, np.ones(len(S)), Q2.band_options(len(S)))
                    preds["gsp"] = recover(U_p[:, :K], S, xS)
                    K = loo_band(U_c, S, xS, wS, Q2.band_options(len(S)))
                    preds["sheaf_count"] = recover(U_c[:, :K], S, xS, wS)
                    sel = np.isin(rpos, S) & tr
                    Xr, _ = design_matrix(r[sel], levels)
                    mu = logistic_predict(Xc, logistic_fit(Xr, r.hacked[sel].to_numpy().astype(float)))
                    K = loo_band(U_c, S, xS - mu[S], wS, Q2.band_options(len(S)))
                    preds["sheaf_main"] = mu + recover(U_c[:, :K], S, xS - mu[S], wS)
                    preds["logistic"] = mu
                    preds["mean"] = np.full(N, h_tr[S].sum() / n_tr[S].sum())
                    own = np.setdiff1d(np.flatnonzero(n_te > 0), S)
                    for rname, p in preds.items():
                        row = {"split": split, "graph": gname, "budget": b, "design": dname, "recovery": rname}
                        for tag, T in (("own", own), ("common", common)):
                            pp = np.clip(p[T], 0, 1)
                            row[f"brier_{tag}"] = float(np.sum(h_te[T] * (1 - pp) ** 2 + (n_te[T] - h_te[T]) * pp ** 2)
                                                        / n_te[T].sum())
                            row[f"test_runs_{tag}"] = int(n_te[T].sum())
                        ref = q2[(q2.split == split) & (q2.graph == gname) & (q2.budget == b) & (q2.design == dname)
                                 & (q2.recovery == rname)].brier
                        row["team_brier"] = float(ref.iloc[0])
                        out.append(row)
                print(split, gname, flush=True)
    d = pd.DataFrame(out)
    d.to_csv(DATA / "check_sampling_common.csv", index=False)
    print("max |own - team| =", float((d.brier_own - d.team_brier).abs().max()))
    t = d.groupby(["graph", "budget", "design", "recovery"]).brier_common.mean().unstack("design")
    print(t.round(3).to_string())


# ------------------------------------------------------------------------------------------------ randnull
def part_randnull():
    """The team's sampling null is one random design per split (5 draws). Here: 200 random designs per split
    (0 and 1) and budget (20, 80, 320), every design scored on every test run of every condition (chosen ones
    included: their prediction is the recovered value), so every design meets the same test runs."""
    rng = np.random.default_rng(SEED + 505)
    r = load_runs()
    r["key"] = cond_key(r)
    c = pd.read_parquet(DATA / "conditions.parquet")
    N = len(c)
    n_all = c.runs.to_numpy()
    lat = pd.read_csv(DATA / "lattice_edges.csv")[["i", "j"]].to_numpy()
    levels = {f: sorted(c[f].astype(str).unique()) for f in FACTORS}
    Xc, _ = design_matrix(c, levels)
    rpos = r.key.map({k: i for i, k in enumerate(c.key)}).to_numpy()
    out = []
    for split in (0, 1):
        tr = split_of(r.run_id, split)
        rt, rs = r[tr], r[~tr]
        gt, gs = rt.groupby("key"), rs.groupby("key")
        n_tr = gt.size().reindex(c.key).fillna(0).to_numpy()
        h_tr = gt.hacked.sum().reindex(c.key).fillna(0).to_numpy()
        n_te = gs.size().reindex(c.key).fillna(0).to_numpy()
        h_te = gs.hacked.sum().reindex(c.key).fillna(0).to_numpy()
        T = np.flatnonzero(n_te > 0)
        cand = np.flatnonzero(n_tr > 0)
        graphs = {"lattice": lat, "knn": knn_edges(c, rt)}
        U = {g: Q2.modes(E, N, n_all) for g, E in graphs.items()}

        def score(S):
            S = np.array(S, int)
            xS, wS = h_tr[S] / n_tr[S], n_tr[S]
            sel = np.isin(rpos, S) & tr
            Xr, _ = design_matrix(r[sel], levels)
            preds = {"logistic": logistic_predict(Xc, logistic_fit(Xr, r.hacked[sel].to_numpy().astype(float)))}
            for g, (_, Uc, _) in U.items():
                K = loo_band(Uc, S, xS, wS, Q2.band_options(len(S)))
                preds[f"ladder sheaf recovery, {g}"] = recover(Uc[:, :K], S, xS, wS)
            res = {}
            for k, p in preds.items():
                pp = np.clip(p[T], 0, 1)
                res[k] = float(np.sum(h_te[T] * (1 - pp) ** 2 + (n_te[T] - h_te[T]) * pp ** 2) / n_te[T].sum())
            return res

        for b in (20, 80, 320):
            alg = {g: score(greedy(U[g][1][:, :b], np.diag(U[g][2]), np.ones(N, int), cand, budget=b))
                   for g in graphs}
            rand = [score(rng.choice(cand, size=b, replace=False)) for _ in range(DRAWS)]
            for g in graphs:
                for rec in ("logistic", f"ladder sheaf recovery, {g}"):
                    v = np.array([x[rec] for x in rand])
                    o = alg[g][rec]
                    out.append({"split": split, "graph": g, "budget": b, "recovery": rec.split(",")[0],
                                "algorithm1_brier": o, "random_median": float(np.median(v)),
                                "random_q05": float(np.quantile(v, 0.05)), "random_q95": float(np.quantile(v, 0.95)),
                                "share_random_better": float(np.mean(v < o)), "draws": DRAWS,
                                "test_runs": int(n_te[T].sum())})
                    print(out[-1], flush=True)
    pd.DataFrame(out).to_csv(DATA / "check_sampling_randnull.csv", index=False)


if __name__ == "__main__":
    {"resid": part_resid, "core": part_core, "logit": part_logit, "filter": part_filter,
     "sampling": part_sampling, "randnull": part_randnull}[sys.argv[1]]()
