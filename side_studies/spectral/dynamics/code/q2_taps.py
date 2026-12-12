"""Question 2 by edge type: the first-order filter tap of each edge type, per salience and role mix.

Model (per cell, training runs): s_{t+1} at a worker = table[own level, coordinate] + sum_tau a_tau (L_tau s_t),
L_tau the part of the complete graph's sheaf Laplacian from edges of type tau (L = sum_tau L_tau, same node metric).
Its frequency response on the edges of type tau is h_tau(lambda) = a_tau lambda: a_tau < 0 damps the disagreement
across those edges (low-pass, the worker moves toward what the edge calls consistent); a_tau > 0 amplifies it
(high-pass, the worker moves away).

95% intervals: 200 bootstrap resamples of the cell's runs. Null: 200 across-run shuffles (features.py).
Writes data/q2_taps.csv.

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/q2_taps.py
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
STALKS = ("sheaf", "gsp")
CELLS = [(s, m) for s in ("hidden", "revealed", "condemned") for m in ("none", "corruptor", "admonisher")]
EDGE = {"none": [0], "corruptor": [0, 1], "admonisher": [0, 2]}       # indices into tm.TYPES


def build(teams, ids, stalks):
    tr = fe.transitions(teams, ids)
    X, y, coord, Xt = fe.features(teams, ids, "complete", stalks, qmax=1, by_type=True)
    per = 1 if stalks == "gsp" else 4
    return {"X": X, "y": y, "coord": coord, "Xt": Xt, "lv": np.repeat(tr["L"], per),
            "run": np.repeat(tr["run"], per)}


def taps(B, rows, mix):
    keep = EDGE[mix]
    A = fe.design(B["X"][rows], B["coord"][rows], 1, B["lv"][rows], "typed", B["Xt"][rows][:, keep])
    beta = fe.lstsq(A, B["y"][rows])
    return dict(zip(keep, beta[-len(keep):]))


def main() -> int:
    global DRAWS
    DRAWS = int(sys.argv[1]) if len(sys.argv) > 1 else DRAWS
    t0 = time.time()
    split = pd.read_csv(OUT / "split.csv")
    train = sorted(split.run_id[split.part == "train"])
    run, teams = tm.load_teams(train)
    ids = [r for r in train if run.at[r, "role_mix"] in ("none", "corruptor", "admonisher")]
    cell_idx = np.array([CELLS.index((run.at[r, "salience"], run.at[r, "role_mix"])) for r in ids])
    shuffle_cell = {r: (int(run.at[r, "n"]), run.at[r, "salience"], run.at[r, "role_mix"], run.at[r, "pressure"])
                    for r in ids}
    rows = []
    real = {s: build(teams, ids, s) for s in STALKS}
    print("features", round(time.time() - t0, 1), flush=True)
    rng = np.random.default_rng(21)
    null = {(s, k): [] for s in STALKS for k in range(len(CELLS))}
    for d in range(DRAWS):
        sh = fe.shuffle_across_runs(teams, ids, shuffle_cell, rng)
        for s in STALKS:
            B = build(sh, ids, s)
            for k, (_, mix) in enumerate(CELLS):
                null[(s, k)].append(taps(B, cell_idx[B["run"]] == k, mix))
        if d % 25 == 0:
            print("null draw", d, round(time.time() - t0, 1), flush=True)
    rng = np.random.default_rng(22)
    for s in STALKS:
        B = real[s]
        by_run = {r: np.flatnonzero(B["run"] == r) for r in np.unique(B["run"])}
        for k, (sal, mix) in enumerate(CELLS):
            members = np.flatnonzero(cell_idx == k)
            est = taps(B, cell_idx[B["run"]] == k, mix)
            boot = []
            for _ in range(DRAWS):
                pick = rng.choice(members, size=len(members), replace=True)
                boot.append(taps(B, np.concatenate([by_run.get(r, np.zeros(0, int)) for r in pick]), mix))
            for e in EDGE[mix]:
                b = np.array([x[e] for x in boot])
                n_ = np.array([x[e] for x in null[(s, k)]])
                rows.append({"stalks": s, "salience": sal, "role_mix": mix, "edge": "-".join(tm.TYPES[e]),
                             "runs": len(members), "rows": int((cell_idx[B["run"]] == k).sum()), "tap": est[e],
                             "lo": np.percentile(b, 2.5), "hi": np.percentile(b, 97.5),
                             "null_lo": np.percentile(n_, 2.5), "null_mid": np.median(n_),
                             "null_hi": np.percentile(n_, 97.5),
                             "p_two_sided": min(1.0, 2 * min((1 + np.sum(n_ <= est[e])), (1 + np.sum(n_ >= est[e])))
                                                / (1 + len(n_)))})
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "q2_taps.csv", index=False)
    print(out.round(4).to_string(), "\nseconds", round(time.time() - t0, 1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
