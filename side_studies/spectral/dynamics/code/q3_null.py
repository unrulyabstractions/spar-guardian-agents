"""Question 3 null: is the recovery of hidden workers better than recovery from strangers?

At the smallest band (rho = 0, the first eigenspace alone, the band every per-round graph does best at in
data/q3_denoise.csv), the recovered levels of the hidden workers are a fixed linear map of the observed coordinates in
each round. The null keeps that map, the hidden workers and the influencers, and replaces the observed workers'
trajectories with workers drawn from the test runs of the same cell (team size, salience, role mix, pressure), 200
draws. The pool holds the run's own workers too, so a draw can return a hidden worker's own trajectory: the null leans
toward low error, against the claim.

The hidden workers are drawn exactly as in q3_denoise.py (seed 31, the same order). Writes data/q3_null.csv.

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/q3_null.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import features as fe  # noqa: E402
import q3_denoise as q3  # noqa: E402
import teams as tm  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data"
DRAWS = 200
FORMS = [("complete", "gsp_w"), ("complete", "sheaf"), ("reads", "gsp_w"), ("reads", "sheaf")]
RHO = 0.0


def maps(t, graph, stalks, hidden):
    """Per round, H with level(hidden) = H x_obs: T x h x |obs| (one for the complete graph)."""
    obs, D, per = q3.coords(t, stalks, hidden)
    Ls, g = tm.operators(t, graph, stalks)
    out = []
    for c in range(Ls.shape[0]):
        lam, U = q3.modes(Ls[c], g[:, c])
        b_k = q3.band_sizes(lam, D)[list(q3.RHO).index(RHO)]
        V = U[:, :b_k]
        R = V @ np.linalg.pinv(V[obs], rcond=q3.RCOND)                       # D x |obs|
        out.append(np.stack([R[per * i:per * (i + 1)].sum(0) for i in hidden]))
    return np.stack(out), obs


def error(t, stalks, H, obs, hidden, truth):
    X = tm.signal(t, stalks)[obs]
    if H.shape[0] == 1:
        est = H[0] @ X
    else:
        est = np.einsum("thj,jt->ht", H, X)
    return float(np.sum((est - truth) ** 2))


def main() -> int:
    t0 = time.time()
    split = pd.read_csv(OUT / "split.csv")
    test = sorted(split.run_id[split.part == "test"])
    run, teams = tm.load_teams(test)
    rng = np.random.default_rng(31)
    ids, hid, mp = [], {}, {}
    for rid in test:
        t = teams[rid]
        if t.n < 2:
            continue
        h = min(t.n - 1, max(1, int(round(q3.SHARE * t.n))))
        hid[rid] = np.sort(rng.choice(t.n, size=h, replace=False))
        ids.append(rid)
        for f in FORMS:
            mp[(rid, f)] = maps(t, *f, hid[rid])
    print("maps", round(time.time() - t0, 1), flush=True)
    cell = {r: (int(run.at[r, "n"]), run.at[r, "salience"], run.at[r, "role_mix"], run.at[r, "pressure"]) for r in ids}
    values = sum(len(hid[r]) * teams[r].T for r in ids)
    real = {f: sum(error(teams[r], f[1], *mp[(r, f)], hid[r], teams[r].L[hid[r]].astype(float)) for r in ids)
            for f in FORMS}
    rng = np.random.default_rng(32)
    draws = {f: [] for f in FORMS}
    for d in range(DRAWS):
        sh = fe.shuffle_across_runs(teams, ids, cell, rng)
        for f in FORMS:
            draws[f].append(sum(error(sh[r], f[1], *mp[(r, f)], hid[r], teams[r].L[hid[r]].astype(float))
                                for r in ids))
        if d % 50 == 0:
            print("draw", d, round(time.time() - t0, 1), flush=True)
    rows = []
    for f in FORMS:
        x = np.array(draws[f]) / values
        rows.append({"graph": f[0], "stalks": f[1], "rho": RHO, "runs": len(ids), "values": values,
                     "mse": real[f] / values, "null_lo": np.percentile(x, 2.5), "null_mid": np.median(x),
                     "null_hi": np.percentile(x, 97.5), "p": (1 + np.sum(x <= real[f] / values)) / (1 + DRAWS),
                     "draws": DRAWS})
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "q3_null.csv", index=False)
    print(out.round(4).to_string(), "\nseconds", round(time.time() - t0, 1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
