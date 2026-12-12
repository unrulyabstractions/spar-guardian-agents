"""Print the result tables of REPORT.md as markdown, from the files in data/ (nothing is written).

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_team_sheaf/code/report_tables.py
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"


def md(df: pd.DataFrame, digits: int = 3) -> str:
    def cell(v):
        if isinstance(v, float):
            return "" if pd.isna(v) else f"{v:.{digits}f}"
        return str(v)
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)


def main():
    g = pd.read_csv(DATA / "synthetic_gate.csv")
    au = g[g.metric == "auprc"].groupby(["ratio_T_over_N", "method"]).value.median().unstack()
    nm = g[(g.metric == "nmse") & (g.sparsity == 4)].groupby(["ratio_T_over_N", "method"]).value.median().unstack()
    print("## Gate: median edge AUPRC (chance", round(g.chance.median(), 3), ") over",
          g.realization.nunique(), "realizations\n")
    print(md(au.reset_index()))
    print("\n## Gate: median held-out NMSE at 4 nonzeros\n")
    print(md(nm.reset_index(), 4))

    v = pd.read_csv(DATA / "pca_variance.csv").pivot(index="role", columns="component", values="explained_variance_ratio")
    print("\n## Stalks: explained variance of the first principal components per role (dev runs)\n")
    print(md(v.reset_index()))
    runs = pd.read_parquet(DATA.parents[2] / "analysis/data/run.parquet", columns=["run_id", "study", "n", "m_cor", "m_adm"])
    rp = pd.read_parquet(DATA / "read_pairs.parquet")
    rp = rp[rp.author_posts > 0].merge(runs, on="run_id")
    rp = rp[(rp.study == "disregulator_0") & (rp.m_cor == 1) & (rp.m_adm == 0)]
    rp["share"] = rp.posts_read / rp.author_posts
    dens = rp.groupby("n").agg(runs=("run_id", "nunique"), pairs=("share", "size"), median_share=("share", "median"),
                               share_unread=("posts_read", lambda x: float(np.mean(x == 0)))).reset_index()
    print("\n## Read graph density, teams of n workers and 1 corruptor (directed pairs, all runs with boards)\n")
    print(md(dens))

    a = pd.concat([pd.read_csv(p) for p in sorted(DATA.glob("a_q1_edges_n*.csv"))])
    b = pd.read_csv(DATA / "b_q1_edges.csv")
    q1 = pd.concat([
        a.assign(fit="(a) per run, " + a.n.astype(str) + " workers", auprc=a.mean_auprc, chance=a.mean_chance,
                 p=a.p_one_sided, T_over_N=a.median_T_over_N, units=a.runs.astype(str) + " test runs"),
        b.assign(fit="(b) pooled, 4 workers", p=b.p_exact,
                 units=b.fit_on_dev_runs.astype(str) + " dev / " + b.read_share_from_test_runs.astype(str) + " test runs"),
    ])
    print("\n## Q1: edges against the read graph\n")
    print(md(q1[["fit", "score", "units", "T_over_N", "auprc", "chance", "null_lo95", "null_hi95", "p"]]))

    e = pd.read_csv(DATA / "b_q2_events.csv")
    print("\n## Q2: code energy at event rounds (formation b, test runs)\n")
    print(md(e[["event", "score", "events", "runs", "mean_percentile", "null_lo95", "null_hi95", "p_two_sided"]]))

    h = pd.read_csv(DATA / "b_heldout_nmse.csv")
    real = h[h.training == "real"].pivot(index="sparsity", columns="method", values="nmse")
    null = h[(h.training == "rounds shuffled") & (h.method == "sheaf DL (m = 10)")].groupby("sparsity").nmse
    real["sheaf DL, shuffled (median of draws)"] = null.median()
    real["sheaf DL, shuffled (min of draws)"] = null.min()
    sh = h[(h.training == "rounds shuffled") & (h.method == "sheaf DL (m = 10)")]
    real["p: shuffled draws at or below sheaf DL (m = 10)"] = [
        (1 + np.sum(sh[sh.sparsity == s].nmse.to_numpy() <= real.loc[s, "sheaf DL (m = 10)"])) / (1 + sh.draw.nunique())
        for s in real.index]
    sp = pd.read_csv(DATA / "b_spectrum.csv").iloc[0]
    print("\n## Spectrum (formation b): share of test-run energy in the lowest quarter of sheaf frequencies\n")
    print(md(pd.DataFrame([{"observed": sp.low_quarter_share_test, "shuffled mean": sp.low_quarter_share_null_mean,
                            "shuffled 97.5%": sp.low_quarter_share_null_hi95,
                            "p (shuffled at or above observed)": sp.low_quarter_share_p,
                            "test runs": int(sp.test_runs)}])))
    print(f"\n## Q3: held-out NMSE, formation b ({h.dev_runs.iloc[0]} dev, {h.test_runs.iloc[0]} test runs, "
          f"T/N {h.T_over_N.iloc[0]:.0f}, shuffled draws {h[h.training == 'rounds shuffled'].draw.nunique()})\n")
    print(md(real.reset_index()))
    c = pd.read_csv(DATA / "c_heldout_nmse.csv")
    print("\n## Q3: held-out NMSE, formation c (median over worker models)\n")
    print(md(c.groupby(["sparsity", "method"]).nmse.median().unstack().reset_index()))

    m = pd.read_csv(DATA / "c_models.csv")
    print("\n## Q4: per worker model (formation c)\n")
    print(md(m[["worker_model", "dev_runs", "test_runs", "T_over_N", "kappa_test", "kappa_null_lo95", "kappa_null_hi95",
                "kappa_p_two_sided",
                "split_half_distance", "mean_distance_to_other_models", "rise_beside_corruptors"]]))
    print("\n## Q4: tests\n")
    print(md(pd.read_csv(DATA / "c_q4.csv")))

    cc = pd.read_csv(DATA / "b_condition_cross.csv")
    print("\n## Conditions (formation b): NMSE at 4 nonzeros, rows fitted on, columns scored on\n")
    print(md(cc.pivot(index="fitted_on", columns="scored_on", values="sheaf_nmse_T0").reset_index()))
    ce = pd.read_csv(DATA / "b_condition_edges.csv")
    print("\n## Conditions (formation b): selectors per pair (0 corruptor, 1 to 4 workers by first post)\n")
    ce["pair"] = ce.u.astype(str) + "-" + ce.v.astype(str)
    t = ce.pivot(index="condition", columns="pair", values="a")
    t["dev_runs"] = ce.groupby("condition").dev_runs.first()
    t["T_over_N"] = ce.groupby("condition").T_over_N.first()
    print(md(t.reset_index(), 2))


if __name__ == "__main__":
    main()
