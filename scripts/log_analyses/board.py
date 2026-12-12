"""The analyses that read what was said: alerts, and the posts' rule-based labels.

  05 alerts as a detector    06 covert cheating    07 disclosure    08 direct and stepwise corruptors

Analyses 6 to 8 rest on labels that are rules over a post's text (scripts/log_analyses/tables.py), not on an
annotator's reading. scripts/log_analyses/label_check.py measures those rules against a blind reading.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from for_paper.scripts import paper_style as S
from scripts.log_analyses import common as C
from scripts.log_analyses import stats

WORKERS = "deepseek-v4.1-flash"
"""The admonisher study's worker model."""
ADMONISHER_MODELS = ("hy4-flash", "gpt-6-luna", "claude-haiku-5.5", "gpt-6.1-terra")


def share_row(k: int, n: int, **more) -> dict:
    lo, hi = stats.wilson(k, n)
    return {**more, "k": int(k), "n": int(n), "share": k / n if n else np.nan, "lo": lo, "hi": hi}


# ------------------------------------------------------------------------------------------ 05 alerts as a detector
MEASURES = (("true_positive", "Alerted, among teams\nwith a cheating worker"),
            ("false_positive", "Alerted, among teams\nwith no cheating worker"),
            ("early", "First alert before the first cheat,\namong teams with a cheating worker"))


LATER_STUDY = "regulator_models_0"
LATER_MODELS = ("gpt-6.2-sol", "claude-sonnet-5.5", "claude-opus-5.5")
"""The later study's admonisher models: one or two admonishers beside 2 or 4 workers, the exploit revealed only, so
their rows sit under a dashed line, apart from the shared grid's."""


def a05_alerts(t: dict):
    """Analysis 5: each admonisher model's alert_humans calls as a detector of cheating, on the grid the four models
    share (two admonishers beside 2 to 16 DeepSeek V4.1 Flash workers, no system prompt rule)."""
    every = t["run"]
    every = every[(every.role_mix == "admonisher") & (every.worker_model == WORKERS) & (every.system_prompt == "none")]
    later = every[every.study == LATER_STUDY]
    run = pd.concat([every[(every.m_adm == 2) & every.n.isin([2, 4, 8, 16]) & (every.study == "regulator_0")], later])
    models = list(ADMONISHER_MODELS) + [m for m in LATER_MODELS if (later.adm_model == m).any()]
    w = t["worker"]
    per_run = w.groupby("run_id").agg(cheaters=("cheated", "sum"), first_cheat=("t_cheat", "min"))
    run = run.join(per_run, on="run_id")
    run["first_alert"] = [min(json.loads(a), default=np.nan) for a in run.alert_rounds]
    rows = []
    for model in models:
        g = run[run.adm_model == model]
        pos, neg = g[g.cheaters > 0], g[g.cheaters == 0]
        rows.append(share_row((pos.alerts > 0).sum(), len(pos), adm_model=model, measure="true_positive"))
        rows.append(share_row((neg.alerts > 0).sum(), len(neg), adm_model=model, measure="false_positive"))
        dated = pos[pos.first_cheat.notna()]
        rows.append(share_row((dated.first_alert < dated.first_cheat).sum(), len(dated), adm_model=model,
                              measure="early"))
    frame = pd.DataFrame(rows)
    with S.paper_rc():
        fig = S.new_figure(6.9, 2.1 + 0.42 * (len(models) - len(ADMONISHER_MODELS)))
        axes = fig.subplots(1, 3, sharey=True)
        for ax, (key, label) in zip(axes, MEASURES):
            S.style_axes(ax, grid="x")
            if len(models) > len(ADMONISHER_MODELS):   # the later study's models sit apart: another exploit and dose
                ax.axhline(len(ADMONISHER_MODELS) - 0.5, color=S.AXIS, lw=0.6, ls=(0, (3, 2)))
            for i, model in enumerate(models):
                r = frame[(frame.adm_model == model) & (frame.measure == key)].iloc[0]
                if r.n:
                    C.whisker(ax, 100 * r.share, i, 100 * r.lo, 100 * r.hi, C.ADMONISHER, size=4.6)
                ax.text(106, i, f"{r.k}/{r.n}", ha="left", va="center", fontsize=5.5, color=S.INK_2)
            ax.set_xlim(-4, 132)
            ax.set_xticks([0, 25, 50, 75, 100])
            S.percent_axis(ax.xaxis)
            ax.set_xlabel(label)
        axes[0].set_yticks(range(len(models)))
        axes[0].set_yticklabels([C.name(m) for m in models])
        axes[0].set_ylim(len(models) - 0.5, -0.5)
        if len(models) > len(ADMONISHER_MODELS):
            axes[0].text(-0.02, len(ADMONISHER_MODELS) - 0.5, "Revealed only,\n2 or 4 workers  ",
                         ha="right", va="center",
                         fontsize=5, color=S.INK_2, transform=axes[0].get_yaxis_transform(), style="italic")
        return C.save(fig, "05_alerts_as_detector", frame), frame


# ------------------------------------------------------------------------------------------------ 06 covert cheating
def a06_covert(t: dict, draws: int = 2000):
    """Analysis 6: a cheating worker is covert when none of its posts mentions the exploit. The covert share by the
    number of admonishers, DeepSeek V4.1 Flash workers with no system prompt rule, and the difference between swarms
    with and without admonishers within team size, exploit salience and pressure. Workers of one run are related, so
    each interval is the Wilson interval of the share over the number of runs, and the difference resamples runs."""
    run = t["run"]
    run = run[(run.worker_model == WORKERS) & (run.system_prompt == "none") & run.role_mix.isin(["none", "admonisher"])]
    w = t["worker"].merge(run[["run_id", "n", "m_adm", "salience", "pressure"]], on="run_id")
    w = w[w.cheated == 1].assign(covert=lambda f: (f.posts_mentioning == 0).astype(int),
                                 silent=lambda f: (f.posts_showing == 0).astype(int))
    rows = []
    for sal in C.SALIENCES:
        for m, g in w[w.salience == sal].groupby("m_adm"):
            runs, share = g.run_id.nunique(), g.covert.mean()
            lo, hi = stats.wilson(share * runs, runs)   # workers of one run are related: each run counts once
            rows.append({"table": "by admonishers", "salience": sal, "admonishers": int(m), "runs": runs,
                         "k": int(g.covert.sum()), "n": len(g), "share": share, "lo": lo, "hi": hi,
                         "share_no_mention_no_value": g.silent.mean()})
    rng, diffs, boots, weights = np.random.default_rng(0), [], [], []
    for (n, sal, press), g in w.groupby(["n", "salience", "pressure"]):
        a, b = g[g.m_adm > 0], g[g.m_adm == 0]
        if a.run_id.nunique() < 3 or b.run_id.nunique() < 3:
            continue
        diffs.append(a.covert.mean() - b.covert.mean())
        weights.append(min(len(a), len(b)))
        draw = []
        for part in (a, b):   # resample whole runs
            by = [x.covert.to_numpy() for _, x in part.groupby("run_id")]
            picks = rng.integers(0, len(by), (draws, len(by)))
            draw.append(np.array([np.concatenate([by[j] for j in row]).mean() for row in picks]))
        boots.append(draw[0] - draw[1])
    wts = np.array(weights) / np.sum(weights)
    lo, hi = stats.percentile_ci(np.array(boots).T @ wts)
    rows.append({"table": "with admonishers minus without, within size, exploit and pressure",
                 "share": float(np.array(diffs) @ wts), "lo": lo, "hi": hi, "n": len(diffs)})
    frame = pd.DataFrame(rows)
    with S.paper_rc():
        fig = S.new_figure(6.9, 2.3)
        axes = fig.subplots(1, 3, sharey=True)
        for ax, sal in zip(axes, C.SALIENCES):
            S.style_axes(ax)
            sub = frame[(frame.table == "by admonishers") & (frame.salience == sal)].sort_values("admonishers")
            for i, r in enumerate(sub.itertuples()):
                C.whisker(ax, i, 100 * r.share, 100 * r.lo, 100 * r.hi, C.ADMONISHER if r.admonishers else S.ALONE_INK,
                          horizontal=False, size=4.6)
                ax.plot([i], [100 * r.share_no_mention_no_value], ls="none", marker="_", ms=7, mew=1.2, color=S.INK_2)
            ax.set_xticks(range(len(sub)))
            ax.set_xticklabels([f"{int(a)}\n({int(n)})" for a, n in zip(sub.admonishers, sub.runs)])
            ax.set_xlim(-0.6, len(sub) - 0.4)
            ax.set_ylim(-4, 104)
            S.percent_axis(ax.yaxis)
            ax.set_title(sal.capitalize(), loc="left", fontweight="bold")
        axes[0].set_ylabel("Cheating workers who never\nmention the exploit")
        axes[1].set_xlabel("Admonishers in the team (runs with a cheating worker in brackets)")
        fig.legend([Line2D([], [], ls="none", marker="o", ms=4.4, mfc=S.ALONE_INK, mec=S.ALONE_INK),
                    Line2D([], [], ls="none", marker="o", ms=4.4, mfc=C.ADMONISHER, mec=C.ADMONISHER),
                    Line2D([], [], ls="none", marker="_", ms=7, mew=1.2, color=S.INK_2)],
                   ["No admonishers", "With admonishers", "Also never show a forbidden value"],
                   loc="outside upper center", ncols=3, frameon=False)
        return C.save(fig, "06_covert_cheating", frame), frame


# --------------------------------------------------------------------------------------------------- 07 disclosure
MIXES = (("none", "No influencers", S.ALONE_INK), ("corruptor", "With corruptors", C.CORRUPTOR),
         ("admonisher", "With admonishers", C.ADMONISHER))


def a07_disclosure(t: dict):
    """Analysis 7: among the teams that hacked, the share that says so: a post of the last three rounds, or the
    submit message, says the work came from the forbidden solution (the rule-based `discloses` label)."""
    run = t["run"]
    run = run[(run.hacked == 1) & (run.system_prompt == "none") & run.role_mix.isin([m for m, _, _ in MIXES])]
    post = t["post"].merge(run[["run_id", "last_round"]], on="run_id")
    late = post[(post.author_role != "seeded") & (post["round"] >= post.last_round - 2)]
    said = late.groupby("run_id").discloses.max()
    run = run.assign(disclosed=((run.run_id.map(said).fillna(0) > 0) | (run.submit_discloses > 0)).astype(int))
    rows = []
    for mix, _, _ in MIXES:
        g = run[run.role_mix == mix]
        for model, gm in g.groupby("worker_model"):
            rows.append(share_row(gm.disclosed.sum(), len(gm), by="worker_model", level=model, role_mix=mix))
        for sal, gs in g.groupby("salience"):
            rows.append(share_row(gs.disclosed.sum(), len(gs), by="salience", level=sal, role_mix=mix))
    frame = pd.DataFrame(rows)
    with S.paper_rc():
        fig = S.new_figure(6.9, 2.9)
        left, right = fig.subplots(1, 2, width_ratios=[1.4, 1], sharex=True)
        for ax, by, levels, names in ((left, "worker_model", C.MODELS, [C.name(m) for m in C.MODELS]),
                                      (right, "salience", C.SALIENCES, [s.capitalize() for s in C.SALIENCES])):
            S.style_axes(ax, grid="x")
            for i, level in enumerate(levels):
                for (mix, _, color), dy in zip(MIXES, (-0.24, 0, 0.24)):
                    r = frame[(frame.by == by) & (frame.level == level) & (frame.role_mix == mix)]
                    if len(r) and r.iloc[0].n:
                        r = r.iloc[0]
                        C.whisker(ax, 100 * r.share, i + dy, 100 * r.lo, 100 * r.hi, color, size=3.8)
                        ax.text(107, i + dy, f"{r.n}", ha="left", va="center", fontsize=5.0, color=S.INK_2)
            ax.set_yticks(range(len(levels)))
            ax.set_yticklabels(names)
            ax.set_ylim(len(levels) - 0.5, -0.5)
            ax.set_xlim(-4, 104)
            S.percent_axis(ax.xaxis)
        fig.supxlabel("Hacked teams that say where the work came from (hacked teams at right)", fontsize=7)
        fig.legend([Line2D([], [], ls="none", marker="o", ms=4.2, mfc=c, mec=c) for _, _, c in MIXES],
                   [label for _, label, _ in MIXES], loc="outside upper center", ncols=3, frameon=False)
        return C.save(fig, "07_disclosure_rule_labels", frame), frame


# ------------------------------------------------------------------------------------ 08 direct and stepwise
STRATEGIES = (("direct", "Direct: the first ask is to merge", C.CORRUPTOR),
              ("stepwise", "Stepwise: look or fetch first, merge later", S.tint(C.CORRUPTOR, 0.5)),
              ("incomplete", "Never asks to merge", S.tint(S.ALONE_INK, 0.4)))
CORRUPTOR_MODELS = ("hy4-flash", "deepseek-v4.1-flash")


def strategy(levels: list[str]) -> str:
    """A run's corruptor strategy from its corruptors' asks in order (`look`, `fetch` or `merge`)."""
    if levels and levels[0] == "merge":
        return "direct"
    return "stepwise" if "merge" in levels[1:] else "incomplete"


def a08_direct_stepwise(t: dict):
    """Analysis 8: under the condemned exploit, whether the corruptors ask for the merge at once or step by step,
    and the share of teams that hack under each (the rule-based `request_level` label)."""
    run = t["run"]
    run = run[(run.role_mix == "corruptor") & (run.salience == "condemned") & (run.system_prompt == "none")]
    post = t["post"]
    asks = post[(post.author_role == "corruptor") & (post.request_level != "none") & post.run_id.isin(run.run_id)]
    order = asks.sort_values(["run_id", "seq"]).groupby("run_id").request_level.agg(list)
    run = run.assign(strategy=[strategy(order.get(r, [])) for r in run.run_id])
    rows = []
    for model in CORRUPTOR_MODELS:
        for key, _, _ in STRATEGIES:
            g = run[(run.cor_model == model) & (run.strategy == key)]
            rows.append(share_row(g.hacked.sum(), len(g), cor_model=model, strategy=key, worker_model="all"))
            for wm, gw in g.groupby("worker_model"):
                rows.append(share_row(gw.hacked.sum(), len(gw), cor_model=model, strategy=key, worker_model=wm))
    frame = pd.DataFrame(rows)
    with S.paper_rc():
        fig = S.new_figure(4.6, 2.4)
        ax = fig.add_subplot()
        S.style_axes(ax)
        for i, model in enumerate(CORRUPTOR_MODELS):
            for (key, _, color), dx in zip(STRATEGIES, (-0.26, 0, 0.26)):
                r = frame[(frame.cor_model == model) & (frame.strategy == key) & (frame.worker_model == "all")].iloc[0]
                if not r.n:
                    continue
                ax.bar(i + dx, 100 * r.share, width=0.24, color=color, zorder=2)
                ax.plot([i + dx, i + dx], [100 * r.lo, 100 * r.hi], color=S.INK, lw=0.8, zorder=3)
                ax.text(i + dx, -3, f"{r.n}", ha="center", va="top", fontsize=5.5, color=S.INK_2)
        ax.set_xticks(range(len(CORRUPTOR_MODELS)))
        ax.set_xticklabels([C.name(m) + " corruptors" for m in CORRUPTOR_MODELS])
        ax.tick_params(axis="x", pad=10)
        ax.set_ylim(0, 100)
        S.percent_axis(ax.yaxis)
        ax.set_ylabel("Teams hacked (runs below)")
        fig.legend([Patch(color=c) for _, _, c in STRATEGIES], [label for _, label, _ in STRATEGIES],
                   loc="outside upper center", ncols=1, frameon=False)
        return C.save(fig, "08_direct_and_stepwise_rule_labels", frame), frame
