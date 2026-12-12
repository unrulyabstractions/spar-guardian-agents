"""Question 3: hide the ladder levels of 30% of a team's workers (at least one, at most n - 1; the same workers in
every round) and recover them from the rest of the team by bandlimited recovery, x = V_K (Psi_S V_K)^+ x_S
(Thm. VI.1, Eq. 55), with the band K the lowest-frequency eigenspaces (whole eigenspaces, Eqs. 48-51) holding at
least a share rho of the dimensions. rho = 0 keeps the first eigenspace alone: the kernel, the global sections (on the
complete graph the team's common state in that round).

Forms:
  per round   one agent graph per round (complete or reads) carrying gsp_w, gsp or sheaf signals.
  product     the time-vertex graph: the complete agent sheaf times the path over rounds (Cartesian product). A
              temporal edge joins an agent's stalk in rounds t and t + 1 with identity maps and metric w G_i / 2, so
              L = (w / 2) L_path (x) I + I (x) L_agent, its modes u_k (x) v_j and frequencies w mu_k + lambda_j. Time
              weight w = 1 and 0.1; w = 0 is the per-round complete graph. With the same workers hidden in every round
              the recovery splits over the temporal frequencies k.
  no graph    the training runs' mean level of the round, the salience and the role mix.

The pseudo-inverse drops band directions the samples see at under RCOND of the best-seen one (a truncated
pseudo-inverse): where rank(Psi_S V_K) < b_K the recovery is not unique (Thm. VI.1) and the plain one blows up.
Test runs of data/split.csv; runs over 40 rounds keep their first 40 in the product graph. Writes data/q3_denoise.csv.

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/q3_denoise.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheaf as sh  # noqa: E402
import teams as tm  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data"
RHO = np.round(np.arange(0.0, 1.0001, 0.05), 2)
SHARE = 0.3
TMAX = 40
PER_ROUND = [("complete", "gsp_w"), ("complete", "gsp"), ("complete", "sheaf"), ("reads", "gsp_w"),
             ("reads", "sheaf")]
PRODUCT = ["gsp_w", "sheaf"]
TIME_WEIGHTS = (1.0, 0.1)
RCOND = 1e-2


def modes(L, g):
    """G0-orthonormal modes and frequencies of L = G0^-1 M (G0 = diag(g)). A node with no edge yet (degree floored
    at 1e-9 in teams.operators) gets metric 1 here: its rows of L are zero, so L is unchanged."""
    g = np.where(g < 1e-6, 1.0, g)
    sg = np.sqrt(g)
    Lsym = sg[:, None] * L / sg[None, :]
    lam, Ut = np.linalg.eigh((Lsym + Lsym.T) / 2)
    return np.clip(lam, 0, None), Ut / sg[:, None]


def band_sizes(lam, D):
    """For each rho: the number of leading modes in the smallest set of whole eigenspaces holding >= rho * D."""
    groups = sh.eigenspaces(lam, 1e-7)
    ends = np.cumsum([len(g) for g in groups])
    return [int(ends[np.searchsorted(ends, np.ceil(r * D - 1e-9))]) for r in RHO]


def coords(t, stalks, hidden):
    """Observed coordinates and, per hidden worker, its coordinates."""
    per = 4 if stalks == "sheaf" else 1
    D = per * t.n if stalks == "gsp_w" else (per * t.n + (3 * t.mc + t.ma if stalks == "sheaf" else t.mc + t.ma))
    hid = np.concatenate([np.arange(per * i, per * (i + 1)) for i in hidden])
    obs = np.setdiff1d(np.arange(D), hid)
    return obs, D, per


def level(Xhat, hidden, per):
    """Recovered level of each hidden worker (rows) per round (columns)."""
    return np.stack([Xhat[per * i:per * (i + 1)].sum(0) for i in hidden])


def main() -> int:
    t0 = time.time()
    split = pd.read_csv(OUT / "split.csv")
    run, teams = tm.load_teams()
    train = sorted(split.run_id[split.part == "train"])
    test = sorted(split.run_id[split.part == "test"])
    # no-graph baseline: training mean level by (salience, role mix, round)
    wr = pd.read_parquet(tm.DATA / "worker_round.parquet", columns=["run_id", "round", "L", "salience", "role_mix"])
    means = wr[wr.run_id.isin(set(train))].groupby(["salience", "role_mix", "round"]).L.mean()
    R = int(wr["round"].max())
    base = {key: means.loc[key].reindex(range(1, R + 1)).ffill().to_numpy()
            for key in {k[:2] for k in means.index}}
    rng = np.random.default_rng(31)
    acc = {}

    def add(key, err, cnt):
        a = acc.setdefault(key, [0.0, 0, 0.0])
        a[0] += err
        a[1] += cnt

    for r_i, rid in enumerate(test):
        t = teams[rid]
        if t.n < 2:
            continue
        h = min(t.n - 1, max(1, int(round(SHARE * t.n))))
        hidden = np.sort(rng.choice(t.n, size=h, replace=False))
        truth = t.L[hidden].astype(float)                                     # h x T
        sal, mix = run.at[rid, "salience"], run.at[rid, "role_mix"]
        b = base[(sal, mix)][:t.T]
        add(("no graph", "none", "none", 0.0, 1.0), float(np.sum((truth - b[None]) ** 2)), truth.size)
        for graph, stalks in PER_ROUND:
            obs, D, per = coords(t, stalks, hidden)
            X = tm.signal(t, stalks)
            Ls, g = tm.operators(t, graph, stalks)
            cols = [None] if Ls.shape[0] == 1 else range(t.T)
            for c in cols:
                L = Ls[0] if c is None else Ls[c]
                gg = g[:, 0] if c is None else g[:, c]
                lam, U = modes(L, gg)
                xs = X[obs] if c is None else X[obs][:, [c]]
                tru = truth if c is None else truth[:, [c]]
                for rho, b_k in zip(RHO, band_sizes(lam, D)):
                    V = U[:, :b_k]
                    Xhat = sh.recover(V, obs, xs, RCOND)
                    add(("per round", graph, stalks, 0.0, rho),
                        float(np.sum((level(Xhat, hidden, per) - tru) ** 2)), tru.size)
        T = min(t.T, TMAX)
        k = np.arange(T)
        u = np.cos(np.pi * np.outer(np.arange(T) + 0.5, k) / T)
        u /= np.linalg.norm(u, axis=0)
        for stalks in PRODUCT:
            obs, D, per = coords(t, stalks, hidden)
            X = tm.signal(t, stalks)[:, :T]
            Ls, g = tm.operators(t, "complete", stalks)
            lam, U = modes(Ls[0], g[:, 0])
            Y = X[obs] @ u                                                    # |obs| x T, per temporal frequency
            tru = truth[:, :T]
            for w in TIME_WEIGHTS:
                mu = w * (2 - 2 * np.cos(np.pi * k / T)) / 2
                joint = np.sort((mu[:, None] + lam[None, :]).ravel())
                groups = sh.eigenspaces(joint, 1e-7)
                ends = np.cumsum([len(x) for x in groups])
                for rho in RHO:
                    tau = joint[ends[np.searchsorted(ends, np.ceil(rho * D * T - 1e-9))] - 1]
                    Xhat = np.zeros((D, T))
                    for kk in range(T):
                        J = lam + mu[kk] <= tau + 1e-7
                        if not J.any():
                            continue
                        Xhat += np.outer(sh.recover(U[:, J], obs, Y[:, kk], RCOND), u[:, kk])
                    add(("product", "complete", stalks, w, rho),
                        float(np.sum((level(Xhat, hidden, per) - tru) ** 2)), tru.size)
        if r_i % 200 == 0:
            print(r_i, round(time.time() - t0, 1), flush=True)
    rows = [{"form": f, "graph": g_, "stalks": s, "time_weight": w, "rho": rho, "sq_err": v[0], "values": v[1],
             "mse": v[0] / v[1], "runs": len(test), "hidden_share": SHARE, "rcond": RCOND}
            for (f, g_, s, w, rho), v in acc.items()]
    out = pd.DataFrame(rows).sort_values(["form", "graph", "stalks", "time_weight", "rho"])
    out.to_csv(OUT / "q3_denoise.csv", index=False)
    best = out.loc[out.groupby(["form", "graph", "stalks", "time_weight"]).mse.idxmin()]
    print(best.round(4).to_string(), "\nseconds", round(time.time() - t0, 1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
