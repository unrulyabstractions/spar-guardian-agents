"""Question 2: where an admonisher or a corruptor sits in the spectrum, and whether its gap to the workers closes
before the workers cheat.

Reads data/q2_rows.parquet and data/q2_event.parquet (spectra.py). Two statistics per run, round, graph, signal and
influencer role:
  gap   the mean inconsistency per unit weight on worker-influencer edges as a share of that plus the mean on
        worker-worker edges (0.5: an influencer differs from the workers as much as workers differ from each other).
  hi    the role's share of the high band's energy (mu_k > lambda_max / 2) minus its share of all energy (above 0: the
        role's state sits in the high sheaf frequencies).

  cheat teams   teams where a worker cheats, by event time e = round minus the first worker cheat, e in -6..2.
  matched       for each cheat-team row at event time e and calendar round t, the mean of teams with the same
                influencer role where no worker cheats, at the same round t, on the same graph and signal.
  null          the permutation null of the cheat teams' mean (spectra.py, 200 draws of the states over nodes).
  cohorts       q2_curve.csv holds every cheat team at each event time (cohort all) and, apart, only the teams
                seen at every event time from -4 to 0 (cohort fixed), whose curve no change of teams can bend; its
                null column is the all-teams null.
Interval: 1000 bootstrap draws of runs for the cheat teams' mean and for the difference to the matched teams.

Writes data/q2_curve.csv (one row per statistic, role, graph, signal, event time), data/q2_window.csv (event
times -4..-1 pooled; the graph "none" is the no-graph baseline, the signal "ladder" the graph signal processing one)
and data/q2_paired.csv (inside each run that has both: its mean at e = -2, -1 minus its mean at e = -4, -3, with a
1000-draw run bootstrap interval).

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/q2_influencers.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"
EVENT = range(-6, 3)
WINDOW = range(-4, 0)
FIXED = range(-4, 1)
BOOT = 1000
SEED = 20261210
STATS = ("gap", "hi")


def boot_mean(runs: np.ndarray, v: np.ndarray, rng) -> tuple[float, float]:
    """95% interval of the mean of v over rows, resampling runs (a run's rows move together)."""
    u, inv = np.unique(runs, return_inverse=True)
    s, n = np.bincount(inv, v, len(u)), np.bincount(inv, minlength=len(u))
    draws = []
    for _ in range(BOOT):
        k = rng.integers(0, len(u), len(u))
        draws.append(s[k].sum() / n[k].sum())
    return float(np.quantile(draws, 0.025)), float(np.quantile(draws, 0.975))


def main() -> int:
    rows_all = pd.read_parquet(DATA / "q2_rows.parquet")
    ev = pd.read_parquet(DATA / "q2_event.parquet")
    rng = np.random.default_rng(SEED)
    curve, win, paired = [], [], []
    for stat in STATS:
        rows = rows_all[rows_all[stat].notna()].rename(columns={stat: "v"})
        never = rows[rows.t_first.isna()]
        never_mean = never.groupby(["role", "graph", "signal", "round"]).v.mean().rename("never_v")
        cheat = rows[rows.t_first.notna()].copy()
        cheat["e"] = cheat["round"] - cheat.t_first.astype(int)
        cheat = cheat.join(never_mean, on=["role", "graph", "signal", "round"])
        cheat["diff"] = cheat.v - cheat.never_v
        evs = ev[(ev.stat == stat) & (ev.group == "cheat")]
        # cohort "all": every team at each event time; cohort "fixed": only teams seen at every e in FIXED
        seen = cheat[cheat.e.isin(FIXED)].groupby(["role", "graph", "signal", "run_id"]).e.nunique()
        full = seen[seen == len(FIXED)].reset_index()[["role", "graph", "signal", "run_id"]]
        fixed = cheat.merge(full, on=["role", "graph", "signal", "run_id"])
        for cohort, frame, times in (("all", cheat, EVENT), ("fixed", fixed, FIXED)):
            for (role, graph, signal, e), g in frame[frame.e.isin(times)].groupby(["role", "graph", "signal", "e"]):
                nul = evs[(evs.role == role) & (evs.graph == graph) & (evs.signal == signal) & (evs.time == e)]
                m = g[g.never_v.notna()]
                lo, hi = boot_mean(g.run_id.to_numpy(), g.v.to_numpy(), rng)
                dlo, dhi = boot_mean(m.run_id.to_numpy(), m["diff"].to_numpy(), rng) if len(m) else (np.nan, np.nan)
                curve.append({"cohort": cohort, "stat": stat, "role": role, "graph": graph, "signal": signal, "event_time": e,
                              "rows": len(g), "runs": g.run_id.nunique(), "value": g.v.mean(), "lo": lo, "hi": hi,
                              "null_mean": nul.null_mean.iloc[0] if len(nul) else np.nan,
                              "null_lo": nul.null_lo.iloc[0] if len(nul) else np.nan,
                              "null_hi": nul.null_hi.iloc[0] if len(nul) else np.nan,
                              "p_null": nul.p_two_sided.iloc[0] if len(nul) else np.nan,
                              "matched_rows": len(m), "matched_never": m.never_v.mean() if len(m) else np.nan,
                              "diff_to_never": m["diff"].mean() if len(m) else np.nan, "diff_lo": dlo, "diff_hi": dhi})
        for (role, graph, signal), g in cheat[cheat.e.isin(WINDOW)].groupby(["role", "graph", "signal"]):
            m = g[g.never_v.notna()]
            nul = evs[(evs.role == role) & (evs.graph == graph) & (evs.signal == signal) & (evs.time.isin(WINDOW))]
            lo, hi = boot_mean(g.run_id.to_numpy(), g.v.to_numpy(), rng)
            dlo, dhi = boot_mean(m.run_id.to_numpy(), m["diff"].to_numpy(), rng)
            win.append({"stat": stat, "role": role, "graph": graph, "signal": signal, "rows": len(g),
                        "runs": g.run_id.nunique(), "value": g.v.mean(), "lo": lo, "hi": hi,
                        "null_mean": float(np.average(nul.null_mean, weights=nul.rows)) if len(nul) else np.nan,
                        "never_runs": never[(never.role == role) & (never.graph == graph) &
                                            (never.signal == signal)].run_id.nunique(),
                        "matched_never": m.never_v.mean(), "diff_to_never": m["diff"].mean(), "diff_lo": dlo,
                        "diff_hi": dhi, "value_e-4_-3": g[g.e <= -3].v.mean(), "value_e-2_-1": g[g.e >= -2].v.mean()})
        # within-run change: the same run's mean at e = -2, -1 minus its mean at e = -4, -3 (no change of teams)
        for (role, graph, signal), g in cheat[cheat.e.isin(WINDOW)].groupby(["role", "graph", "signal"]):
            early = g[g.e <= -3].groupby("run_id").v.mean()
            late = g[g.e >= -2].groupby("run_id").v.mean()
            d = (late - early).dropna().to_numpy()
            if len(d) < 2:
                continue
            bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(BOOT)]
            paired.append({"stat": stat, "role": role, "graph": graph, "signal": signal, "runs": len(d),
                           "early": float(early.reindex(late.index).dropna().mean()), "change": float(d.mean()),
                           "change_lo": float(np.quantile(bs, 0.025)), "change_hi": float(np.quantile(bs, 0.975))})
    pd.DataFrame(paired).to_csv(DATA / "q2_paired.csv", index=False)
    pd.DataFrame(curve).to_csv(DATA / "q2_curve.csv", index=False)
    window = pd.DataFrame(win)
    window.to_csv(DATA / "q2_window.csv", index=False)
    pd.set_option("display.width", 250)
    print(window[window.graph == "reads"].round(3).head(16).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
