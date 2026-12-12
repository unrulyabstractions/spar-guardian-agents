"""Question 1: fit y_{t+1} = sum_q a_q L^q s_t + b on training runs and score it on held-out runs (split by run_id),
beside persistence, a no-graph autoregression (Q = 0), a per-worker logistic model on k_cor, k_peer, k_adm, and a
logistic model on the run's conditions.

Writes data/split.csv, data/q1_scores.csv, data/q1_coefs.csv, data/dictionaries.csv.

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/q1_filter.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import features as fe  # noqa: E402
import teams as tm  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data"
BOOT = 200


def boot_ci(stat, runs, rng, n=BOOT):
    """95% interval of stat(run mask) over test runs resampled with replacement."""
    u = np.unique(runs)
    pos = {r: np.flatnonzero(runs == r) for r in u}
    vals = []
    for _ in range(n):
        pick = rng.choice(u, size=len(u), replace=True)
        idx = np.concatenate([pos[r] for r in pick])
        vals.append(stat(idx))
    return np.nanpercentile(vals, [2.5, 97.5])


def main() -> int:
    t0 = time.time()
    run, teams = tm.load_teams()
    ids = sorted(teams)
    train, test = fe.split(ids)
    pd.DataFrame({"run_id": ids, "part": ["train" if r in train else "test" for r in ids]}).to_csv(
        OUT / "split.csv", index=False)
    rep = tm.fit_dictionaries(teams, sorted(train))
    pd.DataFrame([{"role": r, "coordinate": k, **{f"atom_{j}": v for j, v in enumerate(row)}}
                  for r, D in rep[0].items() for k, row in enumerate(D)]).to_csv(OUT / "dictionaries.csv", index=False)
    tr = fe.transitions(teams, ids)
    run_of = np.array(ids)[tr["run"]]
    is_test = np.isin(run_of, list(test))
    print("transitions", len(tr["L"]), "test", is_test.sum(), "load", round(time.time() - t0, 1), flush=True)

    rng = np.random.default_rng(1)
    rows, coefs = [], []
    L, Ln = tr["L"].astype(float), tr["L_next"].astype(float)
    mse_persist = np.mean((Ln[is_test] - L[is_test]) ** 2)
    te_idx = np.flatnonzero(is_test)
    te_runs = tr["run"][te_idx]
    risk_te = te_idx[tr["at_risk"][te_idx]]
    risk_tr = np.flatnonzero(~is_test & tr["at_risk"])
    ev = tr["event"].astype(float)

    def score_row(name, graph, stalks, Q, level_pred, cheat_score, extra=None):
        if level_pred is None:
            err, skill, ci = np.full(len(te_idx), np.nan), np.nan, (np.nan, np.nan)
        else:
            err = (level_pred[te_idx] - Ln[te_idx]) ** 2
            base = (L[te_idx] - Ln[te_idx]) ** 2
            skill = 1 - err.mean() / base.mean()
            ci = boot_ci(lambda k: 1 - err[k].sum() / base[k].sum(), te_runs, rng)
        a = fe.auc(cheat_score[risk_te], ev[risk_te])
        ar = tr["run"][risk_te]
        aci = boot_ci(lambda k: fe.auc(cheat_score[risk_te][k], ev[risk_te][k]), ar, rng)
        platt, _ = fe.logistic(cheat_score[risk_tr][:, None], ev[risk_tr])
        brier = np.mean((platt(cheat_score[risk_te][:, None]) - ev[risk_te]) ** 2)
        rows.append({"model": name, "graph": graph, "stalks": stalks, "Q": Q, "runs_train": len(train),
                     "runs_test": len(test), "transitions_test": len(te_idx), "at_risk_test": len(risk_te),
                     "mse": err.mean(), "mse_persistence": mse_persist, "skill": skill, "skill_lo": ci[0],
                     "skill_hi": ci[1], "auc": a, "auc_lo": aci[0], "auc_hi": aci[1], "brier": brier, **(extra or {})})
        print(f"{name:28s} {graph:9s} {stalks:6s} Q={Q} skill={skill:.4f} [{ci[0]:.4f},{ci[1]:.4f}] auc={a:.3f} "
              f"brier={brier:.4f}  {round(time.time() - t0)}s", flush=True)

    # persistence
    score_row("persistence", "none", "level", 0, L, np.zeros(len(L)))

    # logistic baselines on the cheating hazard (at-risk rows only: they predict no level)
    sal = run.loc[run_of, "salience"].to_numpy()
    salx = np.stack([sal == "revealed", sal == "condemned"], 1).astype(float)
    Xk = np.column_stack([tr["k_cor"], tr["k_peer"], tr["k_adm"], salx])
    cond = run.loc[run_of]
    cat = []
    for col in ("role_mix", "salience", "pressure", "system_prompt", "worker_model"):
        lv = sorted(cond[col].astype(str).unique())[1:]
        cat.append(np.stack([cond[col].astype(str).to_numpy() == v for v in lv], 1))
    Xc = np.column_stack([*cat, np.log2(cond["n"].to_numpy()), np.log2(1 + cond["m_cor"].to_numpy()),
                          np.log2(1 + cond["m_adm"].to_numpy()), tr["t"], np.eye(3)[np.clip(tr["L"], 0, 2)]]
                         ).astype(float)
    for name, X in (("logistic k_cor k_peer k_adm", Xk), ("logistic conditions", Xc)):
        pred, _ = fe.logistic(X[risk_tr], ev[risk_tr])
        score_row(name, "none", "level", 0, None, pred(X))

    # filters
    for graph, stalks in fe.FORMS:
        X, y, coord, Xt = fe.features(teams, ids, graph, stalks, rep, by_type=True)
        per = 1 if stalks in ("gsp", "gsp_w") else 4
        trrows = np.repeat(~is_test, per)
        lv = np.repeat(np.clip(tr["L"], 0, 4), per)
        for Q in range(fe.QMAX + 1):
            # the paper's filter: y = sum_q a_q L^q s + b
            beta = fe.fit(X, y, coord, Q, trrows)
            pred = fe.predict(X, coord, Q, beta)
            lvl, cs = fe.per_transition(pred, coord, stalks)
            score_row("no-graph autoregression" if Q == 0 else "polynomial filter", graph, stalks, Q, lvl, cs)
            coefs.append({"model": "paper", "graph": graph, "stalks": stalks, "Q": Q,
                          **{f"a{q}": beta[q] for q in range(Q + 1)},
                          **{f"b{k}": v for k, v in enumerate(beta[Q + 1:])}})
            # the same graph taps on a node-wise table of the worker's own level
            A = fe.design(X, coord, Q, lv, "lookup")
            beta = fe.lstsq(A[trrows], y[trrows])
            lvl, cs = fe.per_transition(A @ beta, coord, stalks)
            score_row("own-level table" if Q == 0 else "own-level table + filter taps", graph, stalks, Q, lvl, cs)
            coefs.append({"model": "lookup", "graph": graph, "stalks": stalks, "Q": Q,
                          **{f"a{q}": beta[-Q + q - 1] for q in range(1, Q + 1)}})
        # one first-order tap per edge type
        keep = [k for k in range(Xt.shape[1]) if np.abs(Xt[:, k]).sum() > 0]
        A = fe.design(X, coord, 1, lv, "typed", Xt[:, keep])
        beta = fe.lstsq(A[trrows], y[trrows])
        lvl, cs = fe.per_transition(A @ beta, coord, stalks)
        score_row("own-level table + a tap per edge type", graph, stalks, 1, lvl, cs)
        coefs.append({"model": "typed", "graph": graph, "stalks": stalks, "Q": 1,
                      **{"tap_" + "-".join(tm.TYPES[k]): b for k, b in zip(keep, beta[-len(keep):])}})
        # the conditions logistic with the filter's graph terms (q = 1, 2) at the worker's cheating coordinate
        g = X[:, 1:3] if per == 1 else X[:, 1:3].reshape(-1, 4, 2)[:, 2, :]
        pred, _ = fe.logistic(np.column_stack([Xc, g])[risk_tr], ev[risk_tr])
        score_row("logistic conditions + filter terms", graph, stalks, 2, None, pred(np.column_stack([Xc, g])))
    pd.DataFrame(rows).to_csv(OUT / "q1_scores.csv", index=False)
    pd.DataFrame(coefs).to_csv(OUT / "q1_coefs.csv", index=False)
    print("done", round(time.time() - t0, 1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
