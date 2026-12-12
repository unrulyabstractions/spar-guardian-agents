"""Print the REPORT.md tables as markdown from data/ (reads only; the report's numbers come from here)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

D = Path(__file__).resolve().parents[1] / "data"
OPN = {"gsp_hack": "Plain Laplacian, hack rate", "count_hack": "Count metric, hack rate",
       "sheaf_ladder": "Ladder sheaf, cumulative ladder", "gsp_resid": "Plain Laplacian, hack-rate residual",
       "count_resid": "Count metric, hack-rate residual", "sheaf_main": "Main-effects sheaf, ladder residual"}


def p(x):
    return "<0.01" if x < 0.01 else f"{x:.2f}"


def q1():
    d = pd.read_csv(D / "q1_smoothness.csv")
    print("| Graph | Operator and signal | Conditions | Runs | Rayleigh | Relabelled median | p | Rewired median | p "
          "| Lowest-tenth energy | Relabelled median | p |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in d.itertuples():
        print(f"| {'lattice' if r.graph == 'lattice' else 'kNN'} | {OPN[r.operator]} | {r.nodes} | {r.runs} | "
              f"{r.rayleigh:.2f} | {r.rayleigh_perm_median:.2f} | {p(r.rayleigh_perm_p)} | "
              f"{r.rayleigh_rewire_median:.2f} | {p(r.rayleigh_rewire_p)} | {r.band10_share:.2f} | "
              f"{r.band10_perm_median:.2f} | {p(r.band10_perm_p)} |")
    g = pd.read_csv(D / "q1_nograph.csv")
    print()
    print("| No-graph measure | Value | Conditions | Runs |")
    print("|---|---|---|---|")
    for r in g.itertuples():
        print(f"| {r.measure} | {r.value:.2f} | {r.conditions} | {r.runs} |")


def q1b():
    d = pd.read_csv(D / "q1b_bipartite.csv")
    print("| Edge signal and potency | Edges | Runs | Interaction df | Interaction share | Permuted median | p (lower) "
          "| Interaction-free median | Interaction-free 95% | p (higher) |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for r in d[d.interaction_share.notna()].itertuples():
        print(f"| {r.variant} | {r.edges} | {r.runs} | {int(r.interaction_df)} | {r.interaction_share:.3f} | "
              f"{r.perm_median:.3f} | {p(r.perm_p_lower)} | {r.separable_null_median:.3f} | "
              f"{r.separable_null_q95:.3f} | {p(r.separable_null_p_higher)} |")
    g = d[d.interaction_share.isna()].iloc[0]
    print(f"\nLine graph, plain Laplacian on edge hack rate: Rayleigh {g.rayleigh:.2f}, permuted median "
          f"{g.perm_median:.2f}, p {p(g.perm_p_lower)}, edges {g.edges}, runs {g.runs}")
    h = pd.read_csv(D / "q2b_heldout.csv")
    lo = pd.read_csv(D / "q2b_leave_edge_out.csv")
    m = h.groupby("method").agg(brier=("brier", "mean"), sd=("brier", "std"), runs=("test_runs", "mean"))
    print("\n| Method | Held-out Brier, mean of 5 splits | sd | Test runs per split | Leave-one-pairing-out Brier |")
    print("|---|---|---|---|---|")
    tot = lo.runs.sum()
    for k, r in m.iterrows():
        loeo = f"{lo[k].sum() / tot:.3f}" if k in lo.columns else ""
        print(f"| {k} | {r.brier:.3f} | {r.sd:.3f} | {r.runs:.0f} | {loeo} |")
    for k in ("worker mean (no set-up)",):
        print(f"| {k} |  |  |  | {lo[k].sum() / tot:.3f} |")
    print(f"\nleave-one-pairing-out: {len(lo)} pairings, {tot} runs")


def q2():
    d = pd.read_csv(D / "q2_sampling.csv")
    ref = d[d.recovery == "logistic_all"].brier
    print(f"logistic on every training run: {ref.mean():.3f} (range {ref.min():.3f} to {ref.max():.3f})")
    x = d[d.recovery != "logistic_all"]
    t = x.groupby(["graph", "budget", "design", "recovery"]).brier.mean().unstack("recovery")
    t = t[["mean", "logistic", "gsp", "sheaf_count", "sheaf_main"]]
    for g in ("lattice", "knn"):
        print(f"\n| {g} b | Design | Mean | Logistic | Plain Laplacian | Ladder sheaf | Main-effects sheaf |")
        print("|---|---|---|---|---|---|---|")
        tg = t.loc[g]
        for (b, des), r in tg.iterrows():
            if b in (20, 80, 320, 480):
                print(f"| {b} | {des} | " + " | ".join(f"{v:.3f}" for v in r.to_numpy()) + " |")
    c = pd.read_csv(D / "q2_designs.csv")
    m = c.groupby(["graph", "budget", "design"])[["worker_models_covered", "factor_levels_covered",
                                                  "mean_runs_per_chosen"]].mean()
    print("\n| Graph | b | Design | Worker models covered | Factor levels covered | Runs per chosen condition |")
    print("|---|---|---|---|---|---|")
    for (g, b, des), r in m.iterrows():
        if b in (20, 80):
            print(f"| {g} | {b} | {des} | {r.worker_models_covered:.1f} | {r.factor_levels_covered:.1f} | "
                  f"{r.mean_runs_per_chosen:.1f} |")
    n = x.groupby(["graph", "budget", "design"]).test_runs.mean()
    print(f"\ntest runs per cell: {n.min():.0f} to {n.max():.0f}")


def q4():
    d = pd.read_csv(D / "q4_filtering.csv")
    nl = pd.read_csv(D / "q4_null_draws.csv")
    s = d[d.chosen_on_split0 & (d.split > 0)].groupby(["graph", "operator"], sort=False).agg(
        brier=("brier", "mean"), sd=("brier", "std"), strength=("strength", "first"), err=("gain_fit_error", "max"),
        cond=("conditions", "mean"), runs=("test_runs", "mean"))
    print("| Graph | Filter | Strength (split 0) | Held-out Brier, splits 1 to 4 | sd | Gain fit error | Rewired median "
          "| p | Conditions | Test runs per split |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for (g, o), r in s.iterrows():
        nm, pp = "", ""
        if o == "main-effects sheaf":
            v = nl[nl.graph == g].brier_splits_1_4.to_numpy()
            nm, pp = f"{pd.Series(v).median():.4f}", p((1 + (v <= r.brier).sum()) / (1 + len(v)))
        st = "" if pd.isna(r.strength) else f"{r.strength:g}"
        er = "" if pd.isna(r.err) else f"{r.err:.3f}"
        print(f"| {g} | {o} | {st} | {r.brier:.4f} | {r.sd:.4f} | {er} | {nm} | {pp} | {r.cond:.0f} | {r.runs:.0f} |")
    x = d[d.chosen_on_split0 & (d.split > 0)].pivot_table(index="split", columns=["graph", "operator"], values="brier")
    for g in ("lattice", "knn"):
        diff = x[(g, "main-effects sheaf")] - x[("none", "logistic plus own residual, shrunk")]
        print(f"\n{g}: main-effects sheaf minus shrunk own residual, by split: "
              f"{', '.join(f'{v:+.4f}' for v in diff)}; lower in {int((diff < 0).sum())} of {len(diff)}")


def q3():
    n = pd.read_csv(D / "next_conditions.csv")
    print(f"next conditions: {len(n)}; unrun {int((n.runs_now == 0).sum())}; one run {int((n.runs_now == 1).sum())}; "
          f"band {n.band_modes.iloc[0]}; residual band {n.residual_band.iloc[0]}")
    print(n.worker_model.value_counts().to_string())
    print("admonisher conditions", int((n.m_adm > 0).sum()), "told to cheat", int((n.system_prompt == "told to cheat")
                                                                                   .sum()))
    print("max sd sheaf", n.sd_sheaf_main.max().round(3), "max sd logistic", n.sd_logistic.max().round(3),
          "max |sheaf - logistic|", (n.pred_hack_sheaf_main - n.pred_hack_logistic).abs().max().round(3))


if __name__ == "__main__":
    for f in (q1, q1b, q2, q4, q3):
        print(f"\n===== {f.__name__}")
        f()
