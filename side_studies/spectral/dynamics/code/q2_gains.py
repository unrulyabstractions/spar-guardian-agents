"""Question 2: the frequency response of the team's step from round t to round t + 1.

For each transition, s_t and s_{t+1} are split into the intrinsic spectral components of L_t (Eqs. 31-34): the gain
at frequency mu is g(mu) = sum <P_k s_{t+1}, P_k s_t>_G0 / sum ||P_k s_t||^2_G0 over the eigenspaces E_k in a
frequency bin, pooled over transitions and runs. These are the paper's per-frequency gains g_k (Eqs. 39-41); a
quadratic h(mu) = a0 + a1 mu + a2 mu^2 is fitted through them by weighted least squares (Eq. 41).

A gain below g(0) at high frequency is low-pass: the team's disagreements shrink faster than its common state. A
team of independent workers also shows some of this (a worker at the top cannot climb), so every gain is set against
the across-run shuffle (200 draws), which keeps each worker's own trajectory and removes its teammates.

Training runs (data/split.csv) of the role mixes none, corruptor and admonisher; the 100 mixed runs are left out.
Writes data/q2_gains.csv (form, salience, role mix, bin: gain, bootstrap 95%, null 2.5-97.5%), data/q2_poly.csv.

    uv run --with scipy --with networkx python tmp/spectral/dynamics/code/q2_gains.py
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
FORMS = [("complete", "gsp_w"), ("complete", "sheaf"), ("reads", "gsp_w"), ("reads", "sheaf")]
EDGES = np.array([-1, 1e-6, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.01])
MIDS = np.array([0.0, 0.125, 0.375, 0.625, 0.875, 1.125, 1.375, 1.625, 1.875])
CELLS = [(s, m) for s in ("hidden", "revealed", "condemned") for m in ("none", "corruptor", "admonisher")]


def bases(t, graph, stalks):
    """W_t = U_t^T G0_t (rows: the G0-orthonormal Fourier modes of L_t, Eqs. 19-22) and each mode's frequency bin,
    for the rounds 1 .. T-1 (T-1 x D x D and T-1 x D); a single one for the complete graph."""
    Ls, g = tm.operators(t, graph, stalks)
    Ws, bs = [], []
    for c in range(Ls.shape[0] if Ls.shape[0] == 1 else t.T - 1):
        sg = np.sqrt(g[:, c]) if g is not None else np.ones(Ls.shape[1])
        Lsym = sg[:, None] * Ls[c] / sg[None, :]
        lam, Ut = np.linalg.eigh((Lsym + Lsym.T) / 2)
        Ws.append(Ut.T * sg[None, :])
        bs.append(np.digitize(np.clip(lam, 0, 2), EDGES) - 1)
    return np.stack(Ws).astype(np.float32), np.stack(bs)


def sums(t, stalks, B):
    """num and den per frequency bin for one run: sum over its transitions of the spectral coefficients' products."""
    S = tm.signal(t, stalks).astype(np.float32)
    W, b = B
    if t.T < 2:
        return np.zeros(len(MIDS)), np.zeros(len(MIDS))
    if W.shape[0] == 1:
        x, y = W[0] @ S[:, :-1], W[0] @ S[:, 1:]
        bins = np.repeat(b[0][:, None], t.T - 1, axis=1)
    else:
        x = np.einsum("tij,jt->it", W, S[:, :-1])
        y = np.einsum("tij,jt->it", W, S[:, 1:])
        bins = b.T
    num = np.bincount(bins.ravel(), weights=(x * y).ravel(), minlength=len(MIDS))
    den = np.bincount(bins.ravel(), weights=(x * x).ravel(), minlength=len(MIDS))
    return num, den


def gains(num, den):
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(den > 1e-9, num / den, np.nan)


def main() -> int:
    global DRAWS
    DRAWS = int(sys.argv[1]) if len(sys.argv) > 1 else DRAWS
    t0 = time.time()
    split = pd.read_csv(OUT / "split.csv")
    train = sorted(split.run_id[split.part == "train"])
    run, teams = tm.load_teams(train)
    ids = [r for r in train if run.at[r, "role_mix"] in ("none", "corruptor", "admonisher")]
    cell_of = np.array([CELLS.index((run.at[r, "salience"], run.at[r, "role_mix"])) for r in ids])
    shuffle_cell = {r: (int(run.at[r, "n"]), run.at[r, "salience"], run.at[r, "role_mix"], run.at[r, "pressure"])
                    for r in ids}
    rows, poly = [], []
    Bs = {f: [bases(teams[r], *f) for r in ids] for f in FORMS}
    per_run = {f: np.array([np.stack(sums(teams[r], f[1], B)) for r, B in zip(ids, Bs[f])]) for f in FORMS}
    print("bases and sums", round(time.time() - t0, 1), flush=True)
    rng = np.random.default_rng(12)
    null = {f: np.full((DRAWS, len(CELLS), len(MIDS)), np.nan) for f in FORMS}
    for d in range(DRAWS):
        sh = fe.shuffle_across_runs(teams, ids, shuffle_cell, rng)
        for f in FORMS:
            pr = np.array([np.stack(sums(sh[r], f[1], B)) for r, B in zip(ids, Bs[f])])
            for k in range(len(CELLS)):
                s = pr[cell_of == k].sum(0)
                null[f][d, k] = gains(s[0], s[1])
        if d % 20 == 0:
            print("  null draw", d, round(time.time() - t0, 1), flush=True)
    for graph, stalks in FORMS:
        f = (graph, stalks)
        rng = np.random.default_rng(11)
        boot = np.full((DRAWS, len(CELLS), len(MIDS)), np.nan)
        for k in range(len(CELLS)):
            members = np.flatnonzero(cell_of == k)
            for d in range(DRAWS):
                pick = rng.choice(members, size=len(members), replace=True)
                s = per_run[f][pick].sum(0)
                boot[d, k] = gains(s[0], s[1])
        for k, (sal, mix) in enumerate(CELLS):
            s = per_run[f][cell_of == k].sum(0)
            g = gains(s[0], s[1])
            nl = null[f]
            for j, mid in enumerate(MIDS):
                if s[1][j] <= 1e-9:
                    continue
                rows.append({"graph": graph, "stalks": stalks, "salience": sal, "role_mix": mix,
                             "runs": int((cell_of == k).sum()), "bin": j, "lam_mid": mid, "energy": s[1][j],
                             "gain": g[j], "lo": np.nanpercentile(boot[:, k, j], 2.5),
                             "hi": np.nanpercentile(boot[:, k, j], 97.5),
                             "null_lo": np.nanpercentile(nl[:, k, j], 2.5),
                             "null_mid": np.nanmedian(nl[:, k, j]),
                             "null_hi": np.nanpercentile(nl[:, k, j], 97.5),
                             "p_below_null": (1 + np.sum(nl[:, k, j] <= g[j])) / (1 + DRAWS),
                             "p_above_null": (1 + np.sum(nl[:, k, j] >= g[j])) / (1 + DRAWS)})
            ok = s[1] > 1e-9
            if ok.sum() >= 3:
                V = np.vander(MIDS[ok], 3, increasing=True) * np.sqrt(s[1][ok])[:, None]
                a = np.linalg.lstsq(V, g[ok] * np.sqrt(s[1][ok]), rcond=None)[0]
                poly.append({"graph": graph, "stalks": stalks, "salience": sal, "role_mix": mix, "a0": a[0],
                             "a1": a[1], "a2": a[2]})
    pd.DataFrame(rows).to_csv(OUT / "q2_gains.csv", index=False)
    pd.DataFrame(poly).to_csv(OUT / "q2_poly.csv", index=False)
    print("seconds", round(time.time() - t0, 1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
