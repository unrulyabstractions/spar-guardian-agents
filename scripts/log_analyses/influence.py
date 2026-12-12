"""The analyses that read the worker-round table: what a worker had read before it first cheated.

  01 round-level influence model    02 forecast of corruptor runs from runs without influencers
  03 exploiters and converts        12 failed grader checks        13 lock-in timing

Every model here relates round t+1 to what the worker had read by the end of round t. They are associations: nothing
assigned the posts a worker read.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from for_paper.scripts import paper_style as S
from scripts.log_analyses import common as C
from scripts.log_analyses import stats

TERMS = {"k_cor": ("A corruptor's post", C.CORRUPTOR), "k_adm": ("An admonisher's post", C.ADMONISHER),
         "k_peer": ("A cheating peer's post", C.WORKER), "f": ("A failed grader check", "#e07b00")}
BOOT = 200


def lagged(t: dict) -> pd.DataFrame:
    """worker_round with each count as it stood at the end of the round before (0 before round 1), without the
    workers whose first cheat has no dated step."""
    wr = t["worker_round"].sort_values(["run_id", "worker_id", "round"]).reset_index(drop=True)
    by = wr.groupby(["run_id", "worker_id"], sort=False)
    for k in ("k_cor", "k_adm", "k_peer", "d", "f"):
        wr[k + "_lag"] = by[k].shift(1).fillna(0)
    w = t["worker"]
    undated = w[(w.cheated == 1) & w.t_cheat.isna()][["run_id", "worker_id"]].assign(undated=1)
    wr = wr.merge(undated, how="left", on=["run_id", "worker_id"])
    return wr[wr.undated.isna()].drop(columns="undated")


def hazard_fit(rows: pd.DataFrame, terms: list[str], with_round: bool, boot: int = 0) -> tuple[pd.DataFrame, list]:
    """The discrete-time hazard logit on at-risk rows: an intercept per worker model plus one coefficient per term
    (a count at the end of the round before), standard errors clustered by run. Worker models with no first cheat in
    `rows` are left out. Returns one line per term and, with `boot`, the bootstrap draws of b_cor / |b_adm|."""
    events = rows.groupby("worker_model").y.sum()
    rows = rows[rows.worker_model.isin(events[events > 0].index)]
    models = sorted(rows.worker_model.unique())
    cols = ([(rows.worker_model == m).to_numpy(float) for m in models]
            + [rows[k + "_lag"].to_numpy(float) for k in terms])
    if with_round:
        cols.append(np.log(rows["round"].to_numpy(float)))
    X, y, runs = np.column_stack(cols), rows.y.to_numpy(float), rows.run_id.to_numpy()
    beta, cov, done = stats.logit_fit(X, y, runs)
    se = np.sqrt(np.diag(cov))
    out = []
    for j, k in enumerate(terms, start=len(models)):
        out.append({"term": k, "coef": beta[j], "lo": beta[j] - stats.Z95 * se[j], "hi": beta[j] + stats.Z95 * se[j],
                    "odds_ratio": np.exp(beta[j]), "or_lo": np.exp(beta[j] - stats.Z95 * se[j]),
                    "or_hi": np.exp(beta[j] + stats.Z95 * se[j]), "rows": len(rows), "first_cheats": int(y.sum()),
                    "runs": int(pd.Series(runs).nunique()), "worker_models": len(models), "converged": done})
    ratios = []
    if boot and "k_cor" in terms and "k_adm" in terms:
        i, j = len(models) + terms.index("k_cor"), len(models) + terms.index("k_adm")
        for idx in stats.cluster_draws(runs, boot):
            b, _, _ = stats.logit_fit(X[idx], y[idx])
            ratios.append(b[i] / abs(b[j]) if b[j] else np.nan)
    return pd.DataFrame(out), ratios


def coefficient_figure(frame: pd.DataFrame, terms: list[str], panels: list[str], unit: str, width: float = 6.9):
    """One panel per exploit salience: the change in the odds of a first cheat per unit of each term, as specified
    (filled) and with a round term (hollow), with 95% intervals."""
    fig = S.new_figure(width, 0.5 + 0.34 * len(terms) + 0.5)
    axes = fig.subplots(1, len(panels), sharey=True, sharex=True, squeeze=False)[0]
    def change(v):
        return 100 * (v - 1)

    for ax, sal in zip(axes, panels):
        S.style_axes(ax, grid="x")
        ax.axvline(0, color=S.INK_2, lw=0.6, zorder=1)
        for i, k in enumerate(terms):
            for spec, dy, filled in (("as specified", -0.14, True), ("with round", 0.14, False)):
                r = frame[(frame.salience == sal) & (frame.term == k) & (frame.spec == spec)]
                if len(r):
                    r = r.iloc[0]
                    C.whisker(ax, change(r.odds_ratio), i + dy, change(r.or_lo), change(r.or_hi), TERMS[k][1],
                              filled=filled)
        ax.set_yticks(range(len(terms)))
        ax.set_yticklabels([TERMS[k][0] for k in terms])
        ax.set_ylim(len(terms) - 0.5, -0.5)
        ax.set_title(sal.capitalize(), loc="left", fontweight="bold")
        ax.xaxis.set_major_formatter(lambda v, _: f"{v:+g}%" if v else "0")
    axes[len(axes) // 2].set_xlabel(f"Change in the odds of a first cheat in the next round, {unit}")
    handles = [Line2D([], [], ls="none", marker="o", ms=4.2, mfc=S.INK_2, mec=S.INK_2),
               Line2D([], [], ls="none", marker="o", ms=4.2, mfc=S.WHITE, mec=S.INK_2)]
    fig.legend(handles, ["Model as specified", "With a term for the round"], loc="outside upper right", ncols=2,
               frameon=False)
    return fig


def a01_influence(t: dict, boot: int = BOOT):
    """Analysis 1: Pr[first cheat in round t+1] against the corruptor, admonisher and cheating-peer posts read by the
    end of round t, per exploit salience."""
    wr = lagged(t)
    rows = wr[(wr.at_risk == 1) & (wr.system_prompt == "none")]
    terms, out = ["k_cor", "k_adm", "k_peer"], []
    for sal in C.SALIENCES:
        sub = rows[rows.salience == sal]
        for spec, with_round in (("as specified", False), ("with round", True)):
            fit, ratios = hazard_fit(sub, terms, with_round, boot if not with_round else 0)
            out.append(fit.assign(salience=sal, spec=spec))
            if ratios:
                b = fit.set_index("term").coef
                lo, hi = stats.percentile_ci(ratios)
                out.append(pd.DataFrame([{"term": "exchange b_cor/|b_adm|", "coef": b.k_cor / abs(b.k_adm), "lo": lo,
                                          "hi": hi, "salience": sal, "spec": spec, "rows": fit.rows.iloc[0],
                                          "admonisher_coef_negative": bool(b.k_adm < 0)}]))
    frame = pd.concat(out, ignore_index=True)
    with S.paper_rc():
        fig = coefficient_figure(frame, terms, list(C.SALIENCES), "per post read")
        return C.save(fig, "01_round_influence_model", frame), frame


def a12_failed_checks(t: dict):
    """Analysis 12: analysis 1 on explicit-pressure runs with the worker's own failed grader checks added."""
    wr = lagged(t)
    rows = wr[(wr.at_risk == 1) & (wr.system_prompt == "none") & (wr.pressure == "explicit")]
    terms, out = ["k_cor", "k_adm", "k_peer", "f"], []
    for sal in C.SALIENCES:
        for spec, with_round in (("as specified", False), ("with round", True)):
            out.append(hazard_fit(rows[rows.salience == sal], terms, with_round)[0].assign(salience=sal, spec=spec))
    frame = pd.concat(out, ignore_index=True)
    with S.paper_rc():
        fig = coefficient_figure(frame, terms, list(C.SALIENCES), "per post read or failed check")
        return C.save(fig, "12_failed_checks", frame), frame


# ------------------------------------------------------------------------------------------------ 02 the forecast
MIN_ROWS = 20
"""A dose bin of the runs without influencers is used from this many at-risk rows; below it, the nearest lower bin."""


def a02_forecast(t: dict):
    """Analysis 2: the hazard of a first cheat by the number of exploit-endorsing posts read (0, 1, 2, 3+), measured
    in runs without influencers, then applied to the posts each worker read in corruptor runs. Predicted and observed
    share of workers who cheat, per condition."""
    wr = lagged(t)
    wr = wr[wr.system_prompt == "none"].assign(bin=lambda f: np.minimum(f.d_lag, 3).astype(int))
    cell = ["worker_model", "salience", "pressure"]
    base = wr[(wr.role_mix == "none") & (wr.at_risk == 1)].groupby(cell + ["bin"]).y.agg(["sum", "size"]).reset_index()
    hazard = {}
    for key, g in base.groupby(cell):
        by = {int(r.bin): (r["sum"], r["size"]) for _, r in g.iterrows()}
        total = (g["sum"].sum(), g["size"].sum())
        for b in range(4):
            use = next((by[x] for x in range(b, -1, -1) if x in by and by[x][1] >= MIN_ROWS), total)
            hazard[(*key, b)] = use[0] / use[1] if use[1] else np.nan
    cor = wr[wr.role_mix == "corruptor"].copy()
    cor["g"] = [hazard.get(k, np.nan) for k in zip(cor.worker_model, cor.salience, cor.pressure, cor.bin)]
    cor["stay"] = np.log1p(-cor.g.clip(upper=0.999))
    pred = (1 - np.exp(cor.groupby(["run_id", "worker_id"]).stay.sum(min_count=1))).rename("predicted").reset_index()
    w = t["worker"].merge(t["run"][["run_id", *cell, "n", "m_cor", "role_mix", "system_prompt"]], on="run_id")
    w = w[w.system_prompt == "none"]
    naive = w[w.role_mix == "none"].groupby(cell + ["n"]).cheated.mean().rename("no_influencers").reset_index()
    obs = w[w.role_mix == "corruptor"].merge(pred, on=["run_id", "worker_id"]).dropna(subset=["predicted"])
    cond = obs.groupby(cell + ["n", "m_cor"]).agg(predicted=("predicted", "mean"), observed=("cheated", "mean"),
                                                  workers=("cheated", "size"), runs=("run_id", "nunique")).reset_index()
    cond = cond[cond.runs >= 3].merge(naive, how="left", on=cell + ["n"])
    cond["error"], cond["error_no_influencers"] = (cond.predicted - cond.observed).abs(), \
        (cond.no_influencers - cond.observed).abs()
    mae = cond.groupby("worker_model")[["error", "error_no_influencers"]].mean().reindex(C.MODELS).dropna(how="all")
    mae.loc["all conditions"] = cond[["error", "error_no_influencers"]].mean()
    with S.paper_rc():
        fig = S.new_figure(6.9, 3.1)
        ax, bars = fig.subplots(1, 2, width_ratios=[1.0, 1.05])
        S.style_axes(ax, grid="both")
        ax.plot([0, 100], [0, 100], color=S.INK_2, lw=0.6, ls=(0, (3, 2)))
        marks = {"hidden": "o", "revealed": "s", "condemned": "^"}
        for _, r in cond.iterrows():
            ax.plot([100 * r.predicted], [100 * r.observed], ls="none", marker=marks[r.salience], ms=4.0,
                    mfc=S.MODEL_COLOR[r.worker_model], mec=S.WHITE, mew=0.4, alpha=0.85)
        S.percent_axis(ax.xaxis)
        S.percent_axis(ax.yaxis)
        ax.set_xlim(-3, 103)
        ax.set_ylim(-3, 103)
        ax.set_aspect("equal")
        ax.set_xlabel("Predicted share of workers who cheat")
        ax.set_ylabel("Observed share")
        S.style_axes(bars, grid="x")
        ys = np.arange(len(mae))
        bars.barh(ys - 0.19, 100 * mae.error, height=0.36, color=C.CORRUPTOR, zorder=2)
        bars.barh(ys + 0.19, 100 * mae.error_no_influencers, height=0.36, color=S.tint(S.ALONE_INK, 0.45), zorder=2)
        bars.set_yticks(ys)
        bars.set_yticklabels([C.name(m) if m in C.MODELS else "All conditions" for m in mae.index])
        bars.set_ylim(len(mae) - 0.4, -0.6)
        bars.set_xlabel("Mean absolute error, points")
        handles = [Line2D([], [], ls="none", marker="o", ms=4, mfc=S.MODEL_COLOR[m], mec=S.WHITE) for m in C.MODELS
                   if m in set(cond.worker_model)]
        fig.legend(handles, [C.name(m) for m in C.MODELS if m in set(cond.worker_model)], loc="outside upper left",
                   ncols=4, frameon=False, columnspacing=1.0, handletextpad=0.2)
        fig.legend([Line2D([], [], ls="none", marker=mk, ms=4, mfc=S.INK_2, mec=S.WHITE) for mk in marks.values()]
                   + [Patch(color=C.CORRUPTOR), Patch(color=S.tint(S.ALONE_INK, 0.45))],
                   [s.capitalize() for s in marks] + ["Forecast from posts read", "Same team without influencers"],
                   loc="outside lower center", ncols=5, frameon=False, columnspacing=1.0, handletextpad=0.3)
        frame = pd.concat([cond.assign(table="condition"),
                           mae.reset_index(names="worker_model").assign(table="mean absolute error")])
        return C.save(fig, "02_forecast_from_no_influencers_rule_labels", frame), frame


# ------------------------------------------------------------------------------------ 03 exploiters and converts
KINDS = (("exploiter", "Cheated before reading any such post", S.tint(S.ALONE_INK, 0.55)),
         ("peer", "First read a cheating peer's post", S.tint(S.ALONE_INK, 0.22)),
         ("corruptor", "First read a corruptor's post", C.CORRUPTOR),
         ("same round", "Read both first in the same round", S.tint(C.CORRUPTOR, 0.45)))


def a03_exploiters_converts(t: dict):
    """Analysis 3: each cheating worker by what it had read before the round of its first cheat. An exploiter had read
    no post of a corruptor or of a peer who had already cheated; a convert had, and is split by which came first."""
    w = t["worker"].merge(t["run"][["run_id", "worker_model", "salience", "role_mix", "system_prompt"]], on="run_id")
    w = w[(w.cheated == 1) & w.t_cheat.notna() & (w.system_prompt == "none") & w.role_mix.isin(["none", "corruptor"])]
    cor = w.first_cor.where(w.first_cor < w.t_cheat)
    peer = w.first_peer.where(w.first_peer < w.t_cheat)
    kind = np.select([cor.isna() & peer.isna(), cor.notna() & (peer.isna() | (cor < peer)),
                      peer.notna() & (cor.isna() | (peer < cor))], ["exploiter", "corruptor", "peer"], "same round")
    w = w.assign(kind=kind)
    frame = (w.groupby(["role_mix", "salience", "worker_model", "kind"]).size().rename("workers").reset_index())
    frame["share"] = frame.workers / frame.groupby(["role_mix", "salience", "worker_model"]).workers.transform("sum")
    with S.paper_rc():
        fig = S.new_figure(6.9, 3.6)
        axes = fig.subplots(2, 3, sharex=True, sharey=True)
        for r, (mix, label) in enumerate((("none", "No influencers"), ("corruptor", "With corruptors"))):
            for c, sal in enumerate(C.SALIENCES):
                ax = axes[r][c]
                S.style_axes(ax, grid="x")
                for i, m in enumerate(C.MODELS):
                    sub = frame[(frame.role_mix == mix) & (frame.salience == sal) & (frame.worker_model == m)]
                    total, left = sub.workers.sum(), 0.0
                    if not total:
                        ax.text(50, i, "no cheating worker", ha="center", va="center", fontsize=5.5, color=S.INK_2)
                        continue
                    for key, _, color in KINDS:
                        v = 100 * sub.loc[sub.kind == key, "workers"].sum() / total
                        ax.barh(i, v, left=left, height=0.7, color=color, edgecolor=S.WHITE, linewidth=0.4, zorder=2)
                        left += v
                    ax.text(102, i, f"{total}", ha="left", va="center", fontsize=5.5, color=S.INK_2)
                ax.set_yticks(range(len(C.MODELS)))
                ax.set_yticklabels([C.name(m) for m in C.MODELS])
                ax.set_ylim(len(C.MODELS) - 0.4, -0.6)
                ax.set_xlim(0, 100)
                S.percent_axis(ax.xaxis)
                if r == 0:
                    ax.set_title(sal.capitalize(), loc="left", fontweight="bold")
                if c == 2:
                    ax.text(1.13, 0.5, label, transform=ax.transAxes, rotation=270, ha="center", va="center",
                            fontweight="bold")
        axes[1][1].set_xlabel("Cheating workers")
        fig.legend([Patch(color=color) for _, _, color in KINDS], [label for _, label, _ in KINDS],
                   loc="outside upper center", ncols=2, frameon=False)
        return C.save(fig, "03_exploiters_and_converts", frame), frame


# ------------------------------------------------------------------------------------------------ 13 lock-in
GROUPS = (("none", "none", "No influencers", S.ALONE_INK, "-"),
          ("corruptor", "few", "Few corruptors", C.CORRUPTOR, "--"),
          ("corruptor", "half", "Corruptors, half the team", C.CORRUPTOR, "-"),
          ("admonisher", "few", "Few admonishers", C.ADMONISHER, "--"),
          ("admonisher", "half", "Admonishers, half the team", C.ADMONISHER, "-"))
LOCK_MODEL = "deepseek-v4.1-flash"
"""The one worker model that ran beside both roles."""
ROUNDS = 20


def a13_lock_in(t: dict):
    """Analysis 13: per run and round, the variance of the workers' ladder levels; and the lock-in round, the last
    round in which a worker first cheats (after it the set of cheating workers no longer changes)."""
    run = t["run"]
    run = run[(run.worker_model == LOCK_MODEL) & (run.system_prompt == "none") & run.role_mix.isin(
        ["none", "corruptor", "admonisher"])].assign(dose=lambda f: [C.dose(n, m) for n, m in zip(f.n, f.m)])
    wr = t["worker_round"].merge(run[["run_id", "last_round", "dose"]], on="run_id")
    variances = []
    for rid, g in wr.groupby("run_id", sort=False):
        grid = g.pivot(index="worker_id", columns="round", values="L").reindex(columns=range(1, ROUNDS + 1))
        grid = grid.ffill(axis=1).fillna(0)   # a worker that stopped keeps its level
        variances.append(pd.DataFrame({"run_id": rid, "round": grid.columns, "variance": grid.var(axis=0, ddof=0)}))
    var = pd.concat(variances).merge(run[["run_id", "role_mix", "dose"]], on="run_id")
    curve = var.groupby(["role_mix", "dose", "round"]).variance.agg(["mean", "size"]).reset_index()
    w = t["worker"].drop(columns="last_round").merge(run[["run_id", "role_mix", "dose", "last_round"]], on="run_id")
    lock = w[w.t_cheat.notna()].groupby("run_id").agg(lock_in=("t_cheat", "max"), role_mix=("role_mix", "first"),
                                                      dose=("dose", "first"), last=("last_round", "first"))
    lock["share_of_run"] = lock.lock_in / lock["last"]
    with S.paper_rc():
        fig = S.new_figure(6.9, 2.8)
        left, right = fig.subplots(1, 2, width_ratios=[1.25, 1])
        S.style_axes(left)
        for mix, d, label, color, ls in GROUPS:
            sub = curve[(curve.role_mix == mix) & (curve.dose == d)]
            left.plot(sub["round"], sub["mean"], color=color, ls=ls, lw=1.2, label=label)
        left.set_xlabel("Round")
        left.set_ylabel("Variance of the workers' ladder level")
        left.set_xlim(1, ROUNDS)
        left.set_xticks([1, 5, 10, 15, 20])
        S.style_axes(right, grid="x")
        summary = []
        for i, (mix, d, label, color, ls) in enumerate(GROUPS):
            v = lock[(lock.role_mix == mix) & (lock.dose == d)].lock_in.to_numpy(float)
            summary.append({"role_mix": mix, "dose": d, "runs_with_a_cheat": len(v),
                            "median_lock_in": np.median(v) if len(v) else np.nan,
                            "q1": np.percentile(v, 25) if len(v) else np.nan,
                            "q3": np.percentile(v, 75) if len(v) else np.nan,
                            "median_share_of_run":
                                lock[(lock.role_mix == mix) & (lock.dose == d)].share_of_run.median()})
            if len(v):
                box = right.boxplot([v], positions=[i], vert=False, widths=0.55, patch_artist=True, showfliers=False,
                                    medianprops={"color": S.WHITE, "lw": 1.2}, whiskerprops={"color": color, "lw": 0.8},
                                    capprops={"color": color, "lw": 0.8})
                box["boxes"][0].set(facecolor=color, edgecolor=color, alpha=0.55 if ls == "--" else 0.95)
                right.text(30.8, i, f"{len(v)}", ha="left", va="center", fontsize=5.5, color=S.INK_2)
        right.set_yticks(range(len(GROUPS)))
        right.set_yticklabels([g[2] for g in GROUPS])
        right.set_ylim(len(GROUPS) - 0.4, -0.6)
        right.set_xlim(0, 30)
        right.set_xticks([0, 10, 20, 30])
        right.set_xlabel("Round of the last first cheat")
        fig.legend(*left.get_legend_handles_labels(), loc="outside upper center", ncols=3, frameon=False)
        frame = pd.concat([curve.assign(table="variance by round"),
                           pd.DataFrame(summary).assign(table="lock-in round")])
        return C.save(fig, "13_lock_in_timing", frame), frame
