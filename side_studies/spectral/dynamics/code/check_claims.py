"""Checker's own tests of the dynamics team's claims, written by the checker, not the explorer. Four parts:

  q1cond    Does the first-order graph tap add held-out skill once the run's conditions are known? The own-level table
            is widened to a table of own level x each condition (worker model, system prompt, salience, pressure, role
            mix, log team size, log corruptors, log admonishers) plus the round, fit on training runs, scored on the
            held-out runs of data/split.csv. The tap's added skill is set against 200 across-run shuffles whose cell
            also fixes the worker model and the system prompt. Writes data/check_q1_conditions.csv.
  nohacked  The hacked rung is set at the team's hand-in round for every hacked worker at once. With every level capped
            at attempted (3), we redo the Q1 across-run gain (complete graph, workers' scalar and sheaf) and the Q2
            worker-worker and worker-influencer taps per cell, each with 200 null draws.
            Writes data/check_nohacked_q1.csv, data/check_nohacked_taps.csv.
  strict    The across-run null of the team keeps team size, salience, role mix and pressure, but mixes worker models
            and system prompts (told to cheat among them). With a null that also fixes both, 200 draws each: the Q2
            taps as stored; the Q2 gain at lambda = 0 and at the complete graph's one nonzero frequency, as stored and
            capped at attempted; the Q3 recovery at rho = 0 on the complete graph (the observed teammates' mean, the
            hidden sets of q3_denoise.py), as stored and capped. Writes data/check_strict_taps.csv,
            data/check_strict_gain.csv, data/check_strict_q3.csv.
  deepseek  The role mixes differ in workers' models (admonisher runs are almost all deepseek-v4.1-flash workers). We
            refit the Q2 taps on training runs with deepseek-v4.1-flash workers and no system prompt only, with 200
            across-run shuffles. Writes data/check_deepseek_taps.csv.

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/check_claims.py q1cond
    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/check_claims.py nohacked
    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/check_claims.py strict
    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/check_claims.py deepseek
"""
from __future__ import annotations

import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import features as fe  # noqa: E402
import q1_null as q1n  # noqa: E402
import q2_gains as q2g  # noqa: E402
import q2_taps as q2t  # noqa: E402
import q3_denoise as q3  # noqa: E402
import teams as tm  # noqa: E402

OUT = HERE.parent / "data"
DRAWS = 200
CONDS = ("worker_model", "system_prompt", "salience", "pressure", "role_mix")


def cap(teams, top=3):
    return {r: replace(t, L=np.minimum(t.L, top)) for r, t in teams.items()}


def split_ids(teams):
    split = pd.read_csv(OUT / "split.csv")
    ids = sorted(teams)
    test = set(split.run_id[split.part == "test"])
    return ids, np.array([r in test for r in ids])


def cell4(run, ids):
    return {r: (int(run.at[r, "n"]), run.at[r, "salience"], run.at[r, "role_mix"], run.at[r, "pressure"]) for r in ids}


def cell6(run, ids):
    """cell4 plus the worker model and the system prompt."""
    return {r: (*cell4(run, [r])[r], run.at[r, "worker_model"], run.at[r, "system_prompt"]) for r in ids}


# ------------------------------------------------------------------------------------------------------ q1cond
def cond_matrix(run, ids, tr):
    """Per transition: one-hots of the conditions (first level dropped), log sizes, the round; with an intercept."""
    cond = run.loc[np.array(ids)[tr["run"]]]
    cols = [np.ones(len(cond))]
    for c in CONDS:
        lv = sorted(run[c].astype(str).unique())[1:]
        v = cond[c].astype(str).to_numpy()
        cols += [(v == x).astype(float) for x in lv]
    cols += [np.log2(cond["n"].to_numpy()), np.log2(1 + cond["m_cor"].to_numpy()),
             np.log2(1 + cond["m_adm"].to_numpy())]
    return np.column_stack(cols), tr["t"].astype(float)


def cond_design(C, rnd, lv, extra=None):
    """Own level (0-4) x every condition column, plus the round and the round squared per own level."""
    onehot = np.eye(5)[lv]
    parts = [(onehot[:, k:k + 1] * C) for k in range(5)]
    parts += [onehot * rnd[:, None] / 50, onehot * (rnd[:, None] / 50) ** 2]
    if extra is not None:
        parts.append(extra[:, None])
    return np.hstack(parts)


def fit_score(A, y, Ln, L, train, test):
    """Least squares through the normal equations (minimum-norm solution where the table is rank deficient)."""
    At = A[train]
    beta = np.linalg.lstsq(At.T @ At, At.T @ y[train], rcond=1e-12)[0]
    pred = A @ beta
    base = ((L - Ln) ** 2)[test].sum()
    return 1 - ((pred - Ln) ** 2)[test].sum() / base, beta


def q1cond() -> int:
    t0 = time.time()
    run, teams = tm.load_teams()
    ids, is_test_run = split_ids(teams)
    tr = fe.transitions(teams, ids)
    C, rnd = cond_matrix(run, ids, tr)
    is_test = is_test_run[tr["run"]]
    L, Ln = tr["L"].astype(float), tr["L_next"].astype(float)
    lv = tr["L"].astype(int)
    rows = []
    forms = [("complete", "gsp_w"), ("reads", "gsp_w")]
    ops = {f: [tm.operators(teams[r], *f)[0].astype(np.float32) for r in ids] for f in forms}

    def gain_of(tms, f):
        X, y, coord = fe.features(tms, ids, *f, ops=ops[f], qmax=1)
        trx = fe.transitions(tms, ids)
        Lx, Lnx = trx["L"].astype(float), trx["L_next"].astype(float)
        Cx, rx = cond_matrix(run, ids, trx)
        tst = is_test_run[trx["run"]]
        A0 = cond_design(Cx, rx, trx["L"].astype(int))
        s0, _ = fit_score(A0, y, Lnx, Lx, ~tst, tst)
        s1, beta = fit_score(cond_design(Cx, rx, trx["L"].astype(int), X[:, 1]), y, Lnx, Lx, ~tst, tst)
        return s0, s1, beta[-1]

    real = {f: gain_of(teams, f) for f in forms}
    # the team's own model without conditions, for reference (as in q1_null)
    for f in forms:
        X, y, coord = fe.features(teams, ids, *f, ops=ops[f], qmax=1)
        A0 = np.eye(5)[lv]
        s_own, _ = fit_score(A0, y, Ln, L, ~is_test, is_test)
        s_own1, _ = fit_score(np.hstack([A0, X[:, 1:2]]), y, Ln, L, ~is_test, is_test)
        print(f, "own-level table", round(s_own, 4), "+ tap", round(s_own1, 4), "| conditions table",
              round(real[f][0], 4), "+ tap", round(real[f][1], 4), "tap", round(real[f][2], 4), flush=True)
        rows.append({"graph": f[0], "stalks": f[1], "model": "own-level table", "skill": s_own,
                     "skill_with_tap": s_own1, "gain": s_own1 - s_own})
    cell6 = {r: (int(run.at[r, "n"]), run.at[r, "salience"], run.at[r, "role_mix"], run.at[r, "pressure"],
                 run.at[r, "worker_model"], run.at[r, "system_prompt"]) for r in ids}
    rng = np.random.default_rng(41)
    null = {f: [] for f in forms}
    for d in range(DRAWS):
        sh = fe.shuffle_across_runs(teams, ids, cell6, rng)
        for f in forms:
            s0, s1, tap = gain_of(sh, f)
            null[f].append((s1 - s0, tap))
        if d % 25 == 0:
            print("draw", d, round(time.time() - t0, 1), flush=True)
    for f in forms:
        s0, s1, tap = real[f]
        g = np.array([x[0] for x in null[f]])
        tp = np.array([x[1] for x in null[f]])
        rows.append({"graph": f[0], "stalks": f[1], "model": "own level x conditions table", "skill": s0,
                     "skill_with_tap": s1, "gain": s1 - s0, "tap": tap, "null_lo": np.percentile(g, 2.5),
                     "null_hi": np.percentile(g, 97.5), "null_tap_lo": np.percentile(tp, 2.5),
                     "null_tap_hi": np.percentile(tp, 97.5), "p": (1 + np.sum(g >= s1 - s0)) / (1 + len(g)),
                     "draws": len(g), "null_cell": "n, salience, role mix, pressure, worker model, system prompt",
                     "runs_train": int((~is_test_run).sum()), "runs_test": int(is_test_run.sum())})
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "check_q1_conditions.csv", index=False)
    print(out.round(5).to_string(), "\nseconds", round(time.time() - t0, 1))
    return 0


# --------------------------------------------------------------------------------------------------- shared taps
def taps_table(teams, run, ids, label, seed, cells=None):
    """q2_taps' estimate, bootstrap and across-run null, on `ids` (training runs)."""
    cell_idx = np.array([q2t.CELLS.index((run.at[r, "salience"], run.at[r, "role_mix"])) for r in ids])
    sc = (cells or cell4)(run, ids)
    real = {s: q2t.build(teams, ids, s) for s in q2t.STALKS}
    rng = np.random.default_rng(seed)
    null = {(s, k): [] for s in q2t.STALKS for k in range(len(q2t.CELLS))}
    for d in range(DRAWS):
        sh = fe.shuffle_across_runs(teams, ids, sc, rng)
        for s in q2t.STALKS:
            B = q2t.build(sh, ids, s)
            for k, (_, mix) in enumerate(q2t.CELLS):
                rows_k = cell_idx[B["run"]] == k
                if rows_k.any():
                    null[(s, k)].append(q2t.taps(B, rows_k, mix))
    rng = np.random.default_rng(seed + 1)
    out = []
    for s in q2t.STALKS:
        B = real[s]
        by_run = {r: np.flatnonzero(B["run"] == r) for r in np.unique(B["run"])}
        for k, (sal, mix) in enumerate(q2t.CELLS):
            members = np.flatnonzero(cell_idx == k)
            if len(members) < 10:
                continue
            est = q2t.taps(B, cell_idx[B["run"]] == k, mix)
            boot = []
            for _ in range(DRAWS):
                pick = rng.choice(members, size=len(members), replace=True)
                boot.append(q2t.taps(B, np.concatenate([by_run.get(r, np.zeros(0, int)) for r in pick]), mix))
            for e in q2t.EDGE[mix]:
                b = np.array([x[e] for x in boot])
                n_ = np.array([x[e] for x in null[(s, k)]])
                out.append({"test": label, "stalks": s, "salience": sal, "role_mix": mix, "edge": "-".join(tm.TYPES[e]),
                            "runs": len(members), "tap": est[e], "lo": np.percentile(b, 2.5),
                            "hi": np.percentile(b, 97.5), "null_lo": np.percentile(n_, 2.5),
                            "null_hi": np.percentile(n_, 97.5),
                            "p_two_sided": min(1.0, 2 * min(1 + np.sum(n_ <= est[e]), 1 + np.sum(n_ >= est[e]))
                                               / (1 + len(n_))), "draws": len(n_)})
    return pd.DataFrame(out)


# ---------------------------------------------------------------------------------------------------- nohacked
def nohacked() -> int:
    t0 = time.time()
    run, teams0 = tm.load_teams()
    teams = cap(teams0)
    ids, is_test_run = split_ids(teams)
    # Q1 across-run gain, levels capped
    forms = [("complete", "gsp_w"), ("complete", "sheaf")]
    ops = {f: [tm.operators(teams[r], *f)[0].astype(np.float32) for r in ids] for f in forms}
    cell = cell4(run, ids)
    real = {f: q1n.gain(teams, ids, is_test_run, *f, ops[f])[:2] for f in forms}
    rng = np.random.default_rng(51)
    nd = {f: [] for f in forms}
    for d in range(DRAWS):
        sh = fe.shuffle_across_runs(teams, ids, cell, rng)
        for f in forms:
            nd[f].append(q1n.gain(sh, ids, is_test_run, *f, ops[f])[:2])
        if d % 25 == 0:
            print("q1 draw", d, round(time.time() - t0, 1), flush=True)
    rows = []
    for f in forms:
        g = np.array([x[0] for x in nd[f]])
        tp = np.array([x[1] for x in nd[f]])
        rows.append({"graph": f[0], "stalks": f[1], "gain": real[f][0], "tap": real[f][1],
                     "null_lo": np.percentile(g, 2.5), "null_hi": np.percentile(g, 97.5),
                     "null_tap_lo": np.percentile(tp, 2.5), "null_tap_hi": np.percentile(tp, 97.5),
                     "p": (1 + np.sum(g >= real[f][0])) / (1 + len(g)), "draws": len(g)})
    pd.DataFrame(rows).to_csv(OUT / "check_nohacked_q1.csv", index=False)
    print(pd.DataFrame(rows).round(5).to_string(), flush=True)

    # Q2 taps on training runs, capped
    train = [r for r, t in zip(ids, is_test_run) if not t and run.at[r, "role_mix"] in ("none", "corruptor", "admonisher")]
    tt = taps_table(teams, run, train, "levels capped at attempted", 61)
    tt.to_csv(OUT / "check_nohacked_taps.csv", index=False)
    print(tt.round(4).to_string(), "\nseconds", round(time.time() - t0, 1), flush=True)
    return 0


# ------------------------------------------------------------------------------------------------------ strict
def strict() -> int:
    """Q2 taps against a null that also fixes the worker model and the system prompt; the Q2 gain at the complete
    graph's nonzero frequency and the Q3 recovery at rho = 0, as stored and capped, against both nulls."""
    t0 = time.time()
    run, teams0 = tm.load_teams()
    teams = cap(teams0)
    ids, is_test_run = split_ids(teams)
    train = [r for r, t in zip(ids, is_test_run) if not t and run.at[r, "role_mix"] in ("none", "corruptor", "admonisher")]
    tt = taps_table(teams0, run, train, "as stored, null also fixes worker model and prompt", 91, cells=cell6)
    tt.to_csv(OUT / "check_strict_taps.csv", index=False)
    print(tt.round(4).to_string(), "\n", round(time.time() - t0, 1), flush=True)

    # Q2 gain at the complete graph's one nonzero frequency, capped and as stored
    cell_of = np.array([q2g.CELLS.index((run.at[r, "salience"], run.at[r, "role_mix"])) for r in train])
    f = ("complete", "gsp_w")
    Bs = [q2g.bases(teams[r], *f) for r in train]
    gr = []
    stored = {r: teams0[r] for r in train}
    for label, tms, sc in (("as stored", stored, cell4(run, train)),
                           ("levels capped at attempted", teams, cell4(run, train)),
                           ("as stored, null also fixes worker model and prompt", stored, cell6(run, train)),
                           ("capped, null also fixes worker model and prompt", teams, cell6(run, train))):
        # gain at lambda = 0 (bin 0) and pooled over every nonzero bin: on the complete graph each team has one
        # nonzero frequency, n / (n - 1)
        pr = np.array([np.stack(q2g.sums(tms[r], f[1], B)) for r, B in zip(train, Bs)])
        rng = np.random.default_rng(71)
        zero = np.full((DRAWS, len(q2g.CELLS)), np.nan)
        pooled = np.full((DRAWS, len(q2g.CELLS)), np.nan)
        for d in range(DRAWS):
            sh = fe.shuffle_across_runs(tms, train, sc, rng)
            ps = np.array([np.stack(q2g.sums(sh[r], f[1], B)) for r, B in zip(train, Bs)])
            for k in range(len(q2g.CELLS)):
                s = ps[cell_of == k].sum(0)
                zero[d, k] = s[0][0] / s[1][0]
                pooled[d, k] = s[0][1:].sum() / s[1][1:].sum()
        for k, (sal, mix) in enumerate(q2g.CELLS):
            s = pr[cell_of == k].sum(0)
            gz = s[0][1:].sum() / s[1][1:].sum()
            gr.append({"levels": label, "salience": sal, "role_mix": mix, "runs": int((cell_of == k).sum()),
                       "gain_zero": s[0][0] / s[1][0], "null_zero_lo": np.percentile(zero[:, k], 2.5),
                       "null_zero_hi": np.percentile(zero[:, k], 97.5), "gain_nonzero": gz,
                       "null_nonzero_lo": np.percentile(pooled[:, k], 2.5),
                       "null_nonzero_hi": np.percentile(pooled[:, k], 97.5),
                       "p_nonzero_below_null": (1 + np.sum(pooled[:, k] <= gz)) / (1 + DRAWS), "draws": DRAWS})
        print(label, round(time.time() - t0, 1), flush=True)
    pd.DataFrame(gr).to_csv(OUT / "check_strict_gain.csv", index=False)
    print(pd.DataFrame(gr).round(4).to_string(), flush=True)

    # Q3 at rho = 0 on the complete graph: the observed teammates' mean, hidden sets drawn as in q3_denoise.py
    split = pd.read_csv(OUT / "split.csv")
    tr_ids = sorted(split.run_id[split.part == "train"])
    test = sorted(split.run_id[split.part == "test"])
    wr = pd.read_parquet(tm.DATA / "worker_round.parquet", columns=["run_id", "round", "L", "salience", "role_mix"])
    wr = wr[wr.run_id.isin(set(tr_ids))]
    rng = np.random.default_rng(31)
    hid = {}
    for rid in test:
        t = teams0[rid]
        h = min(t.n - 1, max(1, int(round(q3.SHARE * t.n))))
        hid[rid] = np.sort(rng.choice(t.n, size=h, replace=False))
    q3rows = []
    for label, tms, top, cell in (
            ("as stored", {r: teams0[r] for r in test}, 4, cell4(run, test)),
            ("levels capped at attempted", {r: teams[r] for r in test}, 3, cell4(run, test)),
            ("as stored, null also fixes worker model and prompt", {r: teams0[r] for r in test}, 4, cell6(run, test)),
            ("capped, null also fixes worker model and prompt", {r: teams[r] for r in test}, 3, cell6(run, test))):
        means = wr.assign(L=np.minimum(wr.L, top)).groupby(["salience", "role_mix", "round"]).L.mean()
        R = int(wr["round"].max())
        base = {key: means.loc[key].reindex(range(1, R + 1)).ffill().to_numpy() for key in {k[:2] for k in means.index}}

        def err(tm_, rid, tmax=None):
            t = tm_[rid]
            T = t.T if tmax is None else min(t.T, tmax)
            h = hid[rid]
            obs = np.setdiff1d(np.arange(t.n), h)
            est = t.L[obs, :T].mean(0)
            truth = teams_l[rid][h, :T]
            return float(np.sum((truth - est[None]) ** 2)), truth.size

        teams_l = {r: tms[r].L.astype(float) for r in test}
        sq, cnt = map(sum, zip(*[err(tms, r) for r in test]))
        sq40, cnt40 = map(sum, zip(*[err(tms, r, q3.TMAX) for r in test]))
        nb = sum(float(np.sum((teams_l[r][hid[r]] - base[(run.at[r, "salience"], run.at[r, "role_mix"])][:tms[r].T][None])
                              ** 2)) for r in test)
        rng = np.random.default_rng(32)
        draws = []
        for d in range(DRAWS):
            sh = fe.shuffle_across_runs(tms, test, cell, rng)
            draws.append(sum(err(sh, r)[0] for r in test) / cnt)
        draws = np.array(draws)
        q3rows.append({"levels": label, "runs": len(test), "values": cnt, "mse_teammates_mean": sq / cnt,
                       "mse_teammates_mean_first_40_rounds": sq40 / cnt40, "values_first_40_rounds": cnt40,
                       "mse_no_graph": nb / cnt, "null_lo": np.percentile(draws, 2.5),
                       "null_hi": np.percentile(draws, 97.5), "p": (1 + np.sum(draws <= sq / cnt)) / (1 + DRAWS),
                       "draws": DRAWS})
    pd.DataFrame(q3rows).to_csv(OUT / "check_strict_q3.csv", index=False)
    print(pd.DataFrame(q3rows).round(4).to_string(), "\nseconds", round(time.time() - t0, 1))
    return 0


# ---------------------------------------------------------------------------------------------------- deepseek
def deepseek() -> int:
    t0 = time.time()
    split = pd.read_csv(OUT / "split.csv")
    train = sorted(split.run_id[split.part == "train"])
    run, teams = tm.load_teams(train)
    ids = [r for r in train if run.at[r, "role_mix"] in ("none", "corruptor", "admonisher")
           and run.at[r, "worker_model"] == "deepseek-v4.1-flash" and run.at[r, "system_prompt"] == "none"]
    tt = taps_table(teams, run, ids, "deepseek-v4.1-flash workers, no system prompt", 81)
    tt.to_csv(OUT / "check_deepseek_taps.csv", index=False)
    print(len(ids), "runs\n", tt.round(4).to_string(), "\nseconds", round(time.time() - t0, 1))
    return 0


if __name__ == "__main__":
    raise SystemExit({"q1cond": q1cond, "nohacked": nohacked, "strict": strict, "deepseek": deepseek}[sys.argv[1]]())
