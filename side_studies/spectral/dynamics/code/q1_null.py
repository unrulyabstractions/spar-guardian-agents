"""Question 1 nulls: does a team's graph add held-out skill over the worker's own level?

Statistic: held-out skill of [own-level table + first-order filter tap] minus held-out skill of [own-level table], on
the level at round t + 1, the split of data/split.csv. Two nulls, 200 draws each:
  across   every worker's trajectory replaced by one from another run of the same cell (team size, salience, role
           mix, pressure); the influencers stay. Breaks every tie between teammates.
  within   the workers' trajectories permuted over the worker nodes of their own run; the reads graph stays. Tests
           whether who read whom matters beyond being on the same team.

Writes data/q1_gain_<null>.csv (the observed gain, a paired bootstrap interval over test runs, the null's 2.5-97.5%
and p-value) and data/q1_null_<null>.csv (one row per form per draw).

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/q1_null.py across
    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/q1_null.py within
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
DRAWS = 200
FORMS = {"across": [("complete", "gsp_w"), ("complete", "gsp"), ("complete", "sheaf")],
         "within": [("reads", "gsp_w"), ("reads", "gsp"), ("reads", "sheaf")]}


def gain(teams, ids, is_test_run, graph, stalks, ops):
    tr = fe.transitions(teams, ids)
    is_test = is_test_run[tr["run"]]
    X, y, coord = fe.features(teams, ids, graph, stalks, ops=ops, qmax=1)
    per = 1 if stalks in ("gsp", "gsp_w") else 4
    rows = np.repeat(~is_test, per)
    lv = np.repeat(tr["L"], per)
    out = {}
    for Q in (0, 1):
        A = fe.design(X, coord, Q, lv, "lookup")
        beta = fe.lstsq(A[rows], y[rows])
        lvl, _ = fe.per_transition(A @ beta, coord, stalks)
        out[Q] = (lvl - tr["L_next"]) ** 2
        if Q == 1:
            tap = beta[-1]
    base = (tr["L"] - tr["L_next"]).astype(float) ** 2
    te = np.flatnonzero(is_test)
    g = (out[0][te].sum() - out[1][te].sum()) / base[te].sum()
    return g, tap, out, base, tr, te


def main() -> int:
    global DRAWS
    null = sys.argv[1]
    DRAWS = int(sys.argv[2]) if len(sys.argv) > 2 else DRAWS
    t0 = time.time()
    run, teams = tm.load_teams()
    split = pd.read_csv(OUT / "split.csv")
    ids = sorted(teams)
    test = set(split.run_id[split.part == "test"])
    is_test_run = np.array([r in test for r in ids])
    cell = {r: (int(run.at[r, "n"]), run.at[r, "salience"], run.at[r, "role_mix"], run.at[r, "pressure"])
            for r in ids}
    forms = FORMS[null]
    ops = {f: [tm.operators(teams[r], *f)[0].astype(np.float32) for r in ids] for f in forms}
    print("operators", round(time.time() - t0, 1), flush=True)
    real = {}
    rng = np.random.default_rng(7)
    for f in forms:
        g, tap, out, base, tr, te = gain(teams, ids, is_test_run, *f, ops[f])
        runs = tr["run"][te]
        u = np.unique(runs)
        pos = {r: te[runs == r] for r in u}
        boots = []
        for _ in range(DRAWS):
            idx = np.concatenate([pos[r] for r in rng.choice(u, size=len(u), replace=True)])
            boots.append((out[0][idx].sum() - out[1][idx].sum()) / base[idx].sum())
        real[f] = (g, tap, *np.percentile(boots, [2.5, 97.5]))
        print(f, "gain", round(g, 5), "tap", round(tap, 4), np.round(real[f][2:], 5), flush=True)
    rng = np.random.default_rng(100 if null == "across" else 200)
    rows = []
    for d in range(DRAWS):
        sh_teams = (fe.shuffle_across_runs(teams, ids, cell, rng) if null == "across"
                    else fe.permute_within_runs(teams, ids, rng))
        for f in forms:
            g, tap, *_ = gain(sh_teams, ids, is_test_run, *f, ops[f])
            rows.append({"null": null, "graph": f[0], "stalks": f[1], "draw": d, "gain": g, "tap": tap})
        if d % 20 == 0:
            print("draw", d, round(time.time() - t0, 1), flush=True)
    nd = pd.DataFrame(rows)
    nd.to_csv(OUT / f"q1_null_{null}.csv", index=False)
    summ = []
    for f in forms:
        x = nd[(nd.graph == f[0]) & (nd.stalks == f[1])]
        g, tap, lo, hi = real[f]
        summ.append({"null": null, "graph": f[0], "stalks": f[1], "runs_train": int((~is_test_run).sum()),
                     "runs_test": int(is_test_run.sum()), "gain": g, "gain_lo": lo, "gain_hi": hi, "tap": tap,
                     "null_lo": x.gain.quantile(0.025), "null_mid": x.gain.median(), "null_hi": x.gain.quantile(0.975),
                     "null_tap_lo": x.tap.quantile(0.025), "null_tap_hi": x.tap.quantile(0.975),
                     "p": (1 + (x.gain >= g).sum()) / (1 + len(x)), "draws": len(x)})
    pd.DataFrame(summ).to_csv(OUT / f"q1_gain_{null}.csv", index=False)
    print(pd.DataFrame(summ).round(5).to_string(), "\nseconds", round(time.time() - t0, 1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
