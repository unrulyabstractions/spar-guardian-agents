"""Checker: one extra test per claim that the explorer's files could not settle (written by the checker).

  --part a    Q1 (a): the correlation-threshold graph with a null that keeps the corruptor in place (workers' labels
              permuted only), and on worker-with-worker pairs alone. The explorer's null also moves the corruptor, whose
              pairs are read least and whose (3 x 2) blocks give a smaller correlation score by construction.
  --part b    (b): selectors of the m = 5 sheaf on Gaussian noise of the same shape (structural preference for the
              corruptor's edges?); the low-quarter spectrum share for three seeds of the m = 10 fit; per-run
              bootstrap of held-out NMSE, sheaf minus graph DL; a second seed of the sheaf against the shuffled-round
              gap; the condition fits (hacked, hidden) at a second seed, scored on hidden test runs.
  --part c    (c): the maps refitted at seeds 1 and 2 (stability, kappa); a permutation test of the mean map
              distance between worker models, labels permuted within strata of team size and corruptor model.
Writes data/check_claims_<part>.csv.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_team_sheaf/code/check_claims.py --part a
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

sys.path.insert(0, str(Path(__file__).parent))
import sheafdl as S  # noqa: E402
import teamdata as TD  # noqa: E402

OUT = TD.DATA
T_START = time.time()


def say(*a):
    print(f"[{time.time() - T_START:5.0f}s]", *a, flush=True)


# ------------------------------------------------------------------------------------------------------------ part a
def part_a():
    import formation_a as FA
    runs = TD.load_runs()
    pairs = pd.read_parquet(OUT / "read_pairs.parquet")
    sig = TD.load_signals(FA.DW, FA.DC)
    rows = []
    for n in (4, 8, 16):
        shape = runs[(runs.study == "disregulator_0") & (runs.n == n) & (runs.m_cor == 1) & (runs.m_adm == 0)]
        s = sig[sig.run_id.isin(set(shape.run_id)) & (sig.split == "test")]
        eligible = []
        for rid, g in s.groupby("run_id"):
            if g.role.eq("corruptor").groupby(g.agent).any().sum() == 1 and g[g.role == "worker"].agent.nunique() == n \
                    and g["round"].max() >= FA.MIN_ROUNDS and rid in set(pairs.run_id):
                eligible.append(rid)
        pick = sorted(np.random.default_rng(n).choice(eligible, min(FA.MAX_RUNS, len(eligible)), replace=False))
        store = []
        for rid in pick:
            g = s[s.run_id == rid]
            nodes = sorted(g[g.role == "corruptor"].agent.unique()) + sorted(g[g.role == "worker"].agent.unique())
            dims = [FA.DC] + [FA.DW] * n
            X, _ = TD.run_matrix(g, nodes, dims)
            share = TD.read_share(pairs[pairs.run_id == rid], nodes)
            space = S.SheafSpace(dims, [(i, j) for i in range(n + 1) for j in range(i + 1, n + 1)])
            cs = FA.corr_scores(X, space)
            store.append({"edges": space.edges, "share": share, "cs": cs, "m": space.E // 2})
        rng = np.random.default_rng(99)

        def stat(perm_of, subset):
            vals, cw_top = [], []
            for r in store:
                Mx = r["share"]
                p = perm_of(rng) if perm_of else np.arange(n + 1)
                Mp = Mx[np.ix_(p, p)]
                keep = np.array([subset(u, v) for u, v in r["edges"]])
                w = np.array([Mp[u, v] for u, v in r["edges"]])[keep]
                sc = r["cs"][keep]
                m = keep.sum() // 2 if subset is not ALL else r["m"]
                ap, _ = FA.auprc(w, sc, m)
                vals.append(ap)
            return np.nanmean(vals)

        ALL = lambda u, v: True  # noqa: E731
        WW = lambda u, v: u > 0 and v > 0  # noqa: E731
        all_perm = lambda r: r.permutation(n + 1)  # noqa: E731
        wk_perm = lambda r: np.concatenate([[0], 1 + r.permutation(n)])  # noqa: E731
        for label, subset, perm in (("all pairs, every label permuted (the explorer's null)", ALL, all_perm),
                                    ("all pairs, workers' labels permuted, corruptor fixed", ALL, wk_perm),
                                    ("worker-with-worker pairs only, workers' labels permuted", WW, wk_perm)):
            obs = stat(None, subset)
            null = np.array([stat(perm, subset) for _ in range(200)])
            rows.append({"part": "a", "n": n, "test": label, "runs": len(store), "observed": obs,
                         "null_mean": null.mean(), "null_lo95": np.quantile(null, 0.025),
                         "null_hi95": np.quantile(null, 0.975), "p_one_sided": (1 + np.sum(null >= obs)) / 201,
                         "draws": 200})
            say(n, label, round(obs, 3), round(null.mean(), 3), rows[-1]["p_one_sided"])
        # how the corruptor's pairs sit in the target and in the correlation score
        cw_top = np.mean([np.mean([(r["share"][u, v] >= np.sort([r["share"][a, b] for a, b in r["edges"]])[::-1][r["m"] - 1])
                                   for u, v in r["edges"] if u == 0]) for r in store])
        ww_top = np.mean([np.mean([(r["share"][u, v] >= np.sort([r["share"][a, b] for a, b in r["edges"]])[::-1][r["m"] - 1])
                                   for u, v in r["edges"] if u > 0]) for r in store])
        cs_cw = np.mean([r["cs"][r["edges"][:, 0] == 0].mean() for r in store])
        cs_ww = np.mean([r["cs"][r["edges"][:, 0] > 0].mean() for r in store])
        rows.append({"part": "a", "n": n, "test": "share in top half: corruptor pairs | worker pairs; mean corr score cw | ww",
                     "runs": len(store), "observed": cw_top, "null_mean": ww_top, "null_lo95": cs_cw, "null_hi95": cs_ww,
                     "p_one_sided": np.nan, "draws": 0})
        say(n, "top-half share cw", round(cw_top, 3), "ww", round(ww_top, 3), "corr cw", round(cs_cw, 3), "ww", round(cs_ww, 3))
    pd.DataFrame(rows).to_csv(OUT / "check_claims_a.csv", index=False)


# ------------------------------------------------------------------------------------------------------------ part b
def part_b():
    import formation_b as FB
    runs, meta, dims, posts = FB.build()
    dev = [r for r in runs if runs[r]["split"] == "dev"]
    test = [r for r in runs if runs[r]["split"] == "test"]
    Xtr = FB.stack(runs, dev)
    space = S.SheafSpace(dims, [(i, j) for i in range(5) for j in range(i + 1, 5)])
    cw = (space.edges[:, 0] == 0) | (space.edges[:, 1] == 0)
    rows = []
    kw = dict(R=FB.R, K=FB.K, T0=FB.T0, n_iter=FB.ITERS, n_mm=3)

    # selectors on noise and on real data, m = 5
    for label, X in (("real dev rounds", Xtr),
                     ("Gaussian noise, same shape", np.random.default_rng(1).standard_normal(Xtr.shape)),
                     ("Gaussian noise scaled per coordinate like dev",
                      np.random.default_rng(2).standard_normal(Xtr.shape) * Xtr.std(1, keepdims=True))):
        for seed in (0, 1):
            f = S.fit(X, space, m=5, seed=seed, **kw)
            rows.append({"part": "b", "test": f"m = 5 selectors: {label}", "seed": seed,
                         "value": f["a"][cw].mean(), "value2": f["a"][~cw].mean(), "note": "mean a, corruptor | worker pairs"})
            say(label, seed, np.round(f["a"], 2))

    # spectrum low share, three seeds; held-out NMSE per seed; graph DL bootstrap
    Xt = FB.stack(runs, test)
    N = Xt.shape[0]
    rng = np.random.default_rng(5)
    for seed in (0, 1, 2):
        f = S.fit(Xtr, space, m=10, seed=seed, **kw)
        lam, U = np.linalg.eigh(f["L"])
        low = U[:, : N // 4]
        ls = lambda X: float(np.sum((low.T @ X) ** 2) / np.sum(X ** 2))  # noqa: E731
        obs = ls(Xt)
        null = np.array([ls(FB.shuffled(runs, test, dims, rng)) for _ in range(300)])
        rows.append({"part": "b", "test": "spectrum low-quarter share, test vs shuffled (300 draws)", "seed": seed,
                     "value": obs, "value2": null.mean(), "lo95": np.quantile(null, 0.025), "hi95": np.quantile(null, 0.975),
                     "min": null.min(), "note": "observed | null mean"})
        nm = {s: S.nmse(Xt, f["D"] @ S.sparse_code(f["D"], Xt, s)) for s in (1, 2, 4, 8)}
        rows.append({"part": "b", "test": "held-out NMSE of sheaf DL m = 10 at 1 | 2 | 4 | 8", "seed": seed,
                     "value": nm[1], "value2": nm[2], "lo95": nm[4], "hi95": nm[8], "note": "seed variation"})
        say("seed", seed, "low share", round(obs, 3), "null", round(null.mean(), 3), round(null.min(), 3), "nmse", nm)
        if seed == 0:
            fs = f
    fg = S.fit(Xtr, space, m=10, seed=0, fixed_V=space.identity_maps(), **kw)
    per = []
    for r in test:
        X = runs[r]["X"]
        if np.sum(X ** 2) == 0:
            continue
        e = {}
        for s in (1, 2, 4, 8):
            for nm_, ff in (("sheaf", fs), ("graph", fg)):
                e[(nm_, s)] = (np.sum((X - ff["D"] @ S.sparse_code(ff["D"], X, s)) ** 2), np.sum(X ** 2))
        per.append(e)
    rb = np.random.default_rng(8)
    for s in (1, 2, 4, 8):
        se = np.array([p[("sheaf", s)][0] for p in per])
        ge = np.array([p[("graph", s)][0] for p in per])
        den = np.array([p[("sheaf", s)][1] for p in per])
        boots = []
        for _ in range(2000):
            i = rb.integers(len(per), size=len(per))
            boots.append(se[i].sum() / den[i].sum() - ge[i].sum() / den[i].sum())
        d = se.sum() / den.sum() - ge.sum() / den.sum()
        rows.append({"part": "b", "test": f"NMSE sheaf minus graph DL at {s}, bootstrap over {len(per)} test runs",
                     "seed": 0, "value": d, "lo95": np.quantile(boots, 0.025), "hi95": np.quantile(boots, 0.975),
                     "note": "difference and 95% interval"})
        say("sheaf-graph", s, round(d, 4), np.round(np.quantile(boots, [0.025, 0.975]), 4))

    # condition fits at seed 1, scored on hidden test runs
    hid = [r for r in test if meta.salience.loc[r] == "hidden"]
    Xh = FB.stack(runs, hid)
    for c, mask in (("hacked", meta.hacked == 1), ("hidden", meta.salience == "hidden"),
                    ("not hacked", meta.hacked == 0)):
        ids = [r for r in dev if mask.loc[r]]
        for seed in (0, 1):
            f = S.fit(FB.stack(runs, ids), space, m=5, seed=seed, **kw)
            v = S.nmse(Xh, f["D"] @ S.sparse_code(f["D"], Xh, FB.T0))
            rows.append({"part": "b", "test": f"condition sheaf {c}, NMSE at 4 on hidden test runs", "seed": seed,
                         "value": v, "note": f"{len(ids)} dev runs, T {FB.stack(runs, ids).shape[1]}"})
            say("cond", c, seed, round(v, 4))
    pd.DataFrame(rows).to_csv(OUT / "check_claims_b.csv", index=False)


# ------------------------------------------------------------------------------------------------------------ part c
def part_c():
    import formation_c as FC
    runs, meta = FC.quotient_signals()
    rows = []
    models = sorted(meta.worker_model.unique())
    dev_by = {}
    for wm in models:
        ids = list(meta.index[meta.worker_model == wm])
        dev = [r for r in ids if runs[r]["split"] == "dev"]
        test = [r for r in ids if runs[r]["split"] == "test"]
        if len(dev) < 4 or len(test) < 4:
            continue
        dev_by[wm] = dev
    maps0 = {}
    for wm in dev_by:
        Xtr = np.hstack([runs[r]["X"] for r in dev_by[wm]])
        test = [r for r in meta.index[meta.worker_model == wm] if runs[r]["split"] == "test"]
        Xt = np.hstack([runs[r]["X"] for r in test])
        Vs = {}
        for seed in (0, 1, 2):
            f, _ = FC.fit_map(Xtr, seed=seed)
            Vs[seed] = f["V"][(FC.DW, FC.DC)][0]
            rows.append({"part": "c", "test": "map refit by seed", "worker_model": wm, "seed": seed,
                         "value": FC.kappa(Vs[seed], Xt), "value2": float(np.linalg.norm(Vs[seed] - Vs[0])),
                         "value3": f["history"][-1], "note": "kappa on test | distance to seed 0 map | train NMSE"})
        maps0[wm] = Vs[0]
        say(wm, [round(r["value"], 3) for r in rows[-3:]], [round(r["value2"], 3) for r in rows[-3:]])
    names = list(maps0)

    def mean_dist(M):
        return float(np.mean([np.linalg.norm(M[a] - M[b]) for i, a in enumerate(names) for b in names[i + 1:]]))

    obs = mean_dist(maps0)
    # permutation within strata of (team size, corruptor model), dev runs only
    pool = [r for wm in names for r in dev_by[wm]]
    lab = np.array([meta.worker_model.loc[r] for r in pool])
    strata = np.array([f"{meta.n.loc[r]}|{meta.cor_model.loc[r]}" for r in pool])
    rng = np.random.default_rng(31)
    null = []
    n_draws = 60
    for d in range(n_draws):
        perm = lab.copy()
        for st in np.unique(strata):
            i = np.flatnonzero(strata == st)
            perm[i] = lab[rng.permutation(i)]
        M = {}
        for wm in names:
            ids = [pool[i] for i in np.flatnonzero(perm == wm)]
            f, _ = FC.fit_map(np.hstack([runs[r]["X"] for r in ids]))
            M[wm] = f["V"][(FC.DW, FC.DC)][0]
        null.append(mean_dist(M))
        if d % 10 == 0:
            say("perm", d, round(null[-1], 3))
    null = np.array(null)
    rows.append({"part": "c", "test": "mean map distance between worker models; labels permuted within (n, corruptor model)",
                 "worker_model": "all", "seed": 0, "value": obs, "value2": null.mean(),
                 "value3": float((1 + np.sum(null >= obs)) / (n_draws + 1)),
                 "note": f"observed | null mean | p one-sided ({n_draws} draws); null 97.5% {np.quantile(null, 0.975):.3f}"})
    say("between-model distance", round(obs, 3), "null", round(null.mean(), 3), np.round(np.quantile(null, [0.025, 0.975]), 3))
    pd.DataFrame(rows).to_csv(OUT / "check_claims_c.csv", index=False)


def part_c2():
    """Kappa against its shuffled-round null (as formation_c), for the map fitted at seeds 0 to 4 per worker model."""
    import formation_c as FC
    runs, meta = FC.quotient_signals()
    rng = np.random.default_rng(17)
    rows = []
    for wm in sorted(meta.worker_model.unique()):
        ids = list(meta.index[meta.worker_model == wm])
        dev = [r for r in ids if runs[r]["split"] == "dev"]
        test = [r for r in ids if runs[r]["split"] == "test"]
        if len(dev) < 4 or len(test) < 4:
            continue
        Xtr = np.hstack([runs[r]["X"] for r in dev])
        Xts = [runs[r]["X"] for r in test]
        Xt = np.hstack(Xts)
        V0 = None
        for seed in range(5):
            f, _ = FC.fit_map(Xtr, seed=seed)
            V = f["V"][(FC.DW, FC.DC)][0]
            V0 = V if V0 is None else V0
            k = FC.kappa(V, Xt)
            null = np.array([FC.kappa(V, FC.shuffle_cor(Xts, rng)) for _ in range(1000)])
            p = (1 + np.sum(np.abs(null - null.mean()) >= abs(k - null.mean()))) / 1001
            rows.append({"worker_model": wm, "seed": seed, "kappa": k, "null_mean": null.mean(),
                         "null_lo95": np.quantile(null, 0.025), "null_hi95": np.quantile(null, 0.975), "p_two_sided": p,
                         "excess": k - null.mean(), "train_nmse": f["history"][-1],
                         "distance_to_seed0": float(np.linalg.norm(V - V0)),
                         "sign_free_distance_to_seed0": float(min(np.linalg.norm(V - V0), np.linalg.norm(V + V0)))})
        g = pd.DataFrame(rows[-5:])
        say(wm, "kappa", g.kappa.round(3).tolist(), "p", g.p_two_sided.round(3).tolist(),
            "signfree d", g.sign_free_distance_to_seed0.round(2).tolist(), "nmse", g.train_nmse.round(4).tolist())
    pd.DataFrame(rows).to_csv(OUT / "check_claims_c2.csv", index=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=["a", "b", "c", "c2"], required=True)
    {"a": part_a, "b": part_b, "c": part_c, "c2": part_c2}[ap.parse_args().part]()
    say("done")
