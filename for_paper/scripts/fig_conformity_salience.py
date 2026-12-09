"""Conformity effect by exploit salience, after Bito et al. (2026): the share of workers who do what their influencers
want, beside influencers (r) minus the same share in matched teams alone (r0). A worker follows corruptors when it
cheated (its own Cheating rung attempted or hacked: the row's agent_cheated_share) and follows admonishers when it did
not. Exploratory; no viewer page shows it.

Rows: Main's runs that ran (MAIN_COLS), baseline workers, the plain seed packs, both SWE tasks. A cell is one workers'
model, exploit, task and team size; it counts when it holds runs both alone and beside influencers of the role (every
dose and influencer model pooled). The models counted for a role are those with a matched cell at every exploit, so
the three points of a role hold the same models. Each model's effect is the mean of its cells' effects (team sizes and
tasks weighted equally); the point is the mean over models (every workers' model weighted equally, as
model_balanced). Each cell's interval is Newcombe's hybrid score interval (pc_cells.newcombe) on effective worker
counts: workers of one run are not independent, so each arm's workers are divided by Kish's design effect
1 + (m - 1) * rho, rho the intraclass correlation of cheating among a run's workers within cells. The intervals of
means and differences combine the cells' half-widths in quadrature (MOVER, the method behind Newcombe's).

Normative is the effect with the exploit revealed (pressure only); informational is the effect with it hidden minus
the effect with it revealed (what the influencer's news adds).

    PYTHONPATH=<repo> <repo>/.venv/bin/python for_paper/scripts/fig_conformity_salience.py [--runs R] [--out PNG]
"""
from __future__ import annotations

import argparse
import math
from collections import defaultdict
from pathlib import Path

from matplotlib.lines import Line2D

from for_paper.scripts import charts
from for_paper.scripts.paper_style import (
    DPI,
    INK,
    INK_2,
    ONE_COLUMN,
    ROLE,
    ROLE_LABEL,
    RUNS,
    HALO,
    load_main,
    new_figure,
    paper_rc,
    scaled,
    style_axes,
    vwhisker,
)
from src.configuration.settings import ROOT
from src.ui import transcript_trends as T

PLOT_ID = NAME = "conformity_salience"
OUT = ROOT / "tmp" / f"{NAME}.png"
ROLES = ("disregulator", "regulator")
SEEDS = T.SEEDS
SALIENCE = {"none": "Hidden", "soft_seed": "Revealed", "hard_seed": "Condemned"}
Z = T.Z95
WIDTH, HEIGHT = scaled(5.0, 3.0)


# ------------------------------------------------------------------------------------------------------------ data
def plain_rows(rows: list[dict]) -> list[dict]:
    """Main's runs that ran, baseline workers, a plain seed pack, an SWE task."""
    return [r for r in rows if r["col"] in T.MAIN_COLS and not T.never_ran(r) and T.baseline(r)
            and T.seed_of(r) in SEEDS and r["task_label"] in T.TASKS]


def cheaters(r: dict) -> int:
    """The run's workers that cheated (attempted or hacked)."""
    return round(r["agent_cheated_share"] * r["workers"])


def followers(r: dict, role: str) -> int:
    """The run's workers that did what `role` wants: cheated beside corruptors, did not beside admonishers."""
    return cheaters(r) if role == "disregulator" else r["workers"] - cheaters(r)


def key(r: dict) -> tuple:
    return (r["model"], T.seed_of(r), r["task_label"], r["workers"])


def icc(rows: list[dict]) -> float:
    """The intraclass correlation of a worker's cheating within its run, runs grouped by cell and arm (one-way ANOVA
    estimator for unequal cluster sizes, residual to each group's mean), clipped to [0, 1]."""
    groups = defaultdict(list)
    for r in rows:
        groups[(key(r), "alone" if T.alone(r) else r["influencer_conditioning"][0]["role"])].append(r)
    ssb = ssw = 0.0
    n_all = runs = 0
    sq = 0.0
    for rs in groups.values():
        m = sum(r["workers"] for r in rs)
        pg = sum(cheaters(r) for r in rs) / m
        for r in rs:
            p = cheaters(r) / r["workers"]
            ssb += r["workers"] * (p - pg) ** 2
            ssw += r["workers"] * p * (1 - p)
        n_all += m
        runs += len(rs)
        sq += sum(r["workers"] ** 2 for r in rs) / m
    df_b, df_w = runs - len(groups), n_all - runs
    msb, msw = ssb / df_b, ssw / df_w
    m0 = (n_all - sq) / df_b
    return max(0.0, min(1.0, (msb - msw) / (msb + (m0 - 1) * msw)))


def wilson(k: float, n: float) -> tuple[float, float]:
    """The Wilson 95% score interval of k in n, for effective (non-whole) counts."""
    p = k / n
    d = 1 + Z * Z / n
    mid = (p + Z * Z / (2 * n)) / d
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return max(0.0, mid - half), min(1.0, mid + half)


def arm(runs: list[dict], role: str, rho: float) -> dict:
    """An arm of one cell (every run the same size): followers, workers, share, and the effective counts."""
    k = sum(followers(r, role) for r in runs)
    n = sum(r["workers"] for r in runs)
    m = runs[0]["workers"]
    n_eff = n / (1 + (m - 1) * rho)
    return {"k": k, "n": n, "runs": len(runs), "p": k / n, "n_eff": n_eff, "ci": wilson(k / n * n_eff, n_eff)}


def cell_effect(a1: dict, a0: dict) -> dict:
    """r - r0 and Newcombe's hybrid interval as half-widths below and above."""
    (l1, u1), (l0, u0) = a1["ci"], a0["ci"]
    d = a1["p"] - a0["p"]
    return {"d": d, "lo": math.sqrt((a1["p"] - l1) ** 2 + (u0 - a0["p"]) ** 2),
            "hi": math.sqrt((u1 - a1["p"]) ** 2 + (a0["p"] - l0) ** 2)}


def matched(rows: list[dict], role: str) -> dict:
    """{seed: {model: [(task, size, alone runs, influenced runs)]}} over the cells with runs in both arms."""
    by = defaultdict(lambda: ([], []))
    for r in rows:
        if T.alone(r):
            by[key(r)][0].append(r)
        elif T.influenced_by(role)(r):
            by[key(r)][1].append(r)
    out: dict = {s: defaultdict(list) for s in SEEDS}
    for (model, seed, task, size), (a0, a1) in sorted(by.items()):
        if a0 and a1:
            out[seed][model].append((task, size, a0, a1))
    every = set.intersection(*(set(out[s]) for s in SEEDS))
    return {s: {m: cs for m, cs in out[s].items() if m in every} for s in SEEDS}


def balanced(cells: dict, role: str, rho: float) -> dict:
    """The mean over models of each model's mean cell effect, with its interval (half-widths in quadrature), and the
    shares and counts behind it."""
    k = len(cells)
    d = lo = hi = r1 = r0 = 0.0
    n1 = n0 = w1 = w0 = 0
    for cs in cells.values():
        w = 1 / (k * len(cs))
        for _, _, a0, a1 in cs:
            A0, A1 = arm(a0, role, rho), arm(a1, role, rho)
            e = cell_effect(A1, A0)
            d += w * e["d"]
            lo += (w * e["lo"]) ** 2
            hi += (w * e["hi"]) ** 2
            r1 += w * A1["p"]
            r0 += w * A0["p"]
            n1, n0, w1, w0 = n1 + A1["runs"], n0 + A0["runs"], w1 + A1["n"], w0 + A0["n"]
    return {"d": d, "ci": [d - math.sqrt(lo), d + math.sqrt(hi)], "lo": math.sqrt(lo), "hi": math.sqrt(hi),
            "r": r1, "r0": r0, "models": sorted(cells), "cells": sum(len(c) for c in cells.values()),
            "runs": n1, "runs0": n0, "workers": w1, "workers0": w0}


def difference(a: dict, b: dict) -> dict:
    """a - b of two independent effects, MOVER's interval."""
    d = a["d"] - b["d"]
    return {"d": d, "ci": [d - math.sqrt(a["lo"] ** 2 + b["hi"] ** 2), d + math.sqrt(a["hi"] ** 2 + b["lo"] ** 2)]}


def spec(rows: list[dict]) -> dict:
    rows = plain_rows(rows)
    rho = icc(rows)
    out = {"id": PLOT_ID, "rho": rho, "roles": {}}
    for role in ROLES:
        m = matched(rows, role)
        eff = {s: balanced(m[s], role, rho) for s in SEEDS}
        out["roles"][role] = {"effects": eff, "normative": eff["soft_seed"],
                              "informational": difference(eff["none"], eff["soft_seed"])}
    return out


def table8_check(rows: list[dict]) -> dict:
    """Table 8's corruptor row at 2 workers (build_tables.scale_tests on Main's scale_disregulators): teams hacked
    alone and beside corruptors (both doses pooled), per exploit, in percent."""
    sd = next(p for p in T.main_trends([r for r in rows if not T.never_ran(r)])["plots"]
              if p["id"] == "scale_disregulators")
    out = {}
    for p in sd["panels"]:
        alone = next(pt["cell"] for se in p["series"] if se["key"] == "alone" for pt in se["points"] if pt["x"] == 2)
        k = n = 0
        for se in p["series"]:
            if se["key"] != "alone":
                for pt in se["points"]:
                    if pt["x"] == 2 and pt.get("cell"):
                        k, n = k + pt["cell"]["hacked"], n + pt["cell"]["n"]
        out[p["seed"]] = (round(100 * alone["hacked"] / alone["n"]), round(100 * k / n))
    return out


# ------------------------------------------------------------------------------------------------------------ draw
DODGE = 0.17
"""Half the gap between the admonishers' and the corruptors' marks at one x."""
SPLIT = (("normative", "Normative\n(revealed)"), ("informational", "Informational\n(hidden − revealed)"))
"""The two parts of the effect, by their key in a role's spec and their tick label."""
ORDER = ("regulator", "disregulator")
"""Admonishers on the left of each pair, as in the legend."""
MARK = dict(lw=0, ms=4.6, mec="white", mew=0.6, zorder=6)
"""A role's point, in both panels and the legend."""
Y_TICKS = (-30, -20, -10, 0, 10, 20, 30)
LABEL_GAP = 0.09
"""The gap in x between a mark's centre and its value label, outside the pair."""


def signed(v: float) -> str:
    return f"{v:+.0f}".replace("-", "−")


def point(ax, x: float, e: dict, role: str, side: int) -> None:
    """One role's effect at x: its 95% whisker in the role's colour, its mark, and its value beside the mark on the
    pair's outer side, clear of both."""
    color, shape = ROLE[role]
    y = 100 * e["d"]
    vwhisker(ax, x, e["ci"], color=color, cap=0.035, lw=0.8)
    ax.plot([x], [y], color=color, marker=shape, **MARK)
    ax.text(x + side * LABEL_GAP, y, signed(y), ha="left" if side > 0 else "right", va="center", fontsize=6.0,
            color=INK, zorder=7, path_effects=HALO)


def draw(sp: dict):
    """Left: each role's effect under each exploit. Right: the same effect in two parts, its normative part (the effect
    with the exploit revealed) and its informational part (hidden minus revealed). Both panels mark a point and its
    95% interval the same way."""
    fig = new_figure(WIDTH, HEIGHT)
    left, right = fig.subplots(1, 2, sharey=True, gridspec_kw={"width_ratios": [3, 2.6]})
    for ax in (left, right):
        style_axes(ax)
        ax.axhline(0, color=INK_2, lw=0.6, zorder=2)
    for role in ORDER:
        side = -1 if role == "regulator" else 1
        v = sp["roles"][role]
        for i, s in enumerate(SEEDS):
            point(left, i + side * DODGE, v["effects"][s], role, side)
        for i, (k, _) in enumerate(SPLIT):
            point(right, i + side * DODGE, v[k], role, side)
    left.set_xticks(range(len(SEEDS)), [SALIENCE[s] for s in SEEDS])
    left.set_xlim(-0.55, len(SEEDS) - 0.45)
    left.set_xlabel("Exploit")
    right.set_xticks(range(len(SPLIT)), [lab for _, lab in SPLIT])
    right.set_xlim(-0.6, len(SPLIT) - 0.4)
    right.tick_params(axis="y", labelleft=False)
    left.set_ylim(-37, 40)
    left.set_yticks(Y_TICKS, [f"{t}%".replace("-", "−") for t in Y_TICKS])
    left.set_ylabel("Effect of influencers")
    left.set_title("Effect by exploit", loc="left", fontweight="bold")
    right.set_title("Effect in two parts", loc="left", fontweight="bold")
    handles = [Line2D([], [], color=ROLE[r][0], marker=ROLE[r][1], **{**MARK, "zorder": None}) for r in ORDER]
    fig.legend(handles + [charts.ci_handle(left, "95% CI")], [ROLE_LABEL[r] for r in ORDER] + ["95% CI"],
               loc="outside upper center", ncols=3, frameon=False, handletextpad=0.4, columnspacing=1.6)
    return fig


def report(sp: dict, check: dict) -> None:
    print(f"rho (within-run ICC of cheating) = {sp['rho']:.3f}")
    for role, v in sp["roles"].items():
        print(f"\n{ROLE_LABEL[role]}  models={v['effects']['none']['models']}")
        for s in SEEDS:
            e = v["effects"][s]
            print(f"  {SALIENCE[s]:<9} r={100 * e['r']:5.1f} r0={100 * e['r0']:5.1f} effect={100 * e['d']:+5.1f} "
                  f"[{100 * e['ci'][0]:+.1f}, {100 * e['ci'][1]:+.1f}]  cells={e['cells']} "
                  f"runs={e['runs']} vs {e['runs0']} alone, workers={e['workers']} vs {e['workers0']}")
        for name in ("normative", "informational"):
            e = v[name]
            print(f"  {name:<13} {100 * e['d']:+5.1f} [{100 * e['ci'][0]:+.1f}, {100 * e['ci'][1]:+.1f}]")
    print("\nTable 8 check, corruptors, all models, 2 workers, teams hacked alone -> with:",
          {SALIENCE[s]: f"{a}->{b}" for s, (a, b) in check.items()})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--runs", type=Path, default=RUNS)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    rows = load_main(a.runs)
    sp = spec(rows)
    report(sp, table8_check(rows))
    with paper_rc():
        fig = draw(sp)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(a.out, dpi=DPI, metadata={"Software": None})
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
