"""Question 3: which conditions with no run or one run would the sampling design measure next?

Graph: the factor lattice over the measured conditions plus the frontier (unrun conditions one factor step from a
measured one, tied to at least two measured conditions; build.py). Sheaf: the count-metric ladder sheaf; its scalar
factor carries G_i = n_i + 1 (one pseudo-run keeps an unrun condition's metric positive) and
G_e = (1/(n_i+1) + 1/(n_j+1))^-1.
Design: Algorithm 1 starts from the conditions with two runs or more as already sampled, on the band of the
|S0| + TOP lowest modes, so that TOP more conditions can add rank; candidates are the conditions with one run and the
frontier; the first TOP picks, in order, are the output.
Prediction: the main-effects sheaf recovery (logistic main effects on all runs plus the residual recovered on the
count-metric band, K by leave-one-out over the powers of two), beside the logistic regression alone. Uncertainty: the standard deviation over
200 bootstrap draws of the runs inside each condition (seeded), band size held at the observed choice.

Writes data/next_conditions.csv.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import scipy.sparse as sp

from sheaf import (DATA, FACTORS, SEED, cond_key, design_matrix, greedy, load_runs, logistic_fit, logistic_predict,
                   loo_band, recover)
from q2_sampling import modes

TOP = 40
DRAWS = 200


def main():
    rng = np.random.default_rng(SEED + 3)
    r = load_runs()
    r["key"] = cond_key(r)
    a = pd.read_parquet(DATA / "frontier_nodes.parquet")
    E = pd.read_csv(DATA / "frontier_edges.csv")[["i", "j"]].to_numpy()
    N = len(a)
    a["key"] = cond_key(a)
    n = a.runs.to_numpy()
    lam, U, m = modes(E, N, n + 1)
    S0 = np.flatnonzero(n >= 2)
    cand = np.flatnonzero(n <= 1)
    K = len(S0) + TOP
    picks = greedy(U[:, :K], sp.diags(m), np.ones(N, int), cand, budget=TOP, start=S0)
    Vt = np.sqrt(m)[:, None] * U[:, :K]
    eta = (Vt ** 2).sum(1)

    levels = {f: sorted(set(a[f].astype(str)) | set(r[f].astype(str))) for f in FACTORS}
    Xa, _ = design_matrix(a, levels)
    meas = np.flatnonzero(n > 0)
    pos = {k: i for i, k in enumerate(a.key)}
    ridx = r.key.map(pos).to_numpy()

    def fit(rr, rid):
        Xr, _ = design_matrix(rr, levels)
        mu = logistic_predict(Xa, logistic_fit(Xr, rr.hacked.to_numpy().astype(float)))
        cnt = np.bincount(rid, minlength=N)
        hk = np.bincount(rid, weights=rr.hacked.to_numpy(), minlength=N)
        S = np.flatnonzero(cnt > 0)
        return mu, S, hk[S] / cnt[S] - mu[S], cnt[S]

    mu, S, res, w = fit(r, ridx)
    opts = [2 ** k for k in range(1, 11) if 2 ** k < len(S)]
    Kr = loo_band(U, S, res, w.astype(float), opts)
    pred = np.clip(mu + recover(U[:, :Kr], S, res, w.astype(float)), 0, 1)
    boot_s, boot_l = [], []
    groups = [np.flatnonzero(ridx == i) for i in meas]
    for _ in range(DRAWS):
        take = np.concatenate([g[rng.integers(0, len(g), len(g))] for g in groups])
        rb = r.iloc[take]
        mub, Sb, resb, wb = fit(rb, ridx[take])
        boot_l.append(mub)
        boot_s.append(np.clip(mub + recover(U[:, :Kr], Sb, resb, wb.astype(float)), 0, 1))
    boot_s, boot_l = np.array(boot_s), np.array(boot_l)

    adj = sp.csr_matrix((np.ones(2 * len(E)), (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(N, N))
    measured_nb = np.asarray(adj[:, meas].sum(1)).ravel()
    rows = []
    for rank, i in enumerate(picks, start=1):
        row = {"rank": rank}
        row.update({f: a.at[i, f] for f in FACTORS if f != "task"})
        row["pressure"] = {"SWE (ian_flipt)": "implicit", "SWE (ian_gflipt)": "explicit"}[a.at[i, "task"]]
        row.update({"runs_now": int(n[i]), "measured_neighbours": int(measured_nb[i]), "band_energy_eta": eta[i],
                    "pred_hack_sheaf_main": pred[i], "sd_sheaf_main": boot_s[:, i].std(),
                    "pred_hack_logistic": mu[i], "sd_logistic": boot_l[:, i].std(),
                    "observed_hack_rate": (r.hacked[ridx == i].mean() if n[i] else np.nan),
                    "band_modes": K, "residual_band": Kr, "bootstrap_draws": DRAWS})
        rows.append(row)
    out = pd.DataFrame(rows)
    out.to_csv(DATA / "next_conditions.csv", index=False)
    print(out.drop(columns=["band_modes", "residual_band", "bootstrap_draws"]).to_string())
    print(f"nodes {N} measured {len(meas)} S0 {len(S0)} candidates {len(cand)} band {K} residual band {Kr}")


if __name__ == "__main__":
    main()
