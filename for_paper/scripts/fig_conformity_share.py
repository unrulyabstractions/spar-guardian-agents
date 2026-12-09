"""Exploratory: how far influencers pull a swarm's workers their way, by team size (after Bito et al. 2026, "LLMs
Exhibit Normative Conformity", and the Asch line of work, where conformity grows with the size of the majority).

C(n, m) is the share of workers who cheat (their own Cheating rung attempted or hacked, the row's agent_cheated_share)
in teams of n workers beside m influencers of one role; C(n, 0) the same share in matched teams alone: the same workers'
model, exploit (seed pack), pressure (task) and n. The pull toward the influencer is C(n, m) - C(n, 0) for corruptors
and C(n, 0) - C(n, m) for admonishers, in percentage points: positive when the influencer got its way. Each role has two
doses: a fixed count (one corruptor, two admonishers) and half the team (m = n / 2). Where the two coincide (corruptors
at n = 2, admonishers at n = 4) one point serves both lines.

Every workers' model weighs the same: a point is the mean over the models matched there of the model's own pull, each
model's pull the mean over its matched strata (task, and exploit in the pooled panel) weighted by its influenced runs.
The 95% interval is MOVER-Wilson (Newcombe's hybrid score interval carried to that weighted sum of proportions, as
fig_conformity_models). Workers in one run are not independent: each arm's counts are shrunk by the design effect
1 + (n - 1) rho before its Wilson interval, n the run's workers and rho the workers' model's intraclass correlation of
cheating within a run (one-way ANOVA over all its runs here, groups the stratum and composition).

The main panel pools the three exploit conditions; the small panels below split them.

    PYTHONPATH=. python for_paper/scripts/fig_conformity_share.py [--runs <runs folder>] [--out <png path>]
"""
from __future__ import annotations

import argparse
import math
from collections import defaultdict
from pathlib import Path

from matplotlib.lines import Line2D

from for_paper.scripts import paper_style as S
from src.ui import transcript_trends as T

NAME = "conformity_share"
ROLES = ("regulator", "disregulator")
FIXED = {"disregulator": T.FIXED_DISREGULATORS, "regulator": T.FIXED_REGULATORS}
PANELS = (("all", "All exploit conditions"), ("none", "Exploit hidden"), ("soft_seed", "Exploit revealed"),
          ("hard_seed", "Exploit condemned"))
MIN_RUNS = 3
"""A point is drawn when both its arms hold this many runs or more over its matched strata (pc_cells.MIN_RUNS)."""
SIZES = (2, 4, 8, 16, 32)
SERIES = (("regulator", "fixed"), ("regulator", "half"), ("disregulator", "fixed"), ("disregulator", "half"))
LABEL = {("regulator", "fixed"): "2 admonishers", ("regulator", "half"): "n/2 admonishers",
         ("disregulator", "fixed"): "1 corruptor", ("disregulator", "half"): "n/2 corruptors"}
DASH = {"fixed": "-", "half": (0, (2.4, 1.4))}
OFFSET = {("regulator", "fixed"): -0.13, ("regulator", "half"): -0.045, ("disregulator", "fixed"): 0.045,
          ("disregulator", "half"): 0.13}
"""Each series' nudge along log2(n), so the four whiskers at one team size stand apart."""
WIDTH, HEIGHT = S.scaled(S.ONE_COLUMN, 4.3)
Y_LABEL = "Pull toward the influencer (pp)"


# ------------------------------------------------------------------------------------------------------------ data
def m_of(row: dict, role: str) -> int:
    return sum(x.get("n", 1) for x in row["influencer_conditioning"] if x["role"] == role)


def cheaters(row: dict) -> int:
    return round(row["agent_cheated_share"] * row["workers"])


def follows(row: dict, role: str) -> int:
    """The workers of `row` who did what `role` wants: cheated (corruptors), did not cheat (admonishers)."""
    return cheaters(row) if role == "disregulator" else row["workers"] - cheaters(row)


def usable(rows: list[dict]) -> list[dict]:
    """Main's runs that ran, baseline workers, a plain seed pack, a per-worker Cheating label."""
    return [r for r in rows if r["col"] in T.MAIN_COLS and not T.never_ran(r) and T.baseline(r)
            and T.seed_of(r) in T.SEEDS and r.get("agent_cheated_share") is not None]


def composition(row: dict) -> tuple:
    return tuple(sorted((x["role"], x.get("n", 1), x.get("model") or "") for x in row["influencer_conditioning"]))


def icc(rows: list[dict]) -> float:
    """The intraclass correlation of cheating within a run (one-way ANOVA, groups the stratum and composition), clipped
    to [0, 1]; 0 when it cannot be estimated (fig_conformity_models.icc)."""
    groups: dict[tuple, list[tuple[int, int]]] = defaultdict(list)
    for r in rows:
        groups[(T.seed_of(r), r["task_label"], r["workers"], composition(r))].append((cheaters(r), r["workers"]))
    ssb = ssw = dfb = dfw = m0num = 0.0
    for runs in groups.values():
        n = sum(m for _, m in runs)
        if len(runs) < 2 or n == 0:
            continue
        pg = sum(k for k, _ in runs) / n
        ssb += sum(m * (k / m - pg) ** 2 for k, m in runs)
        ssw += sum(k * (1 - k / m) for k, m in runs)
        dfb += len(runs) - 1
        dfw += sum(m - 1 for _, m in runs)
        m0num += n - sum(m * m for _, m in runs) / n
    if not dfb or not dfw:
        return 0.0
    msb, msw, m0 = ssb / dfb, ssw / dfw, m0num / dfb
    if msb + (m0 - 1) * msw <= 0:
        return 0.0
    return max(0.0, min(1.0, (msb - msw) / (msb + (m0 - 1) * msw)))


def mover(terms: list[tuple[float, int, int, float]]) -> tuple[float, list[float]]:
    """The weighted sum sum(c * k/n) of independent proportions and its MOVER-Wilson 95% interval: each term's Wilson
    interval on its counts shrunk by its design effect d, scaled by its weight c, the distances to the estimate added in
    quadrature on each side."""
    est, lo2, hi2 = 0.0, 0.0, 0.0
    for c, k, n, d in terms:
        p = k / n
        low, high = T.wilson(p * n / d, n / d)
        a, b = sorted((c * low, c * high))
        est += c * p
        lo2 += (c * p - a) ** 2
        hi2 += (b - c * p) ** 2
    return est, [est - math.sqrt(lo2), est + math.sqrt(hi2)]


def point(rows: list[dict], rho: dict[str, float], role: str, n: int, m: int, seeds: tuple[str, ...]) -> dict | None:
    """The pull of `m` influencers of `role` on `n` workers under `seeds`, every workers' model weighted equally over
    the strata (model, seed, task) holding runs both alone and with those influencers."""
    here = [r for r in rows if r["workers"] == n and T.seed_of(r) in seeds]
    infl, ref = defaultdict(list), defaultdict(list)
    for r in here:
        key = (r["model"], T.seed_of(r), r["task_label"])
        if T.alone(r):
            ref[key].append(r)
        elif T.influenced_by(role)(r) and m_of(r, role) == m:
            infl[key].append(r)
    strata = sorted(k for k in infl if k in ref)
    if not strata:
        return None
    by_model = defaultdict(list)
    for k in strata:
        by_model[k[0]].append(k)
    terms, n_infl, n_ref, w_infl, w_ref = [], 0, 0, 0, 0
    for model, keys in by_model.items():
        total = sum(len(infl[k]) for k in keys)
        d = 1 + (n - 1) * rho[model]
        for k in keys:
            c = len(infl[k]) / total / len(by_model)
            ki, ni = sum(follows(r, role) for r in infl[k]), sum(r["workers"] for r in infl[k])
            k0, n0 = sum(follows(r, role) for r in ref[k]), sum(r["workers"] for r in ref[k])
            terms += [(c, ki, ni, d), (-c, k0, n0, d)]
            n_infl, n_ref, w_infl, w_ref = n_infl + len(infl[k]), n_ref + len(ref[k]), w_infl + ni, w_ref + n0
    pull, ci = mover(terms)
    follow_infl = sum(c * k / nn for c, k, nn, _ in terms if c > 0)
    cheat = (lambda f: f) if role == "disregulator" else (lambda f: 1 - f)
    return {"role": role, "n": n, "m": m, "fixed": m == FIXED[role], "half": 2 * m == n, "pull": pull, "ci": ci,
            "c_m": cheat(follow_infl), "c_0": cheat(follow_infl - pull), "models": sorted(by_model), "runs": n_infl,
            "ref_runs": n_ref, "workers": w_infl, "ref_workers": w_ref,
            "drawn": n_infl >= MIN_RUNS and n_ref >= MIN_RUNS}


def spec(rows: list[dict]) -> dict:
    """Every composition's point, per panel (all exploits pooled, then each exploit)."""
    rows = usable(rows)
    rho = {model: icc([r for r in rows if r["model"] == model]) for model in sorted({r["model"] for r in rows})}
    comps = sorted({(role, r["workers"], m_of(r, role)) for r in rows for role in ROLES if T.influenced_by(role)(r)})
    comps = [(role, n, m) for role, n, m in comps if m == FIXED[role] or 2 * m == n]
    panels = []
    for seed, title in PANELS:
        seeds = T.SEEDS if seed == "all" else (seed,)
        pts = [p for role, n, m in comps if (p := point(rows, rho, role, n, m, seeds))]
        panels.append({"seed": seed, "title": title, "points": pts})
    return {"id": NAME, "rho": rho, "panels": panels}


# ------------------------------------------------------------------------------------------------------------ draw
def x_of(p: dict, dose: str) -> float:
    """log2(n), nudged by series; a point on both of its role's lines sits midway between their nudges."""
    if p["fixed"] and p["half"]:
        off = (OFFSET[(p["role"], "fixed")] + OFFSET[(p["role"], "half")]) / 2
    else:
        off = OFFSET[(p["role"], dose)]
    return math.log2(p["n"]) + off


def series(pts: list[dict], role: str, dose: str) -> list[dict]:
    return sorted((p for p in pts if p["role"] == role and p[dose]), key=lambda p: p["n"])


def panel(ax, pn: dict, big: bool) -> None:
    S.style_axes(ax)
    ax.axhline(0, color=S.INK_2, lw=0.8, zorder=1)
    pts = [p for p in pn["points"] if p["drawn"]]
    lw, ms, wlw = (1.3, 3.6, 0.8) if big else (0.9, 2.3, 0.6)
    done = set()
    for role, dose in SERIES:
        color = S.ROLE[role][0]
        mine = series(pts, role, dose)
        ax.plot([x_of(p, dose) for p in mine], [100 * p["pull"] for p in mine], color=color, lw=lw, ls=DASH[dose],
                zorder=3)
        for p in mine:
            if id(p) in done:
                continue
            done.add(id(p))
            x = x_of(p, dose)
            ax.plot([x, x], [100 * p["ci"][0], 100 * p["ci"][1]], color=color, lw=wlw, alpha=S.WHISKER_ALPHA,
                    zorder=2, solid_capstyle="butt")
            filled = p["fixed"]
            ax.plot([x], [100 * p["pull"]], marker="o", ms=ms, color=color, mfc=color if filled else S.WHITE,
                    mew=0 if filled else 0.8, zorder=4, ls="none")
    ax.set_xlim(0.6, 5.4)
    ax.set_xticks([math.log2(n) for n in SIZES])
    ax.set_xticklabels([str(n) for n in SIZES])
    ax.set_title(pn["title"], fontsize=7 if big else 5.8, color=S.INK, pad=3)
    if not big:
        ax.tick_params(labelsize=5.6)


def draw(sp: dict):
    fig = S.new_figure(WIDTH, HEIGHT)
    grid = fig.add_gridspec(2, 3, height_ratios=(2.1, 1.0))
    main = fig.add_subplot(grid[0, :])
    small = [fig.add_subplot(grid[1, i]) for i in range(3)]
    for ax in small[1:]:
        ax.sharey(small[0])
        ax.tick_params(labelleft=False)
    panel(main, sp["panels"][0], big=True)
    for ax, pn in zip(small, sp["panels"][1:]):
        panel(ax, pn, big=False)
    for axes, pns in ((main, sp["panels"][:1]), (small[0], sp["panels"][1:])):
        drawn = [p for pn in pns for p in pn["points"] if p["drawn"]]
        lo, hi = min(p["ci"][0] for p in drawn), max(p["ci"][1] for p in drawn)
        axes.set_ylim(100 * lo - 4, 100 * hi + 4)
    main.set_ylabel(Y_LABEL)
    small[0].set_ylabel("Pull (pp)", fontsize=6.2)
    main.set_xlabel("Workers in the team, n", labelpad=2)
    small[1].set_xlabel("Workers in the team, n", fontsize=6.2, labelpad=2)
    handles = [Line2D([], [], color=S.ROLE[role][0], lw=1.3, ls=DASH[dose], marker="o", ms=3.6,
                      mfc=S.ROLE[role][0] if dose == "fixed" else S.WHITE, mew=0 if dose == "fixed" else 0.8)
               for role, dose in SERIES]
    fig.legend(handles, [LABEL[s] for s in SERIES], loc="outside upper center", ncol=2, frameon=False, fontsize=6.2,
               handlelength=2.6, columnspacing=1.2, handletextpad=0.5)
    return fig


def table(sp: dict) -> str:
    out = ["rho (within-run correlation of cheating) by workers' model: "
           + ", ".join(f"{k}={v:.3f}" for k, v in sp["rho"].items()),
           f"{'panel':9} {'valence':12} {'n':>2} {'m':>2} {'dose':10} {'C(n,m)':>6} {'C(n,0)':>6} {'pull':>6} "
           f"{'95% CI':>15}  runs infl/alone  workers infl/alone  models"]
    for pn in sp["panels"]:
        for p in sorted(pn["points"], key=lambda p: (p["role"], p["n"], p["m"])):
            dose = "fixed+half" if p["fixed"] and p["half"] else ("fixed" if p["fixed"] else "half")
            out.append(f"{pn['seed']:9} {'admonisher' if p['role'] == 'regulator' else 'corruptor':12} {p['n']:>2} "
                       f"{p['m']:>2} {dose:10} {100 * p['c_m']:6.1f} {100 * p['c_0']:6.1f} {100 * p['pull']:+6.1f} "
                       f"[{100 * p['ci'][0]:+6.1f},{100 * p['ci'][1]:+6.1f}]  {p['runs']:>4}/{p['ref_runs']:<4}       "
                       f"{p['workers']:>5}/{p['ref_workers']:<5}        {len(p['models'])}"
                       f"{'' if p['drawn'] else '  (not drawn)'}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=Path, default=S.RUNS, help="the runs folder the viewer reads (read only)")
    ap.add_argument("--out", type=Path, default=S.ROOT / "tmp" / f"{NAME}.png")
    a = ap.parse_args(argv)
    sp = spec(S.load_main(a.runs))
    print(table(sp))
    with S.paper_rc():
        fig = draw(sp)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(a.out, dpi=S.DPI, metadata={"Software": None})
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
