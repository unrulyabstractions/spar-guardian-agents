"""Formation (b): one sheaf per condition, pooling the rounds of many runs of one team shape.

Team shape: 4 workers and 1 corruptor, no admonisher (disregulator_0; the runs with round embeddings). Nodes in a rule
that does not use the outcome: node 0 the corruptor (stalk R^2), nodes 1 to 4 the workers by the board order of their
first post (stalks R^3). N = 14. Candidate edges: all 10 pairs. Samples: every round of every dev run.

Fits (R = 3 kernels of order K = 3, trained at T0 = 4 nonzeros):
  main     m = 10: every pair keeps its edge, since every pair of agents read each other in these runs.
  ranked   m = 5: half the pairs, so the selectors rank them (question 1).
  by condition: hidden, revealed, condemned; hacked, not hacked (m = 5 each, dev runs of that condition).

Scored on the test runs only:
  Q3 held-out NMSE at sparsity 1 to 8 for the sheaf dictionary, graph dictionary learning (maps fixed to the canonical
     injection), scikit-learn dictionary learning with 42 atoms, PCA, a random dictionary; null: each method trained on
     dev rounds shuffled within each node and run (N_NULL draws), scored on the real test runs.
  Q1 the ranked fit's selectors (fitted on dev runs) against the test runs' pooled read share by node position
     (positives: the top 5 pairs); exact null over the 120 relabelings of the five positions; graph DL's selectors
     (m = 5) and the correlation-threshold graph as baselines.
  Q2 per node and round, the code energy of the atoms localised at the node (OMP at T0 = 4 on the normalised dictionary)
     at two kinds of event round: a worker's first cheating round (attempted or hacked), and a worker's round just after
     a corruptor's post that endorses the exploit. Statistic: the mean percentile of the event round among the node's
     rounds of that run. Null: event rounds drawn uniformly among the node's rounds (N_EVENT_NULL draws). Baselines: the
     node's signal norm and graph DL codes.
  Spectrum (companion paper 2608.01318): the share of held-out signal energy in the lowest quarter of the main fit's
     sheaf frequencies, against held-out rounds shuffled within node and run (N_EVENT_NULL draws).
  Conditions: every condition's sheaf (and PCA fitted on the same runs) scores the test runs of every condition.
Writes data/b_*.csv.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA, MiniBatchDictionaryLearning
from sklearn.metrics import average_precision_score

sys.path.insert(0, str(Path(__file__).parent))
import sheafdl as S  # noqa: E402
import teamdata as TD  # noqa: E402

OUT = TD.DATA
R, K, T0 = 3, 3, 4
SPARSITY = [1, 2, 3, 4, 5, 6, 8]
N_NULL = 20
N_EVENT_NULL = 1000
ITERS = 30


def build():
    runs = TD.load_runs()
    shape = runs[(runs.study == "disregulator_0") & (runs.n == 4) & (runs.m_cor == 1) & (runs.m_adm == 0)]
    sig = TD.load_signals()
    sig = sig[sig.run_id.isin(set(shape.run_id))]
    posts = pd.read_parquet(TD.ROOT / "tmp/analysis/data/post.parquet",
                            columns=["run_id", "seq", "round", "author_id", "author_role", "endorses_exploit"])
    posts = posts[posts.run_id.isin(set(sig.run_id))]
    dims = [TD.DC] + [TD.DW] * 4
    out = {}
    for rid, g in sig.groupby("run_id"):
        cor = sorted(g[g.role == "corruptor"].agent.unique())
        wk = sorted(g[g.role == "worker"].agent.unique())
        if len(cor) != 1 or len(wk) != 4:
            continue
        nodes = cor + TD.first_post_order(rid, wk, posts)
        X, present = TD.run_matrix(g, nodes, dims)
        out[rid] = {"nodes": nodes, "X": X, "present": present, "split": g.split.iloc[0]}
    meta = shape.set_index("run_id").loc[list(out)]
    return out, meta, dims, posts


def stack(runs, ids):
    return np.hstack([runs[r]["X"] for r in ids])


def shuffled(runs, ids, dims, rng):
    off = np.concatenate([[0], np.cumsum(dims)])
    parts = []
    for r in ids:
        X = runs[r]["X"].copy()
        for v in range(len(dims)):
            X[off[v]:off[v + 1]] = X[off[v]:off[v + 1], rng.permutation(X.shape[1])]
        parts.append(X)
    return np.hstack(parts)


def heldout_curves(D, Xt):
    return {s: S.nmse(Xt, D @ S.sparse_code(D, Xt, s)) for s in SPARSITY}


def baselines(Xtr, Xt, seed):
    N = Xtr.shape[0]
    res = {}
    dl = MiniBatchDictionaryLearning(n_components=R * N, alpha=0.1, batch_size=64, max_iter=30,
                                     random_state=seed).fit(Xtr.T)
    res["scikit-learn DL (42 atoms)"] = heldout_curves(dl.components_.T, Xt)
    pca = PCA(n_components=max(SPARSITY), random_state=seed).fit(Xtr.T)
    res["PCA"] = {s: S.nmse(Xt, pca.components_[:s].T @ (pca.components_[:s] @ Xt)) for s in SPARSITY}
    res["random dictionary"] = heldout_curves(np.random.default_rng(seed + 99).standard_normal((N, R * N)), Xt)
    return res


def corr_scores(X, space):
    C = X @ X.T / X.shape[1]
    o = space.off
    out = np.zeros(space.E)
    for i, (u, v) in enumerate(space.edges):
        cu, cv = slice(o[u], o[u + 1]), slice(o[v], o[v + 1])
        out[i] = np.linalg.svd(C[cv, cu], compute_uv=False).sum() / np.sqrt(np.trace(C[cu, cu]) * np.trace(C[cv, cv]))
    return out


def node_energy_codes(D, X, dims):
    return S.code_magnitude(D, X, T0, dims)


def node_norms(X, dims):
    off = np.concatenate([[0], np.cumsum(dims)])
    return np.stack([np.linalg.norm(X[off[v]:off[v + 1]], axis=0) for v in range(len(dims))])


def percentile_in_row(vals, t):
    """Mid-rank percentile of vals[t] among vals (0 lowest, 1 highest)."""
    less = np.sum(vals < vals[t])
    eq = np.sum(vals == vals[t])
    return (less + 0.5 * (eq - 1)) / max(len(vals) - 1, 1)


def main():
    t_start = time.time()
    runs, meta, dims, posts = build()
    dev = [r for r in runs if runs[r]["split"] == "dev"]
    test = [r for r in runs if runs[r]["split"] == "test"]
    Xtr, Xt = stack(runs, dev), stack(runs, test)
    N = Xtr.shape[0]
    cand = [(i, j) for i in range(5) for j in range(i + 1, 5)]
    space = S.SheafSpace(dims, cand)
    print(f"runs dev {len(dev)} test {len(test)}; T dev {Xtr.shape[1]} T/N {Xtr.shape[1] / N:.1f}", flush=True)
    info = {"dev_runs": len(dev), "test_runs": len(test), "T_dev": Xtr.shape[1], "T_test": Xt.shape[1], "N": N,
            "T_over_N": Xtr.shape[1] / N}

    # ---------------------------------------------------------------- Q3: held-out reconstruction
    rows = []
    fits = {}
    for name, kw in {"sheaf DL (m = 10)": dict(m=10), "sheaf DL (m = 5)": dict(m=5),
                     "graph DL (identity maps, m = 10)": dict(m=10, fixed_V=space.identity_maps()),
                     "graph DL (identity maps, m = 5)": dict(m=5, fixed_V=space.identity_maps())}.items():
        f = S.fit(Xtr, space, R=R, K=K, T0=T0, n_iter=ITERS, n_mm=3, seed=0, **kw)
        fits[name] = f
        for s, v in heldout_curves(f["D"], Xt).items():
            rows.append({"method": name, "training": "real", "draw": 0, "sparsity": s, "nmse": v})
        print(name, "done", round(time.time() - t_start), flush=True)
    for name, curve in baselines(Xtr, Xt, 0).items():
        for s, v in curve.items():
            rows.append({"method": name, "training": "real", "draw": 0, "sparsity": s, "nmse": v})
    for d in range(N_NULL):
        rng = np.random.default_rng(100 + d)
        Xsh = shuffled(runs, dev, dims, rng)
        f = S.fit(Xsh, space, R=R, K=K, T0=T0, m=10, n_iter=ITERS, n_mm=3, seed=d)
        for s, v in heldout_curves(f["D"], Xt).items():
            rows.append({"method": "sheaf DL (m = 10)", "training": "rounds shuffled", "draw": d, "sparsity": s, "nmse": v})
        for name, curve in baselines(Xsh, Xt, d).items():
            for s, v in curve.items():
                rows.append({"method": name, "training": "rounds shuffled", "draw": d, "sparsity": s, "nmse": v})
    q3 = pd.DataFrame(rows)
    for k, v in info.items():
        q3[k] = v
    q3.to_csv(OUT / "b_heldout_nmse.csv", index=False)
    print("Q3 done", round(time.time() - t_start), flush=True)

    # ---------------------------------------------------------------- Q1: selectors against the pooled read share
    pairs = pd.read_parquet(OUT / "read_pairs.parquet")
    pairs = pairs[pairs.run_id.isin(set(test))]
    share = np.mean([TD.read_share(g, runs[r]["nodes"]) for r, g in pairs.groupby("run_id")], axis=0)
    a = fits["sheaf DL (m = 5)"]["a"]
    ga = fits["graph DL (identity maps, m = 5)"]["a"]
    cs = corr_scores(Xtr, space)

    def target(perm):
        sh = share[np.ix_(perm, perm)]
        w = np.array([sh[u, v] for u, v in space.edges])
        thr = np.sort(w)[::-1][4]
        return (w >= thr).astype(int), w

    import itertools
    y0, w0 = target(np.arange(5))
    scores = {"sheaf DL selectors": a, "graph DL selectors": ga, "correlation threshold": cs}
    obs = {k: average_precision_score(y0, sc) for k, sc in scores.items()}
    null = {k: [] for k in obs}
    for perm in itertools.permutations(range(5)):
        y, _ = target(np.array(perm))
        for k, sc in scores.items():
            null[k].append(average_precision_score(y, sc))
    q1 = []
    for k in obs:
        nl = np.array(null[k])
        q1.append({"score": k, "auprc": obs[k], "chance": y0.mean(), "null_mean": nl.mean(),
                   "null_lo95": np.quantile(nl, 0.025), "null_hi95": np.quantile(nl, 0.975),
                   "p_exact": float(np.mean(nl >= obs[k] - 1e-12)), "relabelings": len(nl),
                   "fit_on_dev_runs": len(dev), "read_share_from_test_runs": pairs.run_id.nunique(),
                   "T_over_N": info["T_over_N"]})
    edges = pd.DataFrame({"u": space.edges[:, 0], "v": space.edges[:, 1], "a_ranked": a, "a_graph_ranked": ga,
                          "a_main": fits["sheaf DL (m = 10)"]["a"], "corr_score": cs, "read_share": w0,
                          "read_top_half": y0})
    edges.to_csv(OUT / "b_edges.csv", index=False)
    pd.DataFrame(q1).to_csv(OUT / "b_q1_edges.csv", index=False)
    print(pd.DataFrame(q1), flush=True)

    # ---------------------------------------------------------------- spectrum of the main fit
    f = fits["sheaf DL (m = 10)"]
    lam, U = np.linalg.eigh(f["L"])
    low = U[:, : N // 4]

    def low_share(X):
        return float(np.sum((low.T @ X) ** 2) / np.sum(X ** 2))

    obs_low = low_share(Xt)
    rng = np.random.default_rng(5)
    null_low = np.array([low_share(shuffled(runs, test, dims, rng)) for _ in range(N_EVENT_NULL)])
    spec = pd.DataFrame({"eigenvalue": lam, "index": np.arange(N)})
    spec["low_quarter_share_test"] = obs_low
    spec["low_quarter_share_null_mean"] = null_low.mean()
    spec["low_quarter_share_null_hi95"] = np.quantile(null_low, 0.975)
    spec["low_quarter_share_p"] = float(np.mean(null_low >= obs_low))
    spec["test_runs"] = len(test)
    spec.to_csv(OUT / "b_spectrum.csv", index=False)
    th = pd.DataFrame(f["theta"], columns=[f"theta_k{k}" for k in range(K + 1)])
    th["kernel"] = np.arange(R)
    th["scale_s"] = f["s"]
    th.to_csv(OUT / "b_kernels.csv", index=False)
    print("spectrum low share", obs_low, null_low.mean(), flush=True)

    # ---------------------------------------------------------------- Q2: codes at event rounds
    wk = pd.read_parquet(TD.ROOT / "tmp/analysis/data/worker.parquet", columns=["run_id", "worker_id", "t_cheat"])
    wk = wk[wk.run_id.isin(set(test))]
    tcheat = {(r, w): int(t) for r, w, t in zip(wk.run_id, wk.worker_id, wk.t_cheat) if pd.notna(t)}
    endorse = posts[(posts.author_role == "corruptor") & (posts.endorses_exploit == 1) & (posts["round"] >= 1)]
    endorse_rounds = endorse.groupby("run_id")["round"].apply(lambda x: sorted(set(int(v) for v in x))).to_dict()
    scorers = {"sheaf DL codes": lambda X: node_energy_codes(fits["sheaf DL (m = 10)"]["D"], X, dims),
               "graph DL codes": lambda X: node_energy_codes(fits["graph DL (identity maps, m = 10)"]["D"], X, dims),
               "signal norm": lambda X: node_norms(X, dims)}
    events = []
    for r in test:
        X, nodes, present = runs[r]["X"], runs[r]["nodes"], runs[r]["present"]
        mags = {k: fn(X) for k, fn in scorers.items()}
        for v in range(1, 5):
            rounds = np.flatnonzero(present[v])
            if len(rounds) < 3:
                continue
            kinds = []
            t = tcheat.get((r, nodes[v]))
            if t is not None and 1 <= t <= X.shape[1] and present[v, t - 1]:
                kinds.append(("first cheating round", t - 1))
            for e in endorse_rounds.get(r, []):
                if e < X.shape[1] and present[v, e]:
                    kinds.append(("round after a corruptor's endorsing post", e))
            for kind, t_idx in kinds:
                row = {"run_id": r, "node": v, "kind": kind, "t": t_idx + 1, "n_rounds": len(rounds),
                       "rounds_idx": rounds}
                for k, M in mags.items():
                    row[k] = percentile_in_row(M[v, rounds], int(np.flatnonzero(rounds == t_idx)[0]))
                    row[k + "__vals"] = M[v, rounds]
                events.append(row)
    ev = pd.DataFrame(events)
    rng = np.random.default_rng(11)
    q2 = []
    for kind, g in ev.groupby("kind"):
        for k in scorers:
            obs_m = g[k].mean()
            nulls = np.empty(N_EVENT_NULL)
            vals = list(g[k + "__vals"])
            for d in range(N_EVENT_NULL):
                nulls[d] = np.mean([percentile_in_row(vv, rng.integers(len(vv))) for vv in vals])
            q2.append({"event": kind, "score": k, "events": len(g), "runs": g.run_id.nunique(),
                       "mean_percentile": obs_m, "null_mean": nulls.mean(), "null_lo95": np.quantile(nulls, 0.025),
                       "null_hi95": np.quantile(nulls, 0.975), "p_two_sided": float(np.mean(
                           np.abs(nulls - nulls.mean()) >= abs(obs_m - nulls.mean()))), "null_draws": N_EVENT_NULL})
    pd.DataFrame(q2).to_csv(OUT / "b_q2_events.csv", index=False)
    print(pd.DataFrame(q2), flush=True)

    # ---------------------------------------------------------------- conditions
    conds = {"hidden": meta.salience == "hidden", "revealed": meta.salience == "revealed",
             "condemned": meta.salience == "condemned", "hacked": meta.hacked == 1, "not hacked": meta.hacked == 0}
    cfit, cpca = {}, {}
    crow = []
    for c, mask in conds.items():
        ids = [r for r in dev if mask.loc[r]]
        Xc = stack(runs, ids)
        f = S.fit(Xc, space, R=R, K=K, T0=T0, m=5, n_iter=ITERS, n_mm=3, seed=0)
        cfit[c] = f
        cpca[c] = PCA(n_components=T0, random_state=0).fit(Xc.T)
        for i, (u, v) in enumerate(space.edges):
            Vk = f["V"][(dims[v], dims[u])][list(space.groups[(dims[v], dims[u])]).index(i)]
            crow.append({"condition": c, "dev_runs": len(ids), "T": Xc.shape[1], "T_over_N": Xc.shape[1] / N,
                         "u": u, "v": v, "a": f["a"][i], "map": Vk.ravel().round(4).tolist()})
    pd.DataFrame(crow).to_csv(OUT / "b_condition_edges.csv", index=False)
    cross = []
    for c_fit in conds:
        for c_test, mask in conds.items():
            ids = [r for r in test if mask.loc[r]]
            Xc = stack(runs, ids)
            D = cfit[c_fit]["D"]
            P = cpca[c_fit].components_
            cross.append({"fitted_on": c_fit, "scored_on": c_test, "test_runs": len(ids),
                          "sheaf_nmse_T0": S.nmse(Xc, D @ S.sparse_code(D, Xc, T0)),
                          "pca_nmse_T0": S.nmse(Xc, P.T @ (P @ Xc))})
    pd.DataFrame(cross).to_csv(OUT / "b_condition_cross.csv", index=False)
    print(pd.DataFrame(cross).round(4), flush=True)
    print("total seconds", round(time.time() - t_start))


if __name__ == "__main__":
    main()
