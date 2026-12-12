"""Checker's extra tests of the team's claims. Writes data/check_claims.csv.

A. Degree: the Rayleigh quotient TV(y)/||y||^2 moves when a label sits on high- or low-degree nodes. We repeat Q1 with
   the degree-normalised quotient TV(y) / sum_i d_i (y_i - ybar_d)^2 (ybar_d the degree-weighted mean), same nulls.
B. Self-ties in the rewired null: s05 rewires a tie's far end to any node of that run and round, the reader itself
   included, and drops the resulting self-tie (zero variation). We redraw the far end among the other nodes only.
C. A wider connection band for Q2: eigenpairs up to 1,600, the bandwidth chosen by the same inner folds.
D. Run-bootstrap intervals of the conditions-and-round logistic against the embedding methods (q2_predictions).
E. Leakage: folds hold whole runs; the label directions were fit on runs outside the subsample.
F. Global sections: holonomy of the Procrustes maps around triangles of the prediction graph against frame overlap.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
import scipy.linalg as la
from scipy import stats

import common as C
from s05_q1_smoothness import rewire_candidates
from s07_q2_predict import Band

DRAWS = 200
OUT = []


def put(test, item, **kw):
    OUT.append({"test": test, "item": item, **kw})
    print(test, item, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in kw.items()}, flush=True)


def norm_rq(Y, ei, ej, w, deg):
    Y = Y if Y.ndim == 2 else Y[:, None]
    ybar = (deg[:, None] * Y).sum(0) / deg.sum()
    Yc = Y - ybar
    tv = (w[:, None] * (Y[ei] - Y[ej]) ** 2).sum(0)
    return tv / (deg[:, None] * Yc ** 2).sum(0)


def subgraph(table, efile, variant, worker_only):
    e = pd.read_parquet(C.DATA / f"edges_{efile}.parquet")
    keep = (e.kind == variant).to_numpy().copy() if ("kind" in e and variant != "all") else np.ones(len(e), bool)
    okn = ((table.role == "worker") & table.cheated.notna()).to_numpy() if worker_only else np.ones(len(table), bool)
    ei, ej = e.i.to_numpy(), e.j.to_numpy()
    keep &= okn[ei] & okn[ej]
    ei, ej, w = ei[keep], ej[keep], e.w.to_numpy(float)[keep]
    used = np.unique(np.r_[ei, ej])
    loc = -np.ones(len(table), int)
    loc[used] = np.arange(len(used))
    return used, loc[ei], loc[ej], w


def test_degree(nodes, posts):
    specs = [("knn workers", nodes, "knn_workers", "all", "cheated", True),
             ("knn all roles", nodes, "knn_all", "all", "is_corruptor", False),
             ("read ties", nodes, "paths", "read", "cheated", True),
             ("replies", posts, "reply", "all", "endorses", False)]
    for gname, table, efile, variant, sig, wo in specs:
        used, li, lj, w = subgraph(table, efile, variant, wo)
        sub = table.iloc[used]
        y = sub[sig].to_numpy(float)
        deg = np.bincount(np.r_[li, lj], weights=np.r_[w, w], minlength=len(used))
        rnd = sub["round"].fillna(-1).astype(int).astype(str).to_numpy()
        groups = {"within run": sub.run_id.to_numpy(), "within condition": sub.cond.to_numpy(),
                  "within run and round": (sub.run_id.to_numpy().astype(str) + "|" + rnd)}
        r_deg = stats.pointbiserialr(y, deg) if len(np.unique(y)) == 2 else stats.pearsonr(y, deg)
        put("A degree", f"{gname}: {sig}", statistic="corr(label, degree)", observed=float(r_deg[0]),
            nodes=len(used), runs=sub.run_id.nunique())
        obs = float(norm_rq(y, li, lj, w, deg)[0])
        for k, (gn, g) in enumerate(groups.items()):
            Y = C.permute_within(g, y, DRAWS, np.random.default_rng(5000 + k))
            v = norm_rq(Y, li, lj, w, deg)
            put("A degree", f"{gname}: {sig}", statistic="degree-normalised TV ratio", null=gn, observed=obs,
                null_mean=float(v.mean()), ratio=float(obs / v.mean()),
                p_below=float((1 + np.sum(v <= obs)) / (DRAWS + 1)), p_above=float((1 + np.sum(v >= obs)) / (DRAWS + 1)),
                nodes=len(used), runs=sub.run_id.nunique())


def rewired_null(li, lj, w, codes, y, gen, exclude_self):
    k, pi, pj, off, cnt = rewire_candidates(li, lj, np.ones(len(li), bool), codes)
    vals = []
    for _ in range(DRAWS):
        pick = off + np.floor(gen.random(len(k)) * cnt).astype(int)
        if exclude_self:
            for _ in range(60):
                bad = pj[pick] == li[k]
                if not bad.any():
                    break
                pick[bad] = off[bad] + np.floor(gen.random(bad.sum()) * cnt[bad]).astype(int)
        lj2 = lj.copy()
        lj2[k] = pj[pick]
        keep = lj2 != li
        vals.append(C.rayleigh_scalar(y, li[keep], lj2[keep], w[keep]))
    return np.array(vals)


def test_rewire(nodes, posts):
    for gname, table, efile, variant, sig, wo in (("read ties", nodes, "paths", "read", "cheated", True),
                                                  ("replies", posts, "reply", "all", "endorses", False),
                                                  ("replies", posts, "reply", "all", "author_cheated_f", False)):
        used, li, lj, w = subgraph(table, efile, variant, wo)
        sub = table.iloc[used]
        y = sub[sig].to_numpy(float)
        rnd = sub["round"].fillna(-1).astype(int).astype(str).to_numpy()
        codes = pd.factorize(sub.run_id.to_numpy().astype(str) + "|" + rnd)[0]
        same = float(np.mean(codes[li] == codes[lj]))
        obs = C.rayleigh_scalar(y, li, lj, w)
        for excl in (False, True):
            v = rewired_null(li, lj, w, codes, y, np.random.default_rng(6000), excl)
            put("B rewired", f"{gname}: {sig}", statistic="graph TV ratio", null="rewired, reader excluded" if excl
                else "rewired as in s05", observed=obs, null_mean=float(v.mean()), ratio=float(obs / v.mean()),
                p_above=float((1 + np.sum(v >= obs)) / (DRAWS + 1)), share_ties_same_run_round=same,
                nodes=len(used), runs=sub.run_id.nunique())


def test_wide_band():
    t0 = time.time()
    sub = pd.read_parquet(C.DATA / "q23_nodes.parquet")
    e = pd.read_parquet(C.DATA / "q23_edges.parquet")
    mp = np.load(C.DATA / "q23_maps.npz")
    n, c = len(sub), C.C_STALK
    ei, ej, w = e.i.to_numpy(), e.j.to_numpy(), e.w.to_numpy(float)
    Fi, Fj = C.connection_restrictions(mp["O"])
    Lc = C.sheaf_laplacian(n, c, ei, ej, w, Fi, Fj).toarray()
    vals, vecs = la.eigh(Lc, subset_by_index=[0, 1599], driver="evr")
    del Lc
    print("eigh", f"{time.time() - t0:.0f}s", flush=True)
    band = Band("connection", vals, vecs, mp["a_hat"])
    y = sub.cheated.to_numpy(float)
    runs, fold = sub.run_id.to_numpy(), sub.fold.to_numpy()
    grid = [50, 100, 200, 400, 640, 960, 1280, 1600]
    curve = {b: np.full(n, np.nan) for b in grid}
    pred, chosen = np.full(n, np.nan), []
    for f in range(5):
        T, H = np.flatnonzero(fold != f), np.flatnonzero(fold == f)
        for b in grid:
            curve[b][H] = band.predict(T, y[T], b)[H, 0]
        inner = C.run_folds(runs[T], k=4, offset=20 + f)
        best, best_auc = grid[0], -1.0
        for b in grid:
            p = np.empty(len(T))
            for g in range(4):
                tr, te = T[inner != g], T[inner == g]
                p[inner == g] = band.predict(tr, y[tr], b)[te, 0]
            a = C.auc(y[T], p)
            if a > best_auc:
                best, best_auc = b, a
        chosen.append(band.width(best))
        pred[H] = band.predict(T, y[T], best)[H, 0]
        print("fold", f, best, f"{time.time() - t0:.0f}s", flush=True)
    for b in grid:
        put("C wide band", "connection band curve", bandwidth=band.width(b), auc=C.auc(y, curve[b]), nodes=n,
            runs=len(np.unique(runs)))
    put("C wide band", "connection band, b chosen by inner folds from a grid up to 1600", auc=C.auc(y, pred),
        chosen="|".join(map(str, chosen)), nodes=n, runs=len(np.unique(runs)))


def test_bootstrap():
    q = pd.read_parquet(C.DATA / "q2_predictions.parquet")
    y = q.cheated.to_numpy(float)
    runs = q.run_id.to_numpy()
    uniq = np.unique(runs)
    at = {r: np.flatnonzero(runs == r) for r in uniq}
    gen = np.random.default_rng(7000)
    boot = [np.concatenate([at[r] for r in gen.choice(uniq, size=len(uniq))]) for _ in range(1000)]
    ref = q["logistic on conditions"].to_numpy()
    for m in ["logistic on principal components", "band: graph", "harmonic smoothing", "one-hop smoothing",
              "band: connection", "band: representation"]:
        p = q[m].to_numpy()
        d = np.array([C.auc(y[ix], ref[ix]) - C.auc(y[ix], p[ix]) for ix in boot])
        put("D bootstrap", f"conditions minus {m}", observed=C.auc(y, ref) - C.auc(y, p),
            lo=float(np.percentile(d, 2.5)), hi=float(np.percentile(d, 97.5)), draws=1000, runs=len(uniq))
    r = q["round"].to_numpy(float)
    put("D bootstrap", "AUC of the round alone", observed=C.auc(y, r), runs=len(uniq))
    folds = q.groupby("run_id").fold.nunique()
    put("E leakage", "runs split across folds", observed=int((folds > 1).sum()), runs=len(folds))
    smp = pd.read_csv(C.DATA / "runs_sample.csv")
    outside = set(np.load(C.DATA / "directions.npz")["outside_runs"])
    put("E leakage", "sample runs among the runs that fit the label directions",
        observed=len(outside & set(smp.run_id[smp.in_sample])), runs=int(smp.in_sample.sum()))


def test_holonomy():
    e = pd.read_parquet(C.DATA / "q23_edges.parquet")
    mp = np.load(C.DATA / "q23_maps.npz")
    O, S = mp["O"], mp["S"]
    key = {(i, j): k for k, (i, j) in enumerate(zip(e.i, e.j))}
    nbr = {}
    for i, j in zip(e.i, e.j):
        nbr.setdefault(i, set()).add(j)
        nbr.setdefault(j, set()).add(i)

    def T(a, b):           # transport from b's stalk to a's: x_a = O_ab x_b on a consistent section
        return O[key[(a, b)]] if a < b else O[key[(b, a)]].T

    hol, ov = [], []
    for i, j in key:
        for k in nbr[i] & nbr[j]:
            if k > j:
                H = T(i, j) @ T(j, k) @ T(k, i)
                hol.append(np.linalg.norm(H - np.eye(H.shape[0])))
                ov.append(min(S[key[(i, j)]].mean(), S[key[(j, k)]].mean(), S[key[(i, k)]].mean()))
    hol, ov = np.array(hol), np.array(ov)
    rho = stats.spearmanr(ov, hol)
    q = np.quantile(ov, [0.25, 0.75])
    put("F holonomy", "triangles of the prediction graph", observed=float(np.median(hol)), triangles=len(hol),
        spearman_overlap_holonomy=float(rho[0]), p=float(rho[1]),
        median_holonomy_low_overlap=float(np.median(hol[ov <= q[0]])),
        median_holonomy_high_overlap=float(np.median(hol[ov >= q[1]])),
        holonomy_random_O4=float(np.median([np.linalg.norm(np.linalg.qr(np.random.default_rng(s).standard_normal(
            (4, 4)))[0] - np.eye(4)) for s in range(500)])))


def main() -> None:
    nodes = pd.read_parquet(C.DATA / "agent_round_nodes.parquet")
    posts = pd.read_parquet(C.DATA / "post_nodes.parquet")
    nodes["cond"] = nodes.worker_model + "|" + nodes.system_prompt + "|" + nodes.role_mix
    posts["cond"] = posts.worker_model + "|" + posts.system_prompt + "|" + posts.role_mix
    nodes["is_corruptor"] = (nodes.role == "corruptor").astype(float)
    posts["endorses"] = posts.endorses_exploit.astype(float)
    posts["author_cheated_f"] = posts.author_cheated.astype(float)
    put("G labels", "agent-rounds of role 'other' (influencers of mixed runs and runs with no role)",
        observed=int((nodes.role == "other").sum()), runs=int(nodes[nodes.role == "other"].run_id.nunique()),
        mixed_runs=int(nodes[nodes.role_mix == "mixed"].run_id.nunique()))
    test_bootstrap()
    test_holonomy()
    test_degree(nodes, posts)
    test_rewire(nodes, posts)
    test_wide_band()
    pd.DataFrame(OUT).to_csv(C.DATA / "check_claims.csv", index=False)


if __name__ == "__main__":
    main()
