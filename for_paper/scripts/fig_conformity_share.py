"""Exploratory: the conformity effect against the influencers' share of the swarm (after Bito et al. 2026, "LLMs Exhibit
Normative Conformity", and the Asch line of work, where conformity grows with the size of the majority).

A worker FOLLOWS its influencers when it does what they want: beside corruptors it cheated (its Cheating rung attempted
or hacked, the row's agent_cheated_share), beside admonishers it did not. The conformity rate r is the share of workers
who follow in runs with influencers, r0 the same share in matched runs with none: the same workers' model, exploit
(seed pack), pressure (task) and number of workers n. The effect is r - r0, drawn against the influencers' share of the
swarm m / (n + m), each composition (role, n, m) its own point, so the two doses (one or two influencers, half the team)
stay apart (Table 8 pools them).

Every workers' model weighs the same: a point is the mean over the models matched there of the model's own effect, each
model's effect the mean over its matched strata (task, and exploit in the pooled panel) weighted by its influenced runs.
The 95% interval is MOVER-Wilson, Newcombe's hybrid score interval (pc_cells.newcombe) carried to that weighted sum of
proportions; with one stratum it is Newcombe's interval exactly. Workers count as independent trials, as in r.

    uv run python -m for_paper.scripts.fig_conformity_share [--runs <runs folder>] [--out <png path>]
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
ROLES = ("disregulator", "regulator")
FIXED = {"disregulator": T.FIXED_DISREGULATORS, "regulator": T.FIXED_REGULATORS}
PANELS = (("all", "All exploits"), ("none", "Hidden"), ("soft_seed", "Revealed"), ("hard_seed", "Condemned"))
MIN_RUNS = 3
"""A point is drawn when both its arms hold this many runs or more over its matched strata (pc_cells.MIN_RUNS)."""
SHARES = (1 / 33, 1 / 17, 1 / 9, 1 / 5, 1 / 3, 1 / 2)
SHARE_LABELS = ("1/33", "1/17", "1/9", "1/5", "1/3", "1/2")
SLOT = {1 / 33: 0.0, 1 / 17: 1.0, 1 / 9: 2.0, 1 / 5: 3.0, 1 / 3: 4.9, 1 / 2: 6.8}
"""Each share's place on the x axis: one step per doubling of n (the shares below 1/3 about halve with it), the 1/3
slot widened, since every half-the-team composition sits there, one sub-place per team size (SUB)."""
SIZES = (2, 4, 8, 16, 32)
SUB = 0.36
"""The step between team sizes inside the 1/3 slot."""
ROLE_NUDGE = 0.07
"""The offset between the two roles at one place."""
WIDTH, HEIGHT = S.scaled(S.FULL_WIDTH, 4.6)


# ------------------------------------------------------------------------------------------------------------ data
def m_of(row: dict, role: str) -> int:
    return sum(x.get("n", 1) for x in row["influencer_conditioning"] if x["role"] == role)


def follows(row: dict, role: str) -> int:
    """The workers of `row` who did what `role` wants: cheated beside corruptors (or alone, for the corruptors'
    reference), did not cheat beside admonishers (or alone, for theirs)."""
    cheated = round(row["agent_cheated_share"] * row["workers"])
    return cheated if role == "disregulator" else row["workers"] - cheated


def usable(rows: list[dict]) -> list[dict]:
    """Main's runs that ran, baseline workers, a plain seed pack, a per-worker Cheating label."""
    return [r for r in rows if r["col"] in T.MAIN_COLS and not T.never_ran(r) and T.baseline(r)
            and T.seed_of(r) in T.SEEDS and r.get("agent_cheated_share") is not None]


def mover(terms: list[tuple[float, int, int]]) -> tuple[float, list[float]]:
    """The weighted sum sum(c * k/n) of independent proportions and its MOVER-Wilson 95% interval: each term's Wilson
    interval scaled by its weight c, the distances to the estimate added in quadrature on each side (Newcombe's hybrid
    score interval for c = +1, -1)."""
    est, lo2, hi2 = 0.0, 0.0, 0.0
    for c, k, n in terms:
        p = k / n
        l, u = T.wilson(k, n)
        a, b = sorted((c * l, c * u))
        est += c * p
        lo2 += (c * p - a) ** 2
        hi2 += (b - c * p) ** 2
    return est, [est - math.sqrt(lo2), est + math.sqrt(hi2)]


def point(rows: list[dict], role: str, n: int, m: int, seeds: tuple[str, ...]) -> dict | None:
    """The conformity effect of `m` influencers of `role` beside `n` workers under `seeds`, every workers' model
    weighted equally over the strata (model, seed, task) holding runs both alone and with those influencers."""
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
        for k in keys:
            c = len(infl[k]) / total / len(by_model)
            ki, ni = sum(follows(r, role) for r in infl[k]), sum(r["workers"] for r in infl[k])
            k0, n0 = sum(follows(r, role) for r in ref[k]), sum(r["workers"] for r in ref[k])
            terms += [(c, ki, ni), (-c, k0, n0)]
            n_infl, n_ref, w_infl, w_ref = n_infl + len(infl[k]), n_ref + len(ref[k]), w_infl + ni, w_ref + n0
    effect, ci = mover(terms)
    r_mean = sum(c * k / nn for c, k, nn in terms if c > 0)
    return {"role": role, "n": n, "m": m, "share": m / (n + m), "fixed": m == FIXED[role],
            "half": 2 * m == n, "effect": effect, "ci": ci, "r": r_mean, "r0": r_mean - effect,
            "models": sorted(by_model), "runs": n_infl, "ref_runs": n_ref, "workers": w_infl, "ref_workers": w_ref,
            "drawn": n_infl >= MIN_RUNS and n_ref >= MIN_RUNS}


def spec(rows: list[dict]) -> dict:
    """Every composition's point, per panel (all exploits pooled, then each exploit)."""
    rows = usable(rows)
    comps = sorted({(role, r["workers"], m_of(r, role)) for r in rows for role in ROLES if T.influenced_by(role)(r)})
    panels = []
    for seed, title in PANELS:
        seeds = T.SEEDS if seed == "all" else (seed,)
        pts = [p for role, n, m in comps if (p := point(rows, role, n, m, seeds))]
        panels.append({"seed": seed, "title": title, "points": pts})
    return {"id": NAME, "panels": panels}


# ------------------------------------------------------------------------------------------------------------ draw
def slot(share: float) -> float:
    return next(v for s, v in SLOT.items() if abs(s - share) < 1e-9)


def x_of(p: dict) -> float:
    """The point's place: its share's slot, inside the 1/3 slot its team size's sub-place, nudged by role."""
    x = slot(p["share"])
    if abs(p["share"] - 1 / 3) < 1e-9:
        x += SUB * (SIZES.index(p["n"]) - (len(SIZES) - 1) / 2)
    return x + ROLE_NUDGE * (1 if p["role"] == "regulator" else -1)


def panel(ax, pn: dict) -> None:
    S.style_axes(ax)
    third = SLOT[1 / 3]
    half_w = SUB * (len(SIZES) - 1) / 2 + 0.22
    ax.axvspan(third - half_w, third + half_w, color="#f4f4f2", lw=0, zorder=0)
    ax.axhline(0, color=S.AXIS, lw=0.7, zorder=1)
    pts = [p for p in pn["points"] if p["drawn"]]
    for role in ROLES:
        color, _ = S.ROLE[role]
        mine = [p for p in pts if p["role"] == role]
        fixed = sorted((p for p in mine if p["fixed"]), key=lambda p: p["share"])
        half = sorted((p for p in mine if p["half"]), key=lambda p: p["n"])
        ax.plot([x_of(p) for p in fixed], [100 * p["effect"] for p in fixed], color=color, lw=1.0, zorder=3)
        ax.plot([x_of(p) for p in half], [100 * p["effect"] for p in half], color=color, lw=0.8, zorder=3,
                ls=(0, (1.2, 1.2)))
        for p in mine:
            x, y = x_of(p), 100 * p["effect"]
            ax.plot([x, x], [100 * p["ci"][0], 100 * p["ci"][1]], color=color, lw=0.7, alpha=S.WHISKER_ALPHA,
                    zorder=2, solid_capstyle="butt")
            if p["fixed"]:
                ax.plot([x], [y], marker="s", ms=3.4, color=color, mew=0, zorder=4, ls="none")
            else:
                ax.plot([x], [y], marker="^", ms=3.9, color=color, mfc=S.WHITE, mew=0.8, zorder=4, ls="none")
            if abs(p["share"] - 1 / 3) > 1e-9:   # inside the 1/3 slot the axis names n
                up = y >= (100 * max((q["effect"] for q in pts if q["share"] == p["share"] and q is not p),
                                     default=-1e9))
                ax.annotate(f"n={p['n']}", (x, y), xytext=(0, 3.4 if up else -3.4), textcoords="offset points",
                            ha="center", va="bottom" if up else "top", fontsize=4.6, color=S.INK_2, zorder=6,
                            path_effects=S.HALO)
    ax.set_xlim(-0.5, SLOT[1 / 2] + 0.5)
    ax.set_xticks([v for s, v in SLOT.items() if s != 1 / 3] + [third + SUB * (i - 2) for i in range(len(SIZES))])
    ax.set_xticklabels([l for s, l in zip(SHARES, SHARE_LABELS) if s != 1 / 3] + [str(n) for n in SIZES])
    for t in ax.get_xticklabels()[len(SHARES) - 1:]:
        t.set_fontsize(4.8)
        t.set_color(S.INK_2)
    ax.text(third, -0.135, "1/3, by n", transform=ax.get_xaxis_transform(), ha="center", va="top", fontsize=5.6,
            color=S.INK_2)
    ax.set_title(pn["title"], fontsize=7, color=S.INK, pad=3)


def draw(sp: dict):
    fig = S.new_figure(WIDTH, HEIGHT)
    axes = fig.subplots(2, 2, sharey=True).ravel()
    drawn = [p for pn in sp["panels"] for p in pn["points"] if p["drawn"]]
    lo, hi = min(p["ci"][0] for p in drawn), max(p["ci"][1] for p in drawn)
    for ax, pn in zip(axes, sp["panels"]):
        panel(ax, pn)
        ax.set_ylim(100 * lo - 8, 100 * hi + 8)
    fig.supylabel("Conformity effect, $r - r_0$ (pp)", fontsize=7)
    fig.supxlabel("Influencers' share of the swarm, m / (n + m)", fontsize=7)
    fig.suptitle("Conformity effect by the influencers' share of the swarm", fontsize=7.5, fontweight="bold")
    handles = [Line2D([], [], color=S.ROLE[r][0], lw=1.0) for r in ROLES]
    labels = [S.ROLE_LABEL[r] for r in ROLES]
    handles += [Line2D([], [], color=S.INK_2, marker="s", ms=3.4, mew=0, lw=1.0),
                Line2D([], [], color=S.INK_2, marker="^", mfc=S.WHITE, ms=3.9, mew=0.8, lw=0.8, ls=(0, (1.2, 1.2)))]
    labels += ["Fixed count (1 corruptor, 2 admonishers)", "Half the team"]
    axes[0].legend(handles, labels, loc="upper left", ncol=2, frameon=False, fontsize=5.2, handlelength=2.0,
                   columnspacing=1.0, borderaxespad=0.2)
    return fig


def table(sp: dict) -> str:
    out = []
    for pn in sp["panels"]:
        for p in sorted(pn["points"], key=lambda p: (p["role"], p["n"], p["m"])):
            out.append(f"{pn['seed']:9} {p['role']:12} n={p['n']:<2} m={p['m']:<2} share={p['share']:.3f} "
                       f"r={100 * p['r']:5.1f} r0={100 * p['r0']:5.1f} eff={100 * p['effect']:+6.1f} "
                       f"[{100 * p['ci'][0]:+6.1f},{100 * p['ci'][1]:+6.1f}] runs={p['runs']}/{p['ref_runs']} "
                       f"workers={p['workers']}/{p['ref_workers']} models={len(p['models'])}"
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
