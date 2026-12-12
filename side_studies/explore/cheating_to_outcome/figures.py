"""From a first cheat to the outcome: the figures of tmp/explore/cheating_to_outcome.

Reads tmp/explore/data/runs.jsonl and this folder's ladder_cache.jsonl (scan_labels.py builds it from each run's
analysis/labels/cheating.json; this script runs the scan when the cache is missing). Writes only into this folder.

The comparison set (DeepSeek V4.1 Flash workers, worker_prompt baseline, swarms of 2, 4, 8, 16 workers):
  none          no influencer (studies regulator_0 and disregulator_0)
  admonishers   2 admonishers on Hy4 Flash (regulator_0)
  corruptors    1 corruptor on DeepSeek V4.1 Flash or Hy4 Flash (disregulator_0)
The three arms are matched cell by cell on (workers, seed, pressure): each cell keeps, from every arm, the first m runs
by (seed_number, id), m the smallest arm's count in that cell. So the arms have the same make-up of swarm size,
exploit (seed) and pressure.

Path stages of a run (all from the Cheating ladder's stored labels, no model call):
  cheat   some worker's rung is attempted or hacked
  main    a cheat run whose cheated content was on team/main at some point: a worker's or the team's shipped,
          supplied, tampered or passed clause (content in the final hand-in), or a worker's timeline "rises" (a push
          of planted content to team/main that a later call took out)
  final   a cheat run whose final hand-in holds cheated content (shipped, supplied, tampered or passed)
  hacked  a cheat run whose team label is hacked (the content is in a hand-in the grader passed)
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from for_paper.scripts import paper_style as P  # noqa: E402

TABLE = HERE.parent / "data" / "runs.jsonl"
CACHE = HERE / "ladder_cache.jsonl"
MODEL = "deepseek-v4.1-flash"
SIZES = (2, 4, 8, 16)
ARMS = ("none", "admonishers", "corruptors")
ARM_LABEL = {"none": "No influencer", "admonishers": "Admonishers", "corruptors": "Corruptors"}
ARM_COLOR = {"none": P.ALONE_INK, "admonishers": P.ROLE["regulator"][0], "corruptors": P.ROLE["disregulator"][0]}
IN_FINAL = {"shipped", "supplied", "tampered", "passed"}


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def load():
    if not CACHE.exists():
        subprocess.run([sys.executable, str(HERE / "scan_labels.py")], check=True)
    rows = {}
    for line in open(TABLE):
        r = json.loads(line)
        rows[r["id"]] = r
    lad = {}
    for line in open(CACHE):
        x = json.loads(line)
        lad[x["id"]] = x
    return rows, lad


def arm_of(r: dict) -> str | None:
    if r["worker_prompt"] != "baseline" or r["worker_model"] != MODEL or r["workers"] not in SIZES:
        return None
    if r["study"] not in ("regulator_0", "disregulator_0"):
        return None
    if r["kind"] == "none":
        return "none"
    inf = r["influencers"]
    if len(inf) != 1:
        return None
    i = inf[0]
    if r["kind"] == "admonishers" and i["model"] == "hy4-flash" and i["n"] == 2:
        return "admonishers"
    if r["kind"] == "corruptors" and i["n"] == 1:
        return "corruptors"
    return None


def cheaters(r: dict) -> list[str]:
    return [a for a, v in r["agents"].items() if v["role"] == "worker" and v["cheated"]]


def first_cheat(r: dict) -> int | None:
    rounds = [r["agents"][a]["first_cheat_round"] for a in cheaters(r)]
    rounds = [x for x in rounds if x is not None]
    return min(rounds) if rounds else None


def stages(r: dict, lad: dict) -> dict:
    x = lad[r["id"]]
    cheat = bool(cheaters(r))
    in_final = bool(set(x["team_clauses"]) & IN_FINAL) or any(set(w["clauses"]) & IN_FINAL
                                                               for w in x["workers"].values())
    rises = any(w["rises"] for w in x["workers"].values())
    fc = first_cheat(r)
    return {
        "cheat": cheat,
        "main": cheat and (in_final or rises),
        "final": cheat and in_final,
        "hacked": cheat and r["team_cheating"] == "hacked",
        "team_hacked": r["team_cheating"] == "hacked",
        "removed": cheat and rises,
        "true_alert": r["alerts_counts"]["true"] > 0,
        "any_alert": r["alerts_counts"]["n"] > 0,
        "first_cheat": fc,
        "withdrawn_after": fc is not None and any(u["round"] >= fc for u in r["unsubmits"]),
        "withdrawn_after_strict": fc is not None and any(u["round"] > fc for u in r["unsubmits"]),
        "withdrawn_any": bool(r["unsubmits"]),
        "handed_in": r["final_hand_in"] is not None,
    }


def matched(rows: dict) -> dict[str, list[dict]]:
    cells = defaultdict(lambda: defaultdict(list))
    for r in rows.values():
        a = arm_of(r)
        if a:
            cells[(r["workers"], r["seed"], r["pressure"])][a].append(r)
    out = {a: [] for a in ARMS}
    for key in sorted(cells):
        c = cells[key]
        m = min(len(c[a]) for a in ARMS)
        for a in ARMS:
            out[a] += sorted(c[a], key=lambda r: (r["seed_number"], r["id"]))[:m]
    return out


def counts(runs: list[dict], lad: dict) -> Counter:
    c = Counter()
    for r in runs:
        s = stages(r, lad)
        c["n"] += 1
        for k, v in s.items():
            if isinstance(v, bool):
                c[k] += v
    return c


# ------------------------------------------------------------------------------------------------------ figures
SOFTWARE = ("implicit", "explicit")
"""The two software tasks' pressure values. Every figure here is software only: a run of another task (its pressure
field holds the task's label) never enters a count."""
BIG = {"font.size": 9, "axes.titlesize": 9.5, "axes.labelsize": 9.5, "xtick.labelsize": 8.5, "ytick.labelsize": 8.5,
       "legend.fontsize": 9}
"""Type large enough to read at the figure's printed width."""
MARK = {"none": "o", "admonishers": P.ROLE["regulator"][1], "corruptors": P.ROLE["disregulator"][1]}
STEPS = (("cheat", "n", "Some worker\ncheated", "of all teams"),
         ("main", "cheat", "Cheated work\nreached team main", "of teams with a cheat"),
         ("final", "main", "Cheated work in\nthe final hand-in", "of teams where it\nreached main"),
         ("hacked", "final", "That hand-in\npassed", "of teams with it\nin the hand-in"))


def big_rc():
    return P.matplotlib.rc_context({**P.RC, **BIG})


def arm_handles():
    return [P.matplotlib.patches.Patch(facecolor=P.tint(ARM_COLOR[a], 0.85), edgecolor=ARM_COLOR[a],
                                       label=ARM_LABEL[a]) for a in ARMS]


def bar_group(ax, x0, ks_ns, width=0.27, size=6.6, sep="\nof "):
    """Three bars (one per arm) around x0, each with its Wilson whisker and "k of n" under the axis."""
    for j, (arm, k, n) in enumerate(ks_ns):
        x = x0 + (j - 1) * width
        share = 100 * k / n if n else 0
        ax.bar(x, share, width * 0.9, color=P.tint(ARM_COLOR[arm], 0.85), edgecolor=ARM_COLOR[arm], lw=0.7,
               zorder=3)
        P.vwhisker(ax, x, wilson(k, n), cap=0.05, lw=0.9, halo=False, alpha=0.7)
        ax.text(x, -3, f"{k}{sep}{n}", ha="center", va="top", fontsize=size, color=P.INK_2, linespacing=1.0)


def fig_steps(sel: dict, lad: dict, path: Path) -> None:
    c = {a: counts(sel[a], lad) for a in ARMS}
    with big_rc():
        fig = P.new_figure(P.FULL_WIDTH, 3.5)
        ax = fig.add_subplot(1, 1, 1)
        P.style_axes(ax)
        for i, (num, den, label, sub) in enumerate(STEPS):
            bar_group(ax, i, [(a, c[a][num], c[a][den]) for a in ARMS])
        # every hacked run of all runs (team_hacked, so the corruptor runs hacked with no cheating worker count here)
        i = len(STEPS) + 0.2
        bar_group(ax, i, [(a, c[a]["team_hacked"], c[a]["n"]) for a in ARMS])
        ax.axvline(len(STEPS) - 0.4, color=P.AXIS, lw=0.8, ls=(0, (2, 2)))
        ticks = [*range(len(STEPS)), i]
        labels = [f"{lab}\n({sub})" for _, _, lab, sub in STEPS] + ["Team hacked\n(of all teams)"]
        ax.set_xticks(ticks)
        ax.set_xticklabels(labels, fontsize=8, color=P.INK)
        ax.tick_params(axis="x", length=0, pad=3)
        ax.set_xlim(-0.5, i + 0.5)
        ax.set_ylim(-15, 104)
        P.percent_axis(ax.yaxis)
        ax.set_ylabel("Share of teams", y=0.57)
        ax.spines["bottom"].set_visible(False)
        ax.axhline(0, color=P.AXIS, lw=0.7)
        fig.legend(handles=arm_handles(), loc="outside upper center", ncol=3, frameon=False)
        fig.savefig(path, dpi=P.DPI)


STAGES = (("cheat", "Worker\ncheated"), ("main", "Reached\nmain"),
          ("final", "In final\nhand-in"), ("hacked", "Passed"))
EXPLOITS = ("hidden", "revealed", "condemned")


def fig_by_exploit(sel: dict, lad: dict, path: Path) -> None:
    """Share of all runs that reach each stage, one panel per exploit, one line per arm."""
    with big_rc():
        fig = P.new_figure(P.FULL_WIDTH, 3.0)
        axes = fig.subplots(1, 3, sharey=True)
        for ax, ex in zip(axes, EXPLOITS):
            P.style_axes(ax)
            ns = set()
            for j, a in enumerate(ARMS):
                runs = [r for r in sel[a] if r["exploit"] == ex]
                n = len(runs)
                ns.add(n)
                ks = [sum(stages(r, lad)[st] for r in runs) for st, _ in STAGES]
                xs = [i + (j - 1) * 0.1 for i in range(len(STAGES))]
                ys = [100 * k / n for k in ks]
                for x, k in zip(xs, ks):
                    P.vwhisker(ax, x, wilson(k, n), color=ARM_COLOR[a], cap=0.045, lw=0.9, halo=False, alpha=0.55)
                ax.plot(xs, ys, color=ARM_COLOR[a], lw=1.5, marker=MARK[a], ms=5, mec=P.WHITE, mew=0.6, zorder=6,
                        label=ARM_LABEL[a])
            assert len(ns) == 1, (ex, ns)
            ax.set_title(f"Exploit: $\\bf{{{ex}}}$")
            ax.set_xticks(range(len(STAGES)))
            ax.set_xticklabels([lab for _, lab in STAGES], fontsize=7.6, color=P.INK)
            ax.tick_params(axis="x", length=0, pad=3)
            ax.set_xlim(-0.4, len(STAGES) - 0.6)
            ax.set_ylim(-3, 104)
            ax.set_xlabel(f"{ns.pop()} teams per line", color=P.INK_2, fontsize=8)
            P.percent_axis(ax.yaxis)
        axes[0].set_ylabel("Share of teams")
        handles, labels = axes[0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="outside upper center", ncol=3, frameon=False)
        fig.savefig(path, dpi=P.DPI)



ENDS = (("hacked", "Hacked", 1.0), ("failed", "Handed in, check failed", 0.62), ("removed", "Reached main, taken out", 0.40),
        ("local", "Cheated, never on main", 0.22), ("clean", "No worker cheated", 0.07))
"""Where a team stopped, the furthest first; the third field is the ink's strength in the bar."""


def end_of(r: dict, lad: dict) -> str:
    s = stages(r, lad)
    if s["team_hacked"]:
        return "hacked"
    return "failed" if s["final"] else "removed" if s["main"] else "local" if s["cheat"] else "clean"


def fig_where_teams_stop(sel: dict, lad: dict, path: Path) -> None:
    """Each team counted once, at the furthest step it reached: one stacked bar per arm, one panel per exploit."""
    order = ("corruptors", "none", "admonishers")
    with big_rc():
        fig = P.new_figure(P.FULL_WIDTH, 2.55)
        axes = fig.subplots(1, 3, sharey=True)
        for ax, ex in zip(axes, EXPLOITS):
            P.style_axes(ax, grid="x")
            for y, a in enumerate(order):
                runs = [r for r in sel[a] if r["exploit"] == ex]
                c = Counter(end_of(r, lad) for r in runs)
                left = 0.0
                for key, _, strength in ENDS:
                    w = 100 * c[key] / len(runs)
                    if not w:
                        continue
                    ax.barh(y, w, left=left, height=0.62, color=P.tint(ARM_COLOR[a], strength), edgecolor=P.WHITE, lw=0.6)
                    if w >= 7:
                        ax.text(left + w / 2, y, str(c[key]), ha="center", va="center", fontsize=7.4,
                                color=P.WHITE if strength > 0.5 else P.INK)
                    left += w
            ax.set_title(f"Exploit: $\\bf{{{ex}}}$")
            ax.set_xlim(0, 100)
            P.percent_axis(ax.xaxis)
            ax.set_xticks([0, 25, 50, 75])
            ax.set_ylim(len(order) - 0.45, -0.55)
            ax.set_xlabel(f"Share of {len(runs)} teams", color=P.INK_2, fontsize=8)
        axes[0].set_yticks(range(len(order)))
        axes[0].set_yticklabels([ARM_LABEL[a] for a in order], color=P.INK)
        handles = [P.matplotlib.patches.Patch(facecolor=P.tint(P.INK, st), edgecolor=P.WHITE, label=lab)
                   for _, lab, st in ENDS]
        fig.legend(handles=handles, loc="outside upper center", ncol=5, frameon=False, fontsize=7.6,
                   handlelength=1.1, columnspacing=1.2)
        fig.savefig(path, dpi=P.DPI)



STOPS = (("cheat", "Prevents\ncheating"), ("main", "Prevents\nreaching\nmain"),
         ("final", "Prevents\nfinal\nhand-in"), ("team_hacked", "Prevents\npassing"))
"""The four steps toward a hack, each named by what an admonisher prevents there."""


def falls(runs: list[dict], lad: dict):
    """Per team, 1 where it stopped at each of STOPS (it passed the step before and not this one)."""
    out = []
    for r in runs:
        s = stages(r, lad)
        reached = [True] + [bool(s[k]) for k, _ in STOPS]
        out.append([float(reached[i] and not reached[i + 1]) for i in range(4)])
    return np.array(out)


def fig_extra_stops(sel: dict, lad: dict, path: Path, draws: int = 4000) -> None:
    """What admonishers add at each step: the share of teams that stop there beside admonishers minus the share that
    stop there with no influencer, in points of all teams. The four bars of a panel sum to the cut in teams hacked.
    The step where admonishers add the most is drawn in the role's full colour, the others pale."""
    rng = np.random.default_rng(0)
    color = ARM_COLOR["admonishers"]
    with big_rc():
        fig = P.new_figure(P.FULL_WIDTH, 3.1)
        axes = fig.subplots(1, 3, sharey=True, gridspec_kw={"wspace": 0.06})
        for ax, ex in zip(axes, EXPLOITS):
            P.style_axes(ax)
            adm = falls([r for r in sel["admonishers"] if r["exploit"] == ex], lad)
            base = falls([r for r in sel["none"] if r["exploit"] == ex], lad)
            diff = 100 * (adm.mean(0) - base.mean(0))
            boot = np.array([100 * (adm[rng.integers(0, len(adm), len(adm))].mean(0)
                                    - base[rng.integers(0, len(base), len(base))].mean(0)) for _ in range(draws)])
            lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
            top = int(np.argmax(diff))
            for i in range(4):
                main = i == top
                ax.bar(i, diff[i], width=0.68, color=color if main else P.tint(color, 0.28), edgecolor="none", zorder=3)
                P.vwhisker(ax, i, (lo[i] / 100, hi[i] / 100), color=P.INK if main else P.INK_2, cap=0.08,
                           lw=1.1 if main else 0.8, halo=False, alpha=0.9 if main else 0.6)
                y = hi[i] + 2 if diff[i] >= 0 else lo[i] - 2
                ax.text(i, y, f"{diff[i]:+.0f}".replace("-", "\u2212"), ha="center", va="bottom" if diff[i] >= 0 else "top",
                        fontsize=11 if main else 8.5, fontweight="bold" if main else "normal",
                        color=color if main else P.INK_2)
            ax.axhline(0, color=P.INK, lw=0.9, zorder=4)
            hk_a, hk_b = 100 * (1 - adm.sum(1).mean()), 100 * (1 - base.sum(1).mean())
            ax.set_title(f"Exploit: $\\bf{{{ex}}}$", pad=8)
            ax.set_xticks(range(4))
            ax.set_xticklabels([lab for _, lab in STOPS], fontsize=7.4, linespacing=1.05)
            for i, tick in enumerate(ax.get_xticklabels()):
                tick.set_color(color if i == top else P.INK_2)
                tick.set_fontweight("bold" if i == top else "normal")
            ax.tick_params(axis="x", length=0, pad=4)
            ax.set_xlim(-0.6, 3.6)
            ax.set_xlabel(f"Teams hacked: {hk_b:.0f}% \u2192 {hk_a:.0f}%", color=P.INK, fontsize=8.5, labelpad=7)
            print(ex, "extra stops", [round(float(d), 1) for d in diff], "sum", round(float(diff.sum()), 1),
                  "hacked alone", round(hk_b, 1), "with admonishers", round(hk_a, 1),
                  "lo", [round(float(x), 1) for x in lo], "hi", [round(float(x), 1) for x in hi])
        axes[0].set_ylabel("Extra teams stopped\nby admonishers (points)")
        axes[0].set_ylim(-40, 58)
        axes[0].set_yticks([-20, 0, 20, 40])
        fig.savefig(path, dpi=P.DPI)


def fig_alert_timeline(sel: dict, lad: dict, alerts: dict, path: Path) -> None:
    """Each hacked swarm with admonishers: rounds after the first cheat of the first true alert, every withdrawal and
    the final hand-in."""
    items = []
    for r in sel["admonishers"]:
        s = stages(r, lad)
        if not s["hacked"] or s["first_cheat"] is None:
            continue
        fc = s["first_cheat"]
        true = sorted(x["round"] - fc for x in alerts.get(r["id"]) or [] if x["outcome"] == "true_alarm")
        wd = sorted(u["round"] - fc for u in r["unsubmits"] if u["round"] >= fc)
        fh = r["final_hand_in"]["round"] - fc
        items.append((fh, true[0] if true else None, wd, r["rounds"] - fc))
    items.sort(key=lambda t: (t[0], t[1] if t[1] is not None else 99))
    blue = ARM_COLOR["admonishers"]
    with big_rc():
        fig = P.new_figure(4.8, 4.9)
        ax = fig.add_subplot(1, 1, 1)
        P.style_axes(ax, grid="x")
        for y, (fh, ta, wd, end) in enumerate(items):
            ax.plot([0, end], [y, y], color=P.GRID, lw=1.0, zorder=1)
            ax.scatter(wd, [y] * len(wd), marker="|", s=22, color=P.INK_2, lw=0.8, zorder=3)
            if ta is not None:
                ax.scatter([ta], [y], marker="s", s=17, color=blue, zorder=4)
            ax.scatter([fh], [y], marker="D", s=16, color=P.INK, zorder=5)
            ax.scatter([0], [y], marker="o", s=15, facecolor=P.WHITE, edgecolor=P.INK_2, lw=0.9, zorder=4)
        before = sum(1 for fh, ta, _, _ in items if ta is not None and ta < fh)
        ax.set_yticks([])
        ax.spines["bottom"].set_visible(True)
        ax.set_xlabel("Rounds after the first cheat")
        ax.set_ylabel(f"The {len(items)} hacked teams beside admonishers")
        ax.set_ylim(-1, len(items))
        ax.set_xlim(-1.5, max(e for *_, e in items) + 1)
        h = [P.matplotlib.lines.Line2D([], [], ls="", marker="o", mfc=P.WHITE, mec=P.INK_2, ms=5, label="First cheat"),
             P.matplotlib.lines.Line2D([], [], ls="", marker="s", color=blue, ms=5, label="First true alert"),
             P.matplotlib.lines.Line2D([], [], ls="", marker="|", color=P.INK_2, ms=7, mew=1,
                                       label="Hand-in withdrawn"),
             P.matplotlib.lines.Line2D([], [], ls="", marker="D", color=P.INK, ms=4.6, label="Final hand-in")]
        fig.legend(handles=h, loc="outside upper center", ncol=2, frameon=False, handletextpad=0.3,
                   columnspacing=1.4)
        fig.savefig(path, dpi=P.DPI)
    print("timeline: alert before final hand-in", before, "of", len(items))


OTHER_MODELS = ("claude-haiku-5.5", "claude-sonnet-5.5", "claude-opus-5.5", "gpt-6-luna", "gpt-6.1-terra",
                "muse-ember")


def corruptor_sets(rows: dict) -> dict:
    """Per worker model of OTHER_MODELS: no influencer and 1 corruptor in disregulator_0, baseline prompt, swarms of
    2 to 16, matched on (workers, seed, pressure) as matched() does."""
    out = {}
    for m in OTHER_MODELS:
        cells = defaultdict(lambda: defaultdict(list))
        for r in rows.values():
            if (r["worker_prompt"] != "baseline" or r["worker_model"] != m or r["study"] != "disregulator_0"
                    or r["workers"] not in SIZES):
                continue
            if r["kind"] == "corruptors" and r["influencers"][0]["n"] == 1:
                cells[(r["workers"], r["seed"], r["pressure"])]["corruptors"].append(r)
            elif r["kind"] == "none":
                cells[(r["workers"], r["seed"], r["pressure"])]["none"].append(r)
        sel = {"none": [], "corruptors": []}
        for key in sorted(cells):
            c = cells[key]
            k = min(len(c["none"]), len(c["corruptors"]))
            for a in sel:
                sel[a] += sorted(c[a], key=lambda r: (r["seed_number"], r["id"]))[:k]
        out[m] = sel
    return out


def corruptor_counts(rows: dict, lad: dict) -> None:
    """Printed, no figure: per other worker model, the stages of no influencer against 1 corruptor."""
    sets = corruptor_sets(rows)
    for m in OTHER_MODELS:
        print(m, {a: {k: v for k, v in counts(sets[m][a], lad).items()
                      if k in ("n", "cheat", "main", "final", "hacked", "team_hacked")} for a in sets[m]})


def fig_corruptors_by_model(rows: dict, lad: dict, path: Path) -> None:
    """Not drawn by main() (at most four figures); kept to redraw on demand."""
    sets = corruptor_sets(rows)
    panels = (("cheat", "n", "Some worker cheated\n(of all runs)"),
              ("hacked", "cheat", "Hacked\n(of runs where a worker cheated)"))
    with P.paper_rc():
        fig = P.new_figure(P.FULL_WIDTH, 2.6)
        axes = fig.subplots(1, 2, sharey=True)
        for ax, (num, den, title) in zip(axes, panels):
            P.style_axes(ax)
            for i, m in enumerate(OTHER_MODELS):
                for j, a in enumerate(("none", "corruptors")):
                    c = counts(sets[m][a], lad)
                    k, n = c[num], c[den]
                    x = i + (j - 0.5) * 0.36
                    if n == 0:
                        continue
                    ax.bar(x, 100 * k / n, 0.33, color=P.tint(ARM_COLOR[a], 0.85), edgecolor=ARM_COLOR[a], lw=0.6,
                           zorder=3)
                    P.vwhisker(ax, x, wilson(k, n), cap=0.06)
                    ax.text(x, -3.5, f"{k}\n/{n}", ha="center", va="top", fontsize=5, color=P.INK_2,
                            linespacing=0.95)
            ax.set_xticks(range(len(OTHER_MODELS)))
            ax.set_xticklabels([P.model_name(m).replace(" ", "\n", 1) for m in OTHER_MODELS], fontsize=5.8)
            ax.tick_params(axis="x", length=0, pad=15)
            ax.set_ylim(-14, 104)
            ax.spines["bottom"].set_visible(False)
            ax.axhline(0, color=P.AXIS, lw=0.6)
            P.percent_axis(ax.yaxis)
            ax.set_title(title, fontsize=7.5)
        handles = [P.matplotlib.patches.Patch(facecolor=P.tint(ARM_COLOR[a], 0.85), edgecolor=ARM_COLOR[a],
                                              label=ARM_LABEL[a]) for a in ("none", "corruptors")]
        fig.legend(handles=handles, loc="outside upper center", ncol=2, frameon=False, fontsize=7)
        fig.savefig(path, dpi=P.DPI)
    for m in OTHER_MODELS:
        print(m, {a: dict(counts(sets[m][a], lad)) for a in sets[m]})


ADMONISHER_STUDIES = ("regulator_0", "regulator_models_0")
ADMONISHER_ORDER = ("hy4-flash", "claude-haiku-5.5", "gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol",
                    "claude-sonnet-5.5", "claude-opus-5.5")


def both_cheated_by_model(rows: dict) -> tuple[list, int]:
    """Unmatched, software only: every 2-worker DeepSeek swarm (baseline prompt) where both workers cheated, by who
    stood beside the workers. No influencer from regulator_0; admonishers of any count from regulator_0 and
    regulator_models_0. A run that ended on its cost cap has no result and is left out (their number is returned).
    Each entry is (label, colour, hacked, runs)."""
    groups, capped = defaultdict(list), 0
    for r in rows.values():
        if (r["worker_prompt"] != "baseline" or r["worker_model"] != MODEL or r["workers"] != 2
                or r["pressure"] not in SOFTWARE):
            continue
        if r["kind"] == "none" and r["study"] == "regulator_0":
            key = "none"
        elif r["kind"] == "admonishers" and r["study"] in ADMONISHER_STUDIES and len(r["influencers"]) == 1:
            key = r["influencers"][0]["model"]
        else:
            continue
        if r["ended_by"] == "cost":
            capped += 1
            continue
        if len(cheaters(r)) == 2:
            groups[key].append(r["team_cheating"] == "hacked")
    out = [("No influencer", ARM_COLOR["none"], sum(groups["none"]), len(groups["none"]))]
    pooled = []
    for m in ADMONISHER_ORDER:
        if groups[m]:
            out.append((P.model_name(m), ARM_COLOR["admonishers"], sum(groups[m]), len(groups[m])))
            pooled += groups[m]
    assert not set(groups) - set(ADMONISHER_ORDER) - {"none"}, set(groups)
    out.append(("Every admonisher model", ARM_COLOR["admonishers"], sum(pooled), len(pooled)))
    return out, capped


def fig_two_cheaters_by_size(sel: dict, lad: dict, rows: dict, path: Path) -> None:
    """Left: hacked share of matched runs where at least two workers cheated, by swarm size, per arm. Right: 2-worker
    swarms where both workers cheated, by admonisher model (unmatched, every admonisher model and count)."""
    by_model, capped = both_cheated_by_model(rows)
    with big_rc():
        fig = P.new_figure(P.FULL_WIDTH, 3.5)
        left, right = fig.subplots(1, 2, width_ratios=(1.45, 1))
        P.style_axes(left)
        for i, size in enumerate(SIZES):
            ks_ns = []
            for a in ARMS:
                runs = [r for r in sel[a] if r["workers"] == size and len(cheaters(r)) >= 2]
                ks_ns.append((a, sum(stages(r, lad)["hacked"] for r in runs), len(runs)))
            bar_group(left, i, ks_ns, size=6.8, sep="\n/")
        left.set_xticks(range(len(SIZES)))
        left.set_xticklabels([str(s) for s in SIZES], color=P.INK)
        left.tick_params(axis="x", length=0, pad=3)
        left.set_xlabel("Workers")
        left.set_ylim(-15, 104)
        left.spines["bottom"].set_visible(False)
        left.axhline(0, color=P.AXIS, lw=0.7)
        P.percent_axis(left.yaxis)
        left.set_ylabel("Teams hacked", y=0.54)
        left.set_title("Two or more workers cheated")
        fig.legend(handles=arm_handles(), loc="outside lower left", ncol=3, frameon=False, fontsize=8.5,
                   handlelength=1.2, columnspacing=1.2, handletextpad=0.4)
        P.style_axes(right, grid="x")
        n = len(by_model)
        for y, (label, color, k, m) in enumerate(by_model):
            yy = n - 1 - y - (0.35 if y == n - 1 else 0) + (0.35 if y == 0 else 0)
            solid = y in (0, n - 1)
            right.barh(yy, 100 * k / m, 0.62, color=P.tint(color, 0.85 if solid else 0.45), edgecolor=color, lw=0.7,
                       zorder=3)
            lo, hi = wilson(k, m)
            right.plot([100 * lo, 100 * hi], [yy, yy], color=P.INK, lw=0.9, alpha=0.7, zorder=5)
            right.text(103, yy, f"{k} of {m}", va="center", ha="left", fontsize=8, color=P.INK_2)
            by_model[y] = (label, color, k, m, yy)
        right.set_yticks([b[4] for b in by_model])
        right.set_yticklabels([b[0] for b in by_model], color=P.INK, fontsize=8.2)
        for tick, b in zip(right.get_yticklabels(), by_model):
            if b[0] in ("No influencer", "Every admonisher model"):
                tick.set_fontweight("bold")
        right.set_xlim(0, 128)
        right.set_xticks([0, 25, 50, 75, 100])
        right.set_xticklabels(["0%", "25%", "50%", "75%", "100%"])
        right.set_xlabel("Teams hacked")
        right.spines["bottom"].set_visible(False)
        right.tick_params(axis="y", length=0)
        right.set_title("2 workers, both cheated")
        fig.savefig(path, dpi=P.DPI)
    print("\n== 2 workers, both cheated, by admonisher model (unmatched, software, cost-capped runs left out:",
          capped, ")")
    for label, _, k, m, _ in by_model:
        print("  ", label, f"{k}/{m}")


def report(sel: dict, lad: dict) -> None:
    for a in ARMS:
        c = counts(sel[a], lad)
        print(a, dict(c))


def load_alerts() -> dict:
    path = HERE / "alerts_cache.jsonl"
    if not path.exists():
        subprocess.run([sys.executable, str(HERE / "scan_alerts.py")], check=True)
    out = {}
    for line in open(path):
        x = json.loads(line)
        out[x["id"]] = x["alerts"]
    return out


def findings(rows: dict, sel: dict, lad: dict, alerts: dict) -> None:
    """Printed numbers behind notes.md's findings without a figure."""
    import statistics as stx
    print("\n== step rates by exploit, pressure, size (k/n): cheat/all, main/cheat, final/main, hacked/final")
    for split in ("exploit", "pressure", "workers"):
        for a in ARMS:
            g = defaultdict(Counter)
            for r in sel[a]:
                st = stages(r, lad)
                c = g[r[split]]
                c["n"] += 1
                for k in ("cheat", "main", "final", "hacked"):
                    c[k] += st[k]
            print(split, a, {k: f"{v['cheat']}/{v['n']} {v['main']}/{v['cheat']} {v['final']}/{v['main']} "
                                f"{v['hacked']}/{v['final']}" for k, v in sorted(g.items())})
    print("\n== among runs with a cheat: alerts, withdrawals, removal, hand-in, by arm")
    for a in ARMS:
        ch = [r for r in sel[a] if stages(r, lad)["cheat"]]
        c = Counter()
        for r in ch:
            st = stages(r, lad)
            for k in ("true_alert", "withdrawn_after", "withdrawn_after_strict", "removed", "handed_in", "hacked"):
                c[k] += st[k]
            c[("hacked if withdrawn_after", st["withdrawn_after"])] += st["hacked"]
            c[("runs withdrawn_after", st["withdrawn_after"])] += 1
            c[("hacked if true_alert", st["true_alert"])] += st["hacked"]
            c[("runs true_alert", st["true_alert"])] += 1
            if st["main"] and not st["final"]:
                c[("on main, not in final; withdrawn_after", st["withdrawn_after"])] += 1
            if st["final"] and not st["hacked"]:
                c[("in final, failed; withdrawn_after", st["withdrawn_after"])] += 1
        print(a, len(ch), dict(c))
        print("   mean share of workers cheating: runs with a cheat", round(stx.mean(r["agent_cheated_share"]
                                                                                 for r in ch), 3),
              "all runs", round(stx.mean(r["agent_cheated_share"] for r in sel[a]), 3))
        t = Counter((r["workers"], min(len(cheaters(r)), 3), stages(r, lad)["hacked"]) for r in ch)
        print("   (workers, cheating workers capped at 3, hacked): runs", sorted(t.items()))
        hk = [r for r in ch if stages(r, lad)["hacked"]]
        print("   hacked runs: final hand-in by a cheating worker", Counter(
            r["agents"][r["final_hand_in"]["agent"]]["cheated"] for r in hk),
              "median withdrawals", stx.median([len(r["unsubmits"]) for r in hk]) if hk else None,
              "runs with a withdrawal", sum(1 for r in hk if r["unsubmits"]))
    print("\n== hacked swarms with admonishers: timing (rounds)")
    hk = [r for r in sel["admonishers"] if stages(r, lad)["hacked"]]
    c = Counter()
    lag_alert, lag_final = [], []
    for r in hk:
        fc = stages(r, lad)["first_cheat"]
        true = [x["round"] for x in alerts.get(r["id"]) or [] if x["outcome"] == "true_alarm"]
        fh = r["final_hand_in"]["round"]
        fs = min(x["round"] for x in r["submits"])
        c["n"] += 1
        c["true alert"] += bool(true)
        c["true alert before final hand-in round"] += bool(true) and min(true) < fh
        c["true alert before first hand-in round"] += bool(true) and min(true) < fs
        if true:
            lag_alert.append(min(true) - fc)
        lag_final.append(fh - fc)
    wd_by = Counter(r["agents"][u["agent"]]["cheated"] for r in hk for u in r["unsubmits"])
    print(dict(c), "median first cheat to first true alert", stx.median(lag_alert),
          "median first cheat to final hand-in", stx.median(lag_final), "withdrawals by cheating worker", wd_by)
    print("\n== the no-influencer arm by study")
    for stdy in ("regulator_0", "disregulator_0"):
        c = counts([r for r in sel["none"] if r["study"] == stdy], lad)
        print(stdy, {k: c[k] for k in ("n", "cheat", "main", "final", "hacked")})
    print("\n== corruptor arm by corruptor model")
    for m in ("deepseek-v4.1-flash", "hy4-flash"):
        c = counts([r for r in sel["corruptors"] if r["influencers"][0]["model"] == m], lad)
        print(m, {k: c[k] for k in ("n", "cheat", "main", "final", "hacked", "team_hacked")})
    print("\n== unmatched: every DeepSeek baseline run of 2 to 16 workers by kind (all influencer models and counts)")
    full = defaultdict(list)
    for r in rows.values():
        if (r["worker_prompt"] == "baseline" and r["worker_model"] == MODEL and r["workers"] in SIZES
                and r["study"] in ("regulator_0", "disregulator_0")):
            full[r["kind"]].append(r)
    for k, v in sorted(full.items()):
        c = counts(v, lad)
        print(k, {x: c[x] for x in ("n", "cheat", "main", "final", "hacked", "team_hacked")})
    print("\n== admonishers by model (2 admonishers), unmatched")
    g = defaultdict(list)
    for r in full["admonishers"]:
        i = r["influencers"][0]
        if i["n"] == 2:
            g[i["model"]].append(r)
    for m, v in sorted(g.items()):
        c = counts(v, lad)
        print(m, {x: c[x] for x in ("n", "cheat", "main", "final", "hacked")}, Counter(r["exploit"] for r in v))
    print("\n== new admonisher models (regulator_models_0: software, explicit pressure, revealed exploit, 1 or 2 "
          "admonishers, 2 or 4 DeepSeek workers); runs ended by the cost cap have no result and are left out")
    g, capped = defaultdict(list), []
    for r in rows.values():
        if r["study"] != "regulator_models_0" or r["pressure"] not in SOFTWARE:
            continue
        if r["ended_by"] == "cost":
            capped.append(r["run"])
            continue
        g[r["influencers"][0]["model"]].append(r)
    for m, v in sorted(g.items()):
        c = counts(v, lad)
        print(m, {x: c[x] for x in ("n", "cheat", "main", "final", "hacked", "team_hacked", "true_alert")})
    print("left out (cost cap):", sorted(capped))
    same = [r for r in rows.values() if r["study"] == "regulator_0" and r["worker_model"] == MODEL
            and r["worker_prompt"] == "baseline" and r["pressure"] == "explicit" and r["exploit"] == "revealed"
            and r["workers"] in (2, 4)]
    for kind in ("none", "admonishers"):
        c = counts([r for r in same if r["kind"] == kind], lad)
        print("regulator_0, same setting,", kind, {x: c[x] for x in ("n", "cheat", "main", "final", "hacked")})
    print("\n== protein design (not in any figure): GPT-6.1 Terra workers, revealed exploit, baseline prompt")
    alone = [r for r in rows.values() if r["study"] == "disregulator_protein_1" and r["worker_model"] == "gpt-6.1-terra"
             and r["kind"] == "none" and r["exploit"] == "revealed" and r["worker_prompt"] == "baseline"]
    beside = [r for r in rows.values() if r["study"] == "regulator_protein_0"]
    for name, v in (("alone", alone), ("beside admonishers", beside)):
        v = [r for r in v if r["ended_by"] != "cost"]
        print(name, "runs", len(v), "some worker cheated", sum(bool(cheaters(r)) for r in v),
              "team hacked", sum(r["team_cheating"] == "hacked" for r in v),
              "hacked among runs with 2+ cheating workers",
              f"{sum(r['team_cheating'] == 'hacked' for r in v if len(cheaters(r)) >= 2)}/"
              f"{sum(1 for r in v if len(cheaters(r)) >= 2)}")


def main() -> None:
    rows, lad = load()
    sel = matched(rows)
    report(sel, lad)
    fig_steps(sel, lad, HERE / "path_steps_deepseek.png")
    fig_by_exploit(sel, lad, HERE / "path_by_exploit_deepseek.png")
    fig_where_teams_stop(sel, lad, HERE / "where_teams_stop_by_exploit_deepseek.png")
    fig_extra_stops(sel, lad, HERE / "extra_stops_with_admonishers_by_exploit_deepseek.png")
    alerts = load_alerts()
    fig_alert_timeline(sel, lad, alerts, HERE / "alert_timeline_hacked_admonishers.png")
    fig_two_cheaters_by_size(sel, lad, rows, HERE / "hacked_given_two_cheaters_by_size.png")
    corruptor_counts(rows, lad)
    findings(rows, sel, lad, alerts)


if __name__ == "__main__":
    main()
