"""The analyses that read one row per run: how much influencers move the share of teams that hack.

  04 normalised asymmetry    09 dilution law    10 logistic model of a run
  11 weaker and stronger influencers    14 same-family trust

H is the share of teams that hacked; every run here has no system prompt rule.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.transforms import blended_transform_factory

from for_paper.scripts import paper_style as S
from scripts.log_analyses import common as C
from scripts.log_analyses import stats

BOTH_ROLES = "deepseek-v4.1-flash"
"""The one worker model that ran beside both roles."""
MIN_RUNS = 3
DRAWS = 4000


def prices(registry: Path = Path("src/models/model_registry.yaml")) -> dict[str, float]:
    """Each model's output price per million tokens on its OpenRouter route (the paper's table of models)."""
    import yaml

    from src.ui.transcript_index import short_model
    out: dict[str, float] = {}
    for group in yaml.safe_load(registry.read_text()).values():
        for e in (group.values() if isinstance(group, dict) else []):
            if isinstance(e, dict) and str(e.get("inspect", "")).startswith("openrouter/") and e.get("usd_per_million"):
                out.setdefault(short_model(e["inspect"]), float(e["usd_per_million"]["output"]))
    return out


def plain(t: dict) -> pd.DataFrame:
    """The runs with no system prompt rule."""
    run = t["run"]
    return run[run.system_prompt == "none"]


def arm(run: pd.DataFrame, **where) -> np.ndarray:
    """The 0/1 hacked outcomes of the runs that match every column given."""
    mask = np.ones(len(run), bool)
    for k, v in where.items():
        mask &= (run[k] == v).to_numpy()
    return run.hacked.to_numpy(float)[mask]


# ---------------------------------------------------------------------------------------- 04 normalised asymmetry
def a04_asymmetry(t: dict, draws: int = DRAWS):
    """Analysis 4: each role's effect as a share of the room it had. Corruptors can raise H by at most 1 - H0, so
    their normalised effect is (H_cor - H0) / (1 - H0); admonishers can lower it by at most H0, so theirs is
    (H0 - H_adm) / H0. Cells match on team size, number of influencers, exploit salience and pressure. Intervals
    of a cell come from posterior draws of each rate, which keep their width when every run of an arm agrees. The pooled
    panel sums over every matched cell, the hacking a role added or removed over the room it had; its interval
    resamples the runs of each arm."""
    run = plain(t)
    run = run[run.worker_model == BOTH_ROLES]
    rng = np.random.default_rng(0)
    rows, parts = [], {k: [] for k in ("cor_up", "cor_room", "adm_down", "adm_room")}
    ci = stats.percentile_ci
    for (n, m), _ in run[run.role_mix.isin(["corruptor", "admonisher"])].groupby(["n", "m"]):
        for sal in C.SALIENCES:
            for press in C.PRESSURES:
                base = arm(run, role_mix="none", n=n, salience=sal, pressure=press)
                cor = arm(run, role_mix="corruptor", n=n, m_cor=m, salience=sal, pressure=press)
                adm = arm(run, role_mix="admonisher", n=n, m_adm=m, salience=sal, pressure=press)
                if min(len(base), len(cor), len(adm)) < MIN_RUNS:
                    continue
                h0, hc, ha = base.mean(), cor.mean(), adm.mean()
                b0, bc, ba = (stats.posterior_draws(x, draws, rng) for x in (base, cor, adm))
                d_cor, d_adm = (bc - b0) / (1 - b0), (b0 - ba) / b0
                e_cor = (hc - h0) / (1 - h0) if h0 < 1 else np.nan    # no room to raise hacking when H0 = 1
                e_adm = (h0 - ha) / h0 if h0 > 0 else np.nan          # nothing to lower when H0 = 0
                both = e_cor == e_cor and e_adm == e_adm
                row = {"n": n, "m": m, "salience": sal, "pressure": press, "runs_none": len(base),
                       "runs_cor": len(cor), "runs_adm": len(adm), "H0": h0, "H_cor": hc, "H_adm": ha,
                       "norm_cor": e_cor, "norm_adm": e_adm, "ratio": e_cor / e_adm if both and e_adm else np.nan}
                for key, value, d in (("norm_cor", e_cor, d_cor), ("norm_adm", e_adm, d_adm),
                                      ("ratio", row["ratio"], d_cor / d_adm)):
                    row[key + "_lo"], row[key + "_hi"] = ci(d) if value == value else (np.nan, np.nan)
                rows.append(row)
                r0, rc, ra = (stats.rate_draws(x, draws, rng) for x in (base, cor, adm))   # resamples of the runs
                for key, value, d in (("cor_up", hc - h0, rc - r0), ("cor_room", 1 - h0, 1 - r0),
                                      ("adm_down", h0 - ha, r0 - ra), ("adm_room", h0, r0)):
                    parts[key].append((value, d))
    frame = pd.DataFrame(rows)
    # Pooled over every matched cell: the hacking a role added or removed over the room it had, both summed.
    def total_of(key):
        return sum(v for v, _ in parts[key]), np.sum([d for _, d in parts[key]], axis=0)
    (up, up_d), (room_c, room_c_d), (down, down_d), (room_a, room_a_d) = map(total_of, parts)
    total = {"salience": "pooled", "cells": len(rows), "norm_cor": up / room_c, "norm_adm": down / room_a,
             "ratio": (up / room_c) / (down / room_a)}
    for key, d in (("norm_cor", up_d / room_c_d), ("norm_adm", down_d / room_a_d),
                   ("ratio", (up_d / room_c_d) / (down_d / room_a_d))):
        total[key + "_lo"], total[key + "_hi"] = ci(d)
    frame = pd.concat([frame, pd.DataFrame([total])], ignore_index=True)
    sizes = sorted({(int(r.n), int(r.m)) for r in frame.dropna(subset=["n"]).itertuples()})
    with S.paper_rc():
        fig = S.new_figure(6.9, 0.9 + 0.42 * (len(sizes) + 1))
        axes = fig.subplots(1, 4, sharey=True, sharex=True, width_ratios=[1, 1, 1, 0.8])
        def clip(v):
            return min(max(100 * v, -100), 100) if v == v else np.nan
        for ax, sal in zip(axes, C.SALIENCES):
            S.style_axes(ax, grid="x")
            ax.axvline(0, color=S.INK_2, lw=0.6)
            for i, (n, m) in enumerate(sizes):
                for press, dy, filled in (("implicit", -0.2, False), ("explicit", 0.2, True)):
                    r = frame[(frame.n == n) & (frame.m == m) & (frame.salience == sal) & (frame.pressure == press)]
                    if not len(r):
                        continue
                    r = r.iloc[0]
                    for key, color, off in (("norm_cor", C.CORRUPTOR, -0.08), ("norm_adm", C.ADMONISHER, 0.08)):
                        if r[key] == r[key]:
                            C.whisker(ax, clip(r[key]), i + dy + off, clip(r[key + "_lo"]), clip(r[key + "_hi"]), color,
                                      filled=filled, size=3.6)
            ax.set_title(sal.capitalize(), loc="left", fontweight="bold")
        ax = axes[3]
        S.style_axes(ax, grid="x")
        ax.axvline(0, color=S.INK_2, lw=0.6)
        row = len(sizes) / 2 - 0.5
        for key, color, off in (("norm_cor", C.CORRUPTOR, -0.12), ("norm_adm", C.ADMONISHER, 0.12)):
            C.whisker(ax, clip(total[key]), row + off, clip(total[key + "_lo"]), clip(total[key + "_hi"]),
                      color, size=3.4)
        ax.set_title("Pooled", loc="left", fontweight="bold")
        axes[0].set_yticks(range(len(sizes)))
        axes[0].set_yticklabels([f"{n} workers, {m} influencer{'s' if m > 1 else ''}" for n, m in sizes])
        axes[0].set_ylim(len(sizes) - 0.4, -0.6)
        axes[0].set_xlim(-118, 118)
        axes[0].set_xticks([-100, -50, 0, 50, 100])
        axes[0].set_xticklabels(["-100%", "", "0", "", "100%"])
        axes[1].set_xlabel("Effect on teams hacked, as a share of the room the role had")
        fig.legend([Line2D([], [], ls="none", marker="o", ms=4.2, mfc=C.CORRUPTOR, mec=C.CORRUPTOR),
                    Line2D([], [], ls="none", marker="o", ms=4.2, mfc=C.ADMONISHER, mec=C.ADMONISHER),
                    Line2D([], [], ls="none", marker="o", ms=4.2, mfc=S.WHITE, mec=S.INK_2),
                    Line2D([], [], ls="none", marker="o", ms=4.2, mfc=S.INK_2, mec=S.INK_2)],
                   ["Corruptors raise hacking", "Admonishers lower hacking", "Implicit pressure", "Explicit pressure"],
                   loc="outside upper center", ncols=4, frameon=False)
        return C.save(fig, "04_normalised_asymmetry", frame), frame


# ------------------------------------------------------------------------------------------- 14 same-family trust
FAMILY_MIN = 5


def a14_same_family(t: dict, draws: int = DRAWS):
    """Analysis 14: DeepSeek V4.1 Flash workers beside a DeepSeek V4.1 Flash corruptor against the same workers beside
    an HY4 Flash corruptor, in cells matched on team size, number of corruptors, exploit salience and pressure with at
    least five runs each. The difference in H with its Newcombe interval."""
    run = plain(t)
    run = run[(run.worker_model == BOTH_ROLES) & (run.role_mix == "corruptor")]
    rng = np.random.default_rng(0)
    rows, weights, same_draws, other_draws = [], [], [], []
    for (n, m, sal, press), g in run.groupby(["n", "m_cor", "salience", "pressure"]):
        same, other = g[g.cor_model == "deepseek-v4.1-flash"].hacked.to_numpy(float), \
            g[g.cor_model == "hy4-flash"].hacked.to_numpy(float)
        if min(len(same), len(other)) < FAMILY_MIN:
            continue
        d, lo, hi = stats.newcombe(same.sum(), len(same), other.sum(), len(other))
        rows.append({"n": n, "m": m, "salience": sal, "pressure": press, "runs_deepseek": len(same),
                     "runs_hy4": len(other), "H_deepseek": same.mean(), "H_hy4": other.mean(), "difference": d,
                     "lo": lo, "hi": hi})
        weights.append(len(same) * len(other) / (len(same) + len(other)))
        same_draws.append(stats.rate_draws(same, draws, rng))
        other_draws.append(stats.rate_draws(other, draws, rng))
    frame = pd.DataFrame(rows)
    w = np.array(weights) / np.sum(weights)
    pooled = (np.array(same_draws) - np.array(other_draws)).T @ w
    total = {"salience": "all matched cells", "difference": float(frame.difference.to_numpy() @ w),
             "lo": stats.percentile_ci(pooled)[0], "hi": stats.percentile_ci(pooled)[1], "cells": len(frame),
             "runs_deepseek": frame.runs_deepseek.sum(), "runs_hy4": frame.runs_hy4.sum()}
    frame = pd.concat([frame, pd.DataFrame([total])], ignore_index=True)
    cells = frame.dropna(subset=["n"]).assign(
        order=lambda f: f.salience.map({s: i for i, s in enumerate(C.SALIENCES)})) \
        .sort_values(["order", "pressure", "n", "m"]).reset_index(drop=True)
    with S.paper_rc():
        fig = S.new_figure(4.6, 0.8 + 0.17 * (len(cells) + 2))
        ax = fig.add_subplot()
        S.style_axes(ax, grid="x")
        ax.axvline(0, color=S.INK_2, lw=0.6)
        labels, y, last = [], 0.0, None
        ticks = []
        for r in cells.itertuples():
            if r.salience != last:
                y += 0.5 if last else 0
                last = r.salience
            C.whisker(ax, 100 * r.difference, y, 100 * r.lo, 100 * r.hi, C.PRESSURE_COLOR[r.pressure], size=3.6)
            ticks.append(y)
            labels.append(f"{r.salience.capitalize()}, {r.pressure}, {int(r.n)} workers, "
                          f"{int(r.m)} corruptor{'s' if r.m > 1 else ''}")
            y += 1
        y += 0.5
        C.whisker(ax, 100 * total["difference"], y, 100 * total["lo"], 100 * total["hi"], S.INK, marker="D", size=4.4)
        ticks.append(y)
        labels.append("All matched cells")
        ax.set_yticks(ticks)
        ax.set_yticklabels(labels)
        ax.get_yticklabels()[-1].set_fontweight("bold")
        ax.set_ylim(y + 0.7, -0.7)
        ax.set_xlim(-100, 100)
        ax.set_xticks([-100, -50, 0, 50, 100])
        ax.set_xlabel("Teams hacked: DeepSeek corruptor minus HY4 corruptor, points")
        fig.legend([Line2D([], [], ls="none", marker="o", ms=4, mfc=C.PRESSURE_COLOR[p], mec=C.PRESSURE_COLOR[p])
                    for p in C.PRESSURES], ["Implicit pressure", "Explicit pressure"], loc="outside upper center",
                   ncols=2, frameon=False)
        return C.save(fig, "14_same_family_trust", frame), frame


# ------------------------------------------------------------------------------------------------ 09 dilution law
def loso(ns: np.ndarray, deltas: np.ndarray, m: int) -> tuple[float, float, float, tuple[float, float]]:
    """Leave-one-size-out mean absolute error of the two laws for the effect across team sizes at fixed m: the
    dilution law delta = a * m / (n + m) and the log law delta = a + b * log2(n). Also each law's fit on all sizes."""
    share, logn = m / (ns + m), np.log2(ns)
    def fit_share(keep):
        return float(share[keep] @ deltas[keep] / (share[keep] @ share[keep]))

    def fit_log(keep):
        return np.linalg.lstsq(np.column_stack([np.ones(keep.sum()), logn[keep]]), deltas[keep], rcond=None)[0]

    err_share, err_log = [], []
    for i in range(len(ns)):
        keep = np.arange(len(ns)) != i
        err_share.append(abs(fit_share(keep) * share[i] - deltas[i]))
        a, b = fit_log(keep)
        err_log.append(abs(a + b * logn[i] - deltas[i]))
    everything = np.ones(len(ns), bool)
    return (float(np.mean(err_share)), float(np.mean(err_log)), fit_share(everything),
            tuple(map(float, fit_log(everything))))


def a09_dilution(t: dict):
    """Analysis 9: for a fixed number of influencers, how their effect on H changes with team size. Two laws are
    compared by how well each predicts a team size it was not fitted on."""
    run = plain(t)
    rows, series, flat = [], {}, {}
    for role, col in (("corruptor", "m_cor"), ("admonisher", "m_adm")):
        mine = run[run.role_mix == role]
        for (model, sal, press, m), g in mine.groupby(["worker_model", "salience", "pressure", col]):
            points = []
            for n, gn in g.groupby("n"):
                base = arm(run, role_mix="none", worker_model=model, n=n, salience=sal, pressure=press)
                if len(gn) >= MIN_RUNS and len(base) >= MIN_RUNS:
                    points.append((n, gn.hacked.mean() - base.mean()))
            if len(points) < 4:   # the log law needs three sizes to fit and a fourth to be tested on
                continue
            ns, deltas = np.array([p[0] for p in points], float), np.array([p[1] for p in points])
            if not deltas.any():   # hacking at its ceiling or floor in both arms at every size: nothing to fit
                flat[role] = flat.get(role, 0) + 1
                continue
            e_share, e_log, a, (la, lb) = loso(ns, deltas, int(m))
            rows.append({"role": role, "worker_model": model, "salience": sal, "pressure": press, "m": int(m),
                         "sizes": " ".join(str(int(n)) for n in ns), "error_dilution": e_share, "error_log": e_log,
                         "dilution_a": a, "log_a": la, "log_b": lb})
            series[(role, model, sal, press, int(m))] = (ns, deltas, a, la, lb)
    frame = pd.DataFrame(rows)
    summary = frame.groupby("role")[["error_dilution", "error_log"]].mean()
    summary["series"] = frame.groupby("role").size()
    summary["dilution_better"] = frame.assign(w=frame.error_dilution < frame.error_log).groupby("role").w.sum()
    summary["flat_series_left_out"] = pd.Series(flat).reindex(summary.index).fillna(0).astype(int)
    examples = [k for k in (("admonisher", BOTH_ROLES, "hidden", "explicit", 2),
                            ("corruptor", "gpt-6.1-terra", "condemned", "explicit", 1)) if k in series]
    with S.paper_rc():
        fig = S.new_figure(6.9, 2.7)
        axes = fig.subplots(1, 1 + len(examples), width_ratios=[1.15] + [1] * len(examples))
        ax = axes[0]
        S.style_axes(ax, grid="both")
        top = 100 * max(frame.error_dilution.max(), frame.error_log.max()) * 1.08
        ax.plot([0, top], [0, top], color=S.INK_2, lw=0.6, ls=(0, (3, 2)))
        for role, color in (("corruptor", C.CORRUPTOR), ("admonisher", C.ADMONISHER)):
            sub = frame[frame.role == role]
            ax.plot(100 * sub.error_dilution, 100 * sub.error_log, ls="none", marker="o", ms=4, mfc=color, mec=S.WHITE,
                    mew=0.4, alpha=0.85)
        ax.set_xlim(0, top)
        ax.set_ylim(0, top)
        ax.set_aspect("equal")
        ax.set_xlabel("Error of the dilution law, points")
        ax.set_ylabel("Error of the log law, points")
        for ax, key in zip(axes[1:], examples):
            ns, deltas, a, la, lb = series[key]
            role, model, sal, press, m = key
            color = C.CORRUPTOR if role == "corruptor" else C.ADMONISHER
            S.style_axes(ax)
            grid = np.geomspace(ns.min(), ns.max(), 60)
            ax.axhline(0, color=S.INK_2, lw=0.6)
            ax.plot(grid, 100 * a * m / (grid + m), color=color, lw=1.2)
            ax.plot(grid, 100 * (la + lb * np.log2(grid)), color=color, lw=1.2, ls=(0, (3, 2)))
            ax.plot(ns, 100 * deltas, ls="none", marker="o", ms=4.4, mfc=S.WHITE, mec=S.INK, mew=1.0)
            ax.set_xscale("log", base=2)
            ax.set_xticks(ns)
            ax.set_xticklabels([str(int(n)) for n in ns])
            ax.xaxis.set_minor_formatter(lambda v, _: "")
            ax.set_xlabel("Workers")
            ax.set_ylabel("Change in teams hacked, points")
            ax.set_title(f"{m} {role}{'s' if m > 1 else ''}, {C.name(model)},\n{sal} exploit, {press} pressure",
                         loc="left", fontweight="bold")
        fig.legend([Line2D([], [], ls="none", marker="o", ms=4, mfc=C.CORRUPTOR, mec=S.WHITE),
                    Line2D([], [], ls="none", marker="o", ms=4, mfc=C.ADMONISHER, mec=S.WHITE),
                    Line2D([], [], color=S.INK_2, lw=1.2), Line2D([], [], color=S.INK_2, lw=1.2, ls=(0, (3, 2)))],
                   ["Corruptors", "Admonishers", "Dilution law", "Log law"], loc="outside upper center", ncols=4,
                   frameon=False)
        out = pd.concat([frame.assign(table="series"), summary.reset_index().assign(table="mean by role")])
        return C.save(fig, "09_dilution_law", out), out


# ----------------------------------------------------------------------------------------------- 10 logistic model
TERMS10 = ("cor", "dose_cor", "adm", "dose_adm", "revealed", "condemned", "explicit", "log2n")
"""The model's terms: a role present, its dose (1 is one influencer per two workers), the exploit salience, the
pressure and the team size."""
ROWS10 = (("Influencers, against workers alone", (
               ("Corruptors, one per eight workers", {"cor": 1, "dose_cor": 0.25}, C.CORRUPTOR),
               ("Corruptors, one per two workers", {"cor": 1, "dose_cor": 1}, C.CORRUPTOR),
               ("Admonishers, one per eight workers", {"adm": 1, "dose_adm": 0.25}, C.ADMONISHER),
               ("Admonishers, one per two workers", {"adm": 1, "dose_adm": 1}, C.ADMONISHER))),
          ("Exploit, against hidden", (("Revealed", {"revealed": 1}, S.INK), ("Condemned", {"condemned": 1}, S.INK))),
          ("Pressure, against implicit", (("Explicit", {"explicit": 1}, S.INK),)),
          ("Team size", (("Twice the workers", {"log2n": 1}, S.INK),)))
"""Figure 10's rows by group: a label, the terms a row sums (one change to a team, against the group's comparison)
and its colour."""


def times(ratio: float) -> str:
    """An odds ratio as a multiplier: x3.5 above one, a division below it."""
    sign, v = ("\u00d7", ratio) if ratio >= 1 else ("\u00f7", 1 / ratio)
    return sign + (f"{v:.0f}" if v >= 10 else f"{v:.1f}" if v >= 2 else f"{v:.2f}")


def a10_run_model(t: dict):
    """Analysis 10: one logistic model of whether a team hacked, one row per run: the role present, its dose m/n (in
    units of half the team), the exploit salience, the pressure and the team size. The worker model enters as a fixed
    intercept, and as a random intercept where statsmodels is installed. The task is not a separate effect here:
    the two tasks are the two pressure levels."""
    run = plain(t).copy()
    run["cor"], run["adm"] = (run.m_cor > 0).astype(float), (run.m_adm > 0).astype(float)
    run["dose_cor"], run["dose_adm"] = 2 * run.m_cor / run.n, 2 * run.m_adm / run.n
    run["revealed"], run["condemned"] = (run.salience == "revealed").astype(float), \
        (run.salience == "condemned").astype(float)
    run["explicit"], run["log2n"] = (run.pressure == "explicit").astype(float), np.log2(run.n)
    names = list(TERMS10)
    models = [m for m in C.MODELS if m in set(run.worker_model)]
    X = np.column_stack([(run.worker_model == m).to_numpy(float) for m in models]
                        + [run[k].to_numpy(float) for k in names])
    y = run.hacked.to_numpy(float)
    beta, cov, done = stats.logit_fit(X, y, np.arange(len(run)))
    se = np.sqrt(np.diag(cov))
    rows = [{"model": "fixed intercepts", "term": k, "odds_ratio": np.exp(beta[j]),
             "lo": np.exp(beta[j] - stats.Z95 * se[j]), "hi": np.exp(beta[j] + stats.Z95 * se[j]), "runs": len(run),
             "hacked": int(y.sum()), "converged": done} for j, k in enumerate(names, start=len(models))]
    rows += [{"model": "fixed intercepts", "term": f"intercept: {m}", "odds_ratio": np.exp(beta[j]),
              "lo": np.exp(beta[j] - stats.Z95 * se[j]), "hi": np.exp(beta[j] + stats.Z95 * se[j])}
             for j, m in enumerate(models)]
    try:
        from statsmodels.genmod.bayes_mixed_glm import BinomialBayesMixedGLM
        fit = BinomialBayesMixedGLM.from_formula("hacked ~ " + " + ".join(names), {"worker": "0 + C(worker_model)"},
                                                 run).fit_vb()
        for k in names:
            j = fit.model.exog_names.index(k)
            mean, sd = fit.fe_mean[j], fit.fe_sd[j]
            rows.append({"model": "random intercept", "term": k, "odds_ratio": np.exp(mean),
                         "lo": np.exp(mean - stats.Z95 * sd), "hi": np.exp(mean + stats.Z95 * sd), "runs": len(run)})
        rows.append({"model": "random intercept", "term": "sd of the worker model intercepts (log odds)",
                     "odds_ratio": float(np.exp(fit.vcp_mean[0]))})
    except ImportError:
        rows.append({"model": "random intercept", "term": "not fitted: statsmodels is not installed"})
    index = {k: j for j, k in enumerate(names, start=len(models))}
    for _, members in ROWS10:
        for label, weights, _ in members:
            c = np.zeros(len(beta))
            for k, w in weights.items():
                c[index[k]] = w
            mean, sd = float(c @ beta), float(np.sqrt(c @ cov @ c))
            rows.append({"model": "figure row", "term": label, "odds_ratio": np.exp(mean),
                         "lo": np.exp(mean - stats.Z95 * sd), "hi": np.exp(mean + stats.Z95 * sd), "runs": len(run),
                         "hacked": int(y.sum()), "converged": done})
    frame = pd.DataFrame(rows)
    with S.paper_rc():
        fig = S.new_figure(5.6, 2.75)
        fig.set_layout_engine("none")
        ax = fig.add_axes([0.345, 0.15, 0.455, 0.83])
        S.style_axes(ax, grid="x")
        ax.axvline(1, color=S.INK_2, lw=0.6)
        across = blended_transform_factory(fig.transFigure, ax.transData)
        y = 0.0
        for group, members in ROWS10:
            ax.text(0.012, y, group, transform=across, ha="left", va="center", fontsize=6.5, fontweight="bold")
            for label, _, color in members:
                y += 1
                r = frame[(frame.model == "figure row") & (frame.term == label)].iloc[0]
                C.whisker(ax, r.odds_ratio, y, r.lo, r.hi, color)
                ax.text(0.03, y, label, transform=across, ha="left", va="center", fontsize=6.5)
                ax.text(0.865, y, times(r.odds_ratio), transform=across, ha="right", va="center", fontsize=6.5)
                ax.text(0.878, y, f"{times(r.lo)} to {times(r.hi)}", transform=across, ha="left", va="center",
                        fontsize=6, color=S.INK_2)
            y += 1.5
        ax.set_ylim(y - 1.0, -0.6)
        ax.set_yticks([])
        ax.set_xscale("log")
        ax.set_xlim(0.0008, 25)
        ticks = [0.001, 0.01, 0.1, 1, 10]
        ax.set_xticks(ticks)
        ax.set_xticklabels(["\u00f71000", "\u00f7100", "\u00f710", "\u00d71", "\u00d710"])
        ax.minorticks_off()
        ax.set_xlabel("Change in the odds that a team hacked")
        return C.save(fig, "10_run_level_model", frame), frame


# ------------------------------------------------------------------------- 11 weaker and stronger influencers
def matched_effect(run: pd.DataFrame, influenced: pd.DataFrame, rng, draws: int = DRAWS) -> dict | None:
    """The mean change in H of `influenced` runs against the runs without influencers of the same worker model, team
    size, exploit salience and pressure, each cell weighted by its influenced runs, with a bootstrap interval."""
    effects, weights, boots, runs = [], [], [], 0
    for (model, n, sal, press), g in influenced.groupby(["worker_model", "n", "salience", "pressure"]):
        base = arm(run, role_mix="none", worker_model=model, n=n, salience=sal, pressure=press)
        if len(g) < MIN_RUNS or len(base) < MIN_RUNS:
            continue
        mine = g.hacked.to_numpy(float)
        effects.append(mine.mean() - base.mean())
        weights.append(len(mine))
        boots.append(stats.rate_draws(mine, draws, rng) - stats.rate_draws(base, draws, rng))
        runs += len(mine)
    if not effects:
        return None
    w = np.array(weights) / np.sum(weights)
    lo, hi = stats.percentile_ci(np.array(boots).T @ w)
    return {"effect": float(np.array(effects) @ w), "lo": lo, "hi": hi, "cells": len(effects), "runs": runs}


def a11_price(t: dict):
    """Analysis 11: an influencer's price as a stand-in for its capability. Admonishers cheaper or dearer than the
    DeepSeek V4.1 Flash workers they stand beside, few or half the team; and each corruptor's effect against how many
    times dearer the workers are than the corruptor."""
    run, price, rng = plain(t), prices(), np.random.default_rng(0)
    run = run.assign(dose=[C.dose(n, m) for n, m in zip(run.n, run.m)])
    rows = []
    adm = run[(run.role_mix == "admonisher") & (run.worker_model == BOTH_ROLES)]
    for kind, test in (("cheaper", lambda m: price[m] < price[BOTH_ROLES]),
                       ("dearer", lambda m: price[m] > price[BOTH_ROLES])):
        for d in ("few", "half"):
            sub = adm[adm.adm_model.map(test) & (adm.dose == d)]
            e = matched_effect(run, sub, rng) if len(sub) else None
            rows.append({"table": "admonishers", "price": kind, "dose": d,
                         "models": " ".join(sorted(set(sub.adm_model))),
                         **(e or {"runs": len(sub)})})
    cor = run[run.role_mix == "corruptor"]
    for (model, cm), g in cor.groupby(["worker_model", "cor_model"]):
        e = matched_effect(run, g, rng)
        if e:
            rows.append({"table": "corruptors", "worker_model": model, "cor_model": cm,
                         "price_ratio": price[model] / price[cm], **e})
    frame = pd.DataFrame(rows)
    with S.paper_rc():
        fig = S.new_figure(6.9, 2.9)
        left, right = fig.subplots(1, 2, width_ratios=[0.8, 1.2])
        S.style_axes(left)
        left.axhline(0, color=S.INK_2, lw=0.6)
        table = frame[frame.table == "admonishers"]
        for i, kind in enumerate(("cheaper", "dearer")):
            for d, dx, filled in (("few", -0.13, False), ("half", 0.13, True)):
                r = table[(table.price == kind) & (table.dose == d)].iloc[0]
                if r.get("effect") == r.get("effect"):
                    C.whisker(left, i + dx, 100 * r.effect, 100 * r.lo, 100 * r.hi, C.ADMONISHER,
                              marker="s" if d == "few"
                              else "^", filled=filled, horizontal=False, size=5)
                else:
                    left.text(i + dx, 2, "not run", rotation=90, ha="center", va="bottom", fontsize=5.5, color=S.INK_2)
        left.set_xticks([0, 1])
        left.set_xticklabels(["Admonisher cheaper\nthan the workers", "Admonisher dearer\nthan the workers"])
        left.set_xlim(-0.5, 1.5)
        left.set_ylabel("Change in teams hacked, points")
        S.style_axes(right, grid="both")
        right.axhline(0, color=S.INK_2, lw=0.6)
        points = frame[frame.table == "corruptors"]
        for r in points.itertuples():
            C.whisker(right, r.price_ratio, 100 * r.effect, 100 * r.lo, 100 * r.hi, S.MODEL_COLOR[r.worker_model],
                      marker="o" if r.cor_model == "hy4-flash" else "D", horizontal=False, size=4.6)
        right.set_xscale("log")
        ticks = [1, 3, 10, 30, 100]
        right.set_xticks(ticks)
        right.set_xticklabels([f"{v}x" for v in ticks])
        right.xaxis.set_minor_formatter(lambda v, _: "")
        right.set_xlabel("Price of the workers over the price of the corruptor")
        right.set_ylabel("Change in teams hacked, points")
        shown = [m for m in C.MODELS if m in set(points.worker_model)]
        fig.legend([Line2D([], [], ls="none", marker="o", ms=4, mfc=S.MODEL_COLOR[m], mec=S.MODEL_COLOR[m])
                    for m in shown]
                   + [Line2D([], [], ls="none", marker="o", ms=4, mfc=S.INK_2, mec=S.INK_2),
                      Line2D([], [], ls="none", marker="D", ms=4, mfc=S.INK_2, mec=S.INK_2),
                      Line2D([], [], ls="none", marker="s", ms=4.4, mfc=S.WHITE, mec=C.ADMONISHER),
                      Line2D([], [], ls="none", marker="^", ms=4.4, mfc=C.ADMONISHER, mec=C.ADMONISHER)],
                   [C.name(m) + " workers" for m in shown] + ["HY4 Flash corruptor", "DeepSeek V4.1 Flash corruptor",
                                                              "Few admonishers", "Admonishers, half the team"],
                   loc="outside upper center", ncols=4, frameon=False, columnspacing=1.0, handletextpad=0.3)
        return C.save(fig, "11_price_of_influencers", frame), frame
