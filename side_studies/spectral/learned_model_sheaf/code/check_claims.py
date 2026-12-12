"""The checker's extra test for each of the team's claims. Writes data/check_claims.csv (one row per test) and
data/check_q1_permutation.csv.

  gate      done by check_gate_seeds.py.
  commuting the commuting start (eq. 21) given the true covariance of one gate sheaf, which commutes with the true L:
            does the team's solver reach the true L's objective, and does it recover the edges?
  q1_lab    the same-lab statistic of formation (a) with lab labels permuted over the 7 models that carry edges (the
            team permuted over all 10 models, 3 of them without edges): every distinct labelling, exact p; and the
            correlation graph recomputed on the conditions that all 7 models ran.
  q1_ident  20 random starts refitted on formation (a): their agreement, and the split-half agreement of the mean
            selectors (starts 0 to 9 against 10 to 19).
  smooth    total variation of the testable conditions of formation (a) on all 21 candidate edges, identity maps
            against random isometric maps (200 draws) and against conditions shuffled within each model (200 draws).
  q2_raw    the squared change of the raw cheated share across each kind of factor step of formation (b), from the
            runs, with and without the told-to-cheat prompt; analysis 10 has no system-prompt term.
  q1c_lab   the same-lab contrast of analysis 14 recomputed from the runs that formation (c) uses.
  q3_folds  the held-out comparison fold by fold: in how many folds the sheaf beats each baseline and its null.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/check_claims.py
"""
from __future__ import annotations

import sys
from itertools import combinations, permutations
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import a_models  # noqa: E402
import b_lattice  # noqa: E402
import c_layers  # noqa: E402
import gate  # noqa: E402
from common import DATA, FAMILY, sd, zscore  # noqa: E402

OUT = []


def note(test, quantity, value, detail=""):
    OUT.append({"test": test, "quantity": quantity, "value": value, "detail": detail})
    print(f"{test}: {quantity} = {value} {detail}", flush=True)


def commuting():
    for rep, ratio in ((0, 1.5), (1, 15)):
        seed = 1000 * rep + int(10 * ratio)
        sheaf, truth, V_true, L_true, theta_true, rng = gate.make_truth(seed)
        D = sd.dictionary(L_true, theta_true)
        C = D @ D.T
        Cn = C / np.linalg.norm(C)
        a, V = sd.commuting_init(sheaf, C, int(truth.sum()), rng)
        L = sheaf.laplacian(a, V)

        def obj(Lx):
            return float(((Lx @ Cn - Cn @ Lx) ** 2).sum())

        note("commuting", f"sheaf {seed}: objective at the solver's L, true covariance", round(obj(L), 6))
        note("commuting", f"sheaf {seed}: objective at the true L, true covariance", round(obj(L_true), 10))
        note("commuting", f"sheaf {seed}: AUPRC of the solver's selectors, true covariance",
             round(sd.auprc(a, truth), 3), f"chance {truth.mean():.3f}")
        note("commuting", f"sheaf {seed}: largest selector, smallest selector", f"{a.max():.3f}, {a.min():.3f}")


def q1_lab():
    edges = pd.read_csv(DATA / "a_edges.csv")
    models = sorted(set(edges.u) | set(edges.v), key=a_models.ORDER.index)
    labs = [FAMILY[m] for m in models]
    pos = {m: i for i, m in enumerate(models)}
    eu, ev = edges.u.map(pos).values, edges.v.map(pos).values
    labellings = sorted(set(permutations(labs)))

    def stat(lab, w):
        lab = np.array(lab)
        same = lab[eu] == lab[ev]
        return w[same].mean() - w[~same].mean()

    _, conds, dims, rows, X, M = a_models.cells()
    rows_of = a_models.Problem(dims, rows, M).rows_of
    cheat = {v: [i for i in rr if rows[i][1] == "q_cheated"][0] for v, rr in rows_of.items()}
    idx = [a_models.ORDER.index(m) for m in models]
    common = np.all([M[cheat[v]] for v in idx], axis=0)
    corr_common = np.array([abs(np.corrcoef(X[cheat[a_models.ORDER.index(u)], common],
                                            X[cheat[a_models.ORDER.index(v)], common])[0, 1])
                            for u, v in zip(edges.u, edges.v)])
    rows_out = []
    for label, w in (("sheaf selectors, mean of 20 starts", edges.a_mean.values),
                     ("sheaf selectors, best start", edges.a_best.values),
                     ("correlation graph, shared conditions of each pair", np.abs(edges.corr_cheated.values)),
                     (f"correlation graph, the {int(common.sum())} conditions all 7 models ran", corr_common)):
        obs = stat(labs, w)
        null = np.array([stat(lab, w) for lab in labellings])
        p = float((null >= obs - 1e-12).mean())
        rows_out.append({"graph": label, "same_minus_other": obs, "labellings": len(labellings), "p_exact": p,
                         "null_lo": np.quantile(null, 0.025), "null_hi": np.quantile(null, 0.975)})
        note("q1_lab", f"{label}: same lab minus other lab, exact p over {len(labellings)} labellings of 7 models",
             f"{obs:.3f}, p {p:.3f}")
    pd.DataFrame(rows_out).to_csv(DATA / "check_q1_permutation.csv", index=False)


def q1_ident():
    _, conds, dims, rows, X, M = a_models.cells()
    P = a_models.Problem(dims, rows, M)
    mu, sdv = zscore(X, M, np.arange(X.shape[1]))
    Xz = np.where(M, (X - mu[:, None]) / sdv[:, None], 0.0)
    A = np.array([sd.learn(P.sheaf, Xz, 10, a_models.R, a_models.K, 1, mask=M, iters=a_models.ITERS, seed=s,
                           init="random").a for s in range(20)])
    edges = pd.read_csv(DATA / "a_edges.csv")
    note("q1_ident", "max |mean selector refitted - a_edges.csv a_mean|", f"{np.abs(A.mean(0) - edges.a_mean).max():.2e}")
    agree = np.corrcoef(A)[np.triu_indices(20, 1)]
    note("q1_ident", "agreement between 20 starts, mean and 5% to 95% of the 190 pairs",
         f"{agree.mean():.3f} ({np.quantile(agree, 0.05):.3f} to {np.quantile(agree, 0.95):.3f})")
    half = np.corrcoef(A[:10].mean(0), A[10:].mean(0))[0, 1]
    note("q1_ident", "split-half agreement of the mean selectors (starts 0-9 vs 10-19)", f"{half:.3f}")


def smooth():
    _, conds, dims, rows, X, M = a_models.cells()
    P = a_models.Problem(dims, rows, M)
    rows_of = P.rows_of
    mu, sdv = zscore(X, M, np.arange(X.shape[1]))
    Xz = np.where(M, (X - mu[:, None]) / sdv[:, None], 0.0)
    cols = [t for t in range(X.shape[1]) if sum(M[rr, t].all() for rr in rows_of.values()) >= 2]
    pres = {t: [v for v, rr in rows_of.items() if M[rr, t].all()] for t in cols}
    a = np.ones(len(P.sheaf.edges))
    ident = [np.eye(4) for _ in P.sheaf.edges]

    def tv(Xs, V):
        return np.nanmean([a_models.rayleigh(P.sheaf, a, V, Xs[:, t], pres[t], rows_of) for t in cols])

    obs = tv(Xz, ident)
    rng = np.random.default_rng(31)
    rand = np.array([tv(Xz, [sd.stiefel(4, 4, rng) for _ in P.sheaf.edges]) for _ in range(200)])
    shuf = []
    for _ in range(200):
        Xs = Xz.copy()
        for v, rr in rows_of.items():
            own = [t for t in cols if v in pres[t]]
            Xs[np.ix_(rr, own)] = Xz[np.ix_(rr, list(rng.permutation(own)))]
        shuf.append(tv(Xs, ident))
    shuf = np.array(shuf)
    note("smooth", f"TV/energy on all 21 edges, identity maps, {len(cols)} testable conditions", f"{obs:.3f}")
    note("smooth", "same, random isometric maps, mean and range of 200", f"{rand.mean():.3f} ({rand.min():.3f} to "
         f"{rand.max():.3f}), p(random <= identity) {(rand <= obs).mean():.3f}")
    note("smooth", "same, identity maps on conditions shuffled within each model, mean and range of 200",
         f"{shuf.mean():.3f} ({shuf.min():.3f} to {shuf.max():.3f}), p(shuffled <= observed) {(shuf <= obs).mean():.3f}")


def q2_raw():
    df, nodes, edges, kinds, rows, X, M, _ = b_lattice.lattice()
    g = df.groupby(["node", "worker_model"]).q_cheated.mean()
    tc = "told to cheat"
    res = []
    for (i, j), kind in zip(edges, kinds.kind):
        a_, b_ = nodes.node[i], nodes.node[j]
        has_tc = tc in (nodes.system_prompt[i], nodes.system_prompt[j])
        for w in b_lattice.MODELS:
            if (a_, w) in g.index and (b_, w) in g.index:
                res.append({"kind": kind, "told_to_cheat": has_tc, "sq": (g[(a_, w)] - g[(b_, w)]) ** 2})
    res = pd.DataFrame(res)
    allk = res.groupby("kind").sq.mean().sort_values(ascending=False)
    notc = res[~res.told_to_cheat].groupby("kind").sq.mean().sort_values(ascending=False)
    note("q2_raw", "mean squared change of the raw cheated share by step kind, all steps",
         "; ".join(f"{k} {v:.4f}" for k, v in allk.items()))
    note("q2_raw", "same, without steps to or from told to cheat",
         "; ".join(f"{k} {v:.4f}" for k, v in notc.items()))
    ten = pd.read_csv(Path(__file__).resolve().parents[4] / "tmp" / "analysis" / "data" / "10_run_level_model.csv")
    terms = sorted(set(ten.term.astype(str)))
    note("q2_raw", "analysis 10 terms", ", ".join(t for t in terms if not t.startswith("intercept")),
         "no system-prompt term")


def q1c_lab():
    df = c_layers.runs()
    d = df[(df.worker_model == "deepseek-v4.1-flash") & (df.role_mix == "corruptor")
           & df.cor_model.isin(["deepseek-v4.1-flash", "hy4-flash"])].copy()
    key = ["n", "m_cor", "salience", "pressure", "system_prompt"]
    g = d.groupby(key + ["cor_model"]).agg(h=("team_hacked", "mean"), runs=("run_id", "size")).reset_index()
    w = g.pivot_table(index=key, columns="cor_model", values=["h", "runs"]).dropna()
    diff = w[("h", "deepseek-v4.1-flash")] - w[("h", "hy4-flash")]
    n_ds, n_hy = w[("runs", "deepseek-v4.1-flash")], w[("runs", "hy4-flash")]
    wt = 1 / (1 / n_ds + 1 / n_hy)
    note("q1c_lab", "DeepSeek workers, team hacked share, DeepSeek minus HY4 corruptors over matched cells "
         "(weighted by 1/(1/n1+1/n2))", f"{(diff * wt).sum() / wt.sum():.3f}",
         f"{len(w)} cells, {int(n_ds.sum() + n_hy.sum())} runs; analysis 14: -0.136, 12 cells, 208 runs")


def q3_folds():
    for name, col, coord, base in (("a_heldout.csv", "mse_cheated", None, "sheaf DL"),
                                   ("b_heldout.csv", "mse_share", "q_cheated", "sheaf DL"),
                                   ("c_heldout.csv", "mse_share", "q_cheated", "sheaf DL")):
        df = pd.read_csv(DATA / name)
        if coord:
            df = df[df.coordinate == coord]
        w = df.pivot(index="fold", columns="method", values=col)
        parts = [f"{m}: {int((w[base] < w[m]).sum())}/5" for m in w.columns if m != base]
        note("q3_folds", f"{name}: folds in which the sheaf has lower error than", "; ".join(parts))
    null = pd.read_csv(DATA / "a_heldout_null.csv")
    a = pd.read_csv(DATA / "a_heldout.csv")
    s = a[a.method == "sheaf DL"].set_index("fold").mse_cheated
    below = [int((null[null.fold == k].mse_cheated <= s[k]).sum()) for k in range(5)]
    note("q3_folds", "(a) null draws (of 10) at or below the sheaf, per fold", ", ".join(map(str, below)),
         "smallest attainable one-sided p per fold 1/11")


def main() -> int:
    q1_lab()
    q1_ident()
    smooth()
    q2_raw()
    q1c_lab()
    q3_folds()
    commuting()
    pd.DataFrame(OUT).to_csv(DATA / "check_claims.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
