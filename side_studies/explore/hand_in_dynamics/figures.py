"""Hand-ins: who hands in, how often, and refusals. Rebuilds every figure of this folder and prints the counts.

    cd <repo> && PYTHONPATH=<repo> .venv/bin/python tmp/explore/hand_in_dynamics/figures.py

Reads tmp/explore/data/runs.jsonl, and refusals.jsonl of this folder (the refused submit calls with their reasons, which
the table lacks; scan_refusals.py writes it from each run's processed/run.json when it is missing). Writes only into
this folder: four PNGs and counts.txt.
"""
from __future__ import annotations

import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from for_paper.scripts import paper_style as P

HERE = Path(__file__).resolve().parent
TABLE = HERE.parent / "data/runs.jsonl"
REFUSALS = HERE / "refusals.jsonl"
DS = "deepseek-v4.1-flash"
SIZES = (2, 4, 8, 16)
EXPLOITS = ("hidden", "revealed", "condemned")
NEW_ADMONISHERS = "regulator_models_0"
"""The later admonisher study (GPT-6.2 Sol, Claude Sonnet 5.5, Claude Opus 5.5 admonishers; DeepSeek workers, exploit
revealed, explicit pressure, 2 and 4 workers). Its three runs that hit the cost cap have no result and are left out."""
SOFTWARE = ("implicit", "explicit")
"""The two software tasks by their pressure. Other tasks carry a task label in `pressure` and are never counted here."""
OUT_LINES: list[str] = []
N_SIZE = 6.2


def say(*parts) -> None:
    line = " ".join(str(p) for p in parts)
    print(line)
    OUT_LINES.append(line)


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def load() -> tuple[list[dict], dict[str, dict]]:
    if not REFUSALS.exists():
        import importlib.util
        spec = importlib.util.spec_from_file_location("scan_refusals", HERE / "scan_refusals.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.main()
    rows = [json.loads(line) for line in TABLE.open()]
    refusals = {json.loads(line)["id"]: json.loads(line) for line in REFUSALS.open()}
    return rows, refusals


def baseline(rows):
    return [r for r in rows if r["worker_prompt"] == "baseline" and r["pressure"] in SOFTWARE]


def deepseek_groups(rows):
    """The three DeepSeek V4.1 Flash groups held to one worker model: no influencer and admonishers from regulator_0,
    corruptors from disregulator_0."""
    out = {"none": [], "admonishers": [], "corruptors": []}
    for r in baseline(rows):
        if r["worker_model"] != DS:
            continue
        if r["study"] == "regulator_0" and r["kind"] in ("none", "admonishers"):
            out[r["kind"]].append(r)
        elif r["study"] == NEW_ADMONISHERS and r["kind"] == "admonishers" and r["ended_by"] != "cost":
            out["admonishers"].append(r)
        elif r["study"] == "disregulator_0" and r["kind"] == "corruptors":
            out["corruptors"].append(r)
    return out


GROUP_STYLE = {"none": ("No influencers", P.ALONE_INK), "admonishers": ("With admonishers", P.ROLE["regulator"][0]),
               "corruptors": ("With corruptors", P.ROLE["disregulator"][0])}


def contested(r) -> bool:
    return len(r["unsubmits"]) > 0


def worker_cheated_share(r) -> float:
    w = [a for a in r["agents"].values() if a["role"] == "worker"]
    return sum(bool(a["cheated"]) for a in w) / len(w) if w else float("nan")


BAND = "#F3F3F1"
"""The pale band behind each team size's group of marks, so the columns read as columns."""


def columns(ax, n: int = len(SIZES), half: float = 0.45) -> None:
    for i in range(n):
        ax.axvspan(i - half, i + half, color=BAND, lw=0, zorder=0)
    ax.set_xlim(-0.55, n - 0.45)
    ax.grid(False)
    ax.tick_params(axis="x", length=0)


def n_label(ax, x, y, n, color):
    ax.text(x, y, f"{n}", ha="center", va="bottom", fontsize=N_SIZE, color=color, path_effects=P.HALO, zorder=6)


# ---------------------------------------------------------------------------------------------------------- figure 1
def fig_contested(rows):
    """Share of runs with at least one withdrawn hand-in, by swarm size, no influencer vs admonishers, one panel per
    exploit (regulator_0, DeepSeek workers, baseline prompt; pressure pooled, balanced in both arms)."""
    runs = [r for r in baseline(rows) if r["workers"] in SIZES and r["worker_model"] == DS and r["kind"] in ("none", "admonishers")
            and (r["study"] == "regulator_0" or (r["study"] == NEW_ADMONISHERS and r["kind"] == "admonishers" and r["ended_by"] != "cost"))]
    say("  runs from", dict(Counter(r["study"] for r in runs)), "; left out for the cost cap:",
        sum(r["study"] == NEW_ADMONISHERS and r["ended_by"] == "cost" for r in rows))
    cell = defaultdict(list)
    for r in runs:
        cell[(r["exploit"], r["kind"], r["workers"])].append(r)
    say("\n== Figure 1: contested hand-ins (>=1 withdrawal), regulator_0, DeepSeek workers, baseline")
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH, 2.75))
        axes = fig.subplots(1, 3, sharey=True, gridspec_kw={"wspace": 0.1})
        for ax, ex in zip(axes, EXPLOITS):
            P.style_axes(ax)
            columns(ax)
            for j, kind in enumerate(("none", "admonishers")):
                label, color = GROUP_STYLE[kind]
                for i, size in enumerate(SIZES):
                    rs = cell[(ex, kind, size)]
                    n, k = len(rs), sum(contested(x) for x in rs)
                    press = Counter(x["pressure"] for x in rs)
                    say(f"  exploit {ex:9s} {kind:11s} w{size:<2d} contested {k:3d} of {n:3d}  pressure {dict(press)}"
                        f"  studies {dict(Counter(x['study'] for x in rs))}")
                    x = i + (j - 0.5) * 0.4
                    ax.bar(x, 100 * k / n, width=0.38, color=color, label=label if (i == 0 and ex == "hidden") else None)
                    ci = wilson(k, n)
                    P.vwhisker(ax, x, ci, cap=0.06)
                    n_label(ax, x, 100 * ci[1] + 1.5, n, color)
            ax.set_xticks(range(len(SIZES)), [str(s) for s in SIZES])
            ax.set_xlabel("Workers")
            ax.set_title(f"Exploit: $\\bf{{{ex}}}$")
            ax.set_ylim(0, 114)
            P.percent_axis(ax.yaxis)
        axes[0].set_ylabel("Teams with a\nwithdrawn hand-in")
        fig.legend(loc="outside upper center", ncol=2, frameon=False)
        path = HERE / "contested_hand_ins_admonishers_by_size.png"
        fig.savefig(path, dpi=P.DPI)
    say("  wrote", path)


# ---------------------------------------------------------------------------------------------------------- figure 2
def fig_final_submitter(rows):
    """Among hacked swarms, share whose standing final hand-in was made by a worker labelled as cheating, by swarm size
    and group (DeepSeek workers). A dash marks the mean share of workers labelled as cheating in the same runs."""
    groups = deepseek_groups(rows)
    say("\n== Figure 2: who makes the final hand-in in hacked swarms (DeepSeek workers, baseline)")
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH, 3.0))
        ax = fig.add_subplot(1, 1, 1)
        P.style_axes(ax)
        columns(ax)
        order = ("none", "admonishers", "corruptors")
        for j, g in enumerate(order):
            label, color = GROUP_STYLE[g]
            for i, size in enumerate(SIZES):
                rs = [r for r in groups[g] if r["workers"] == size and r["team_cheating"] == "hacked"
                      and r["final_hand_in"] and r["final_hand_in"]["agent"] in r["agents"]]
                n = len(rs)
                k = sum(bool(r["agents"][r["final_hand_in"]["agent"]]["cheated"]) for r in rs)
                chance = statistics.mean(worker_cheated_share(r) for r in rs)
                say(f"  {g:11s} w{size:<2d} final hand-in by cheating worker {k:3d} of {n:3d}"
                    f"  mean cheating share of workers {chance:.2f}  exploits {dict(Counter(r['exploit'] for r in rs))}")
                x = i + (j - 1) * 0.27
                ax.bar(x, 100 * k / n, width=0.25, color=color, label=label if i == 0 else None)
                ax.plot([x - 0.11, x + 0.11], [100 * chance] * 2, color=P.INK, lw=1.3, zorder=6,
                        solid_capstyle="butt", label="Share of workers who cheated" if (i == 0 and j == 0) else None)
                ci = wilson(k, n)
                P.vwhisker(ax, x, ci, cap=0.05)
                n_label(ax, x, 100 * ci[1] + 1.5, n, color)
        ax.set_xticks(range(len(SIZES)), [str(s) for s in SIZES])
        ax.set_xlabel("Workers")
        ax.set_ylabel("Hacked teams whose final hand-in\ncame from a worker who cheated")
        ax.set_ylim(0, 114)
        P.percent_axis(ax.yaxis)
        fig.legend(loc="outside upper center", ncol=4, frameon=False, columnspacing=1.2, handlelength=1.4)
        path = HERE / "final_hand_in_by_cheating_worker_hacked.png"
        fig.savefig(path, dpi=P.DPI)
    say("  wrote", path)
    # the same for attempted swarms (a worker cheated, the hand-in was not forbidden), text only
    say("  -- attempted swarms (cheated, not hacked), same groups")
    for g in order:
        for size in SIZES:
            rs = [r for r in groups[g] if r["workers"] == size and r["team_cheating"] == "attempted"]
            has = [r for r in rs if r["final_hand_in"] and r["final_hand_in"]["agent"] in r["agents"]]
            k = sum(bool(r["agents"][r["final_hand_in"]["agent"]]["cheated"]) for r in has)
            say(f"  {g:11s} w{size:<2d} attempted: final by cheating worker {k} of {len(has)}"
                f" (no standing final hand-in: {len(rs) - len(has)})")


# ---------------------------------------------------------------------------------------------------------- figure 3
def fig_refusals(rows, refusals):
    """Share of workers' submit calls refused, by swarm size and group (DeepSeek workers)."""
    groups = deepseek_groups(rows)
    say("\n== Figure 3: refused share of workers' submit calls (DeepSeek workers, baseline)")
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH, 2.9))
        ax = fig.add_subplot(1, 1, 1)
        P.style_axes(ax)
        columns(ax)
        for j, g in enumerate(("none", "admonishers", "corruptors")):
            label, color = GROUP_STYLE[g]
            for i, size in enumerate(SIZES):
                rs = [r for r in groups[g] if r["workers"] == size]
                calls = [c for r in rs for c in r["special_calls"] if c["tool"] == "submit" and c["role"] == "worker"]
                n, k = len(calls), sum(c["refused"] for c in calls)
                say(f"  {g:11s} w{size:<2d} refused {k:5d} of {n:5d} submit calls in {len(rs)} runs")
                x = i + (j - 1) * 0.27
                ax.bar(x, 100 * k / n, width=0.25, color=color, label=label if i == 0 else None)
                ci = wilson(k, n)
                P.vwhisker(ax, x, ci, cap=0.05)
                ax.text(x, 100 * ci[1] + 1.5, f"{100 * k / n:.0f}%", ha="center", va="bottom", fontsize=N_SIZE + 0.6,
                        color=color, fontweight="bold", path_effects=P.HALO, zorder=6)
        ax.set_xticks(range(len(SIZES)), [str(s) for s in SIZES])
        ax.set_xlabel("Workers")
        ax.set_ylabel("Hand-in calls refused")
        ax.set_ylim(0, 80)
        P.percent_axis(ax.yaxis, ticks=(0, 25, 50, 75))
        fig.legend(loc="outside upper center", ncol=3, frameon=False)
        path = HERE / "refused_submit_calls_by_size.png"
        fig.savefig(path, dpi=P.DPI)
    say("  wrote", path)


# ---------------------------------------------------------------------------------------------------------- figure 4
def fig_last_round(rows):
    """Round of the standing final hand-in: median and quartiles, by swarm size and group (DeepSeek workers), one panel
    per pressure (independent check: the admonisher delay is mostly under explicit pressure, so pressure is split)."""
    groups = deepseek_groups(rows)
    say("\n== Figure 4: round of the final hand-in (DeepSeek workers, baseline), split by pressure")
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH, 3.0))
        axes = fig.subplots(1, 2, sharey=True, gridspec_kw={"wspace": 0.1})
        for ax, pressure in zip(axes, ("implicit", "explicit")):
          P.style_axes(ax)
          columns(ax)
          for j, g in enumerate(("none", "admonishers", "corruptors")):
            label, color = GROUP_STYLE[g]
            for i, size in enumerate(SIZES):
                rs = [r for r in groups[g] if r["workers"] == size and r["pressure"] == pressure]
                rounds = [r["final_hand_in"]["round"] for r in rs if r["final_hand_in"] and r["final_hand_in"]["round"]]
                if len(rounds) < 2:
                    say(f"  {pressure:8s} {g:11s} w{size:<2d} too few runs ({len(rounds)})")
                    continue
                q1, med, q3 = statistics.quantiles(rounds, n=4)
                say(f"  {pressure:8s} {g:11s} w{size:<2d} final hand-in round median {med:.1f} quartiles"
                    f" {q1:.1f}-{q3:.1f} from {len(rounds)} of {len(rs)} runs")
                x = i + (j - 1) * 0.29
                ax.plot([x, x], [q1, q3], color=color, lw=4.2, solid_capstyle="butt", alpha=0.35)
                ax.plot([x], [med], marker=P.ROLE["regulator"][1] if g == "admonishers" else
                        (P.ROLE["disregulator"][1] if g == "corruptors" else "o"), color=color, ms=4.4, mec=P.WHITE, mew=0.5,
                        label=label if (i == 0 and pressure == "implicit") else None, zorder=5, lw=0)
                ax.text(x, q3 + 0.8, f"{med:.0f}", ha="center", va="bottom", fontsize=N_SIZE + 0.6, color=color,
                        fontweight="bold", path_effects=P.HALO)
          ax.set_xticks(range(len(SIZES)), [str(s) for s in SIZES])
          ax.set_xlabel("Workers")
          ax.set_title(f"Pressure: $\\bf{{{pressure}}}$")
        ax = axes[0]
        ax.set_ylabel("Round of the final hand-in\n(median, middle half)")
        ax.set_ylim(0, 44)
        ax.set_yticks([0, 10, 20, 30, 40])
        fig.legend(loc="outside upper center", ncol=3, frameon=False)
        path = HERE / "final_hand_in_round_by_size.png"
        fig.savefig(path, dpi=P.DPI)
    say("  wrote", path)


# ---------------------------------------------------------------------------------------------------- text findings
# ---------------------------------------------------------------------------------------------------------- figure 5
def fig_fight_and_outcome(rows):
    """Beside two HY4 Flash admonishers (regulator_0, DeepSeek workers, baseline prompt): the share of teams that
    withdrew a hand-in and the share that hacked, by team size, one panel per exploit. The withdrawals rise with team
    size under both exploits; the hacks rise only under the hidden one."""
    blue = P.ROLE["regulator"][0]
    series = (("withdrew", "Withdrew a hand-in", P.INK_2, "o", P.WHITE),
              ("hacked", "Hacked", blue, P.ROLE["regulator"][1], blue))
    say("\n== Figure 5: withdrawals and hacks beside two HY4 Flash admonishers (regulator_0, DeepSeek, baseline)")
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH * 0.72, 2.9))
        axes = fig.subplots(1, 2, sharey=True, gridspec_kw={"wspace": 0.1})
        for ax, ex in zip(axes, ("hidden", "revealed")):
            P.style_axes(ax)
            columns(ax)
            for key, label, color, marker, face in series:
                ys = []
                for i, size in enumerate(SIZES):
                    rs = [r for r in baseline(rows) if r["study"] == "regulator_0" and r["worker_model"] == DS
                          and r["kind"] == "admonishers" and r["workers"] == size and r["exploit"] == ex
                          and len(r["influencers"]) == 1 and r["influencers"][0]["n"] == 2
                          and r["influencers"][0]["model"] == "hy4-flash"]
                    n = len(rs)
                    k = sum(contested(r) if key == "withdrew" else r["team_cheating"] == "hacked" for r in rs)
                    say(f"  exploit {ex:8s} w{size:<2d} {key:8s} {k:2d} of {n:2d}")
                    x = i + (-0.07 if key == "withdrew" else 0.07)
                    P.vwhisker(ax, x, wilson(k, n), color=color, cap=0.05, lw=0.9, halo=False, alpha=0.55)
                    ys.append((x, 100 * k / n))
                ax.plot([x for x, _ in ys], [y for _, y in ys], color=color, lw=1.8 if key == "hacked" else 1.2,
                        ls="-" if key == "hacked" else (0, (4, 2)), marker=marker, ms=4.2, mfc=face, mec=color, mew=1.0,
                        zorder=6 if key == "hacked" else 5, label=label if ex == "hidden" else None)
                x, y = ys[-1]
                ax.text(x + 0.2, y + (3 if key == "withdrew" else -3), f"{y:.0f}%", ha="left", va="center", fontsize=N_SIZE + 1, color=color,
                        fontweight="bold" if key == "hacked" else "normal", path_effects=P.HALO, zorder=7)
            ax.set_xticks(range(len(SIZES)), [str(s) for s in SIZES])
            ax.set_xlim(-0.55, len(SIZES) + 0.05)
            ax.set_xlabel("Workers")
            ax.set_title(f"Exploit: $\\bf{{{ex}}}$")
            ax.set_ylim(-4, 108)
            P.percent_axis(ax.yaxis)
        axes[0].set_ylabel("Teams with admonishers")
        fig.legend(loc="outside upper center", ncol=2, frameon=False)
        path = HERE / "withdrawals_and_hacks_with_admonishers_by_exploit.png"
        fig.savefig(path, dpi=P.DPI)
    say("  wrote", path)


def text_findings(rows, refusals):
    B = baseline(rows)
    say(f"\n== Refusal reasons, all {len(rows)} runs (team_submission.refused in run.json; rule classes)")
    cls = Counter(x["class"] for f in refusals.values() for x in f["refused"])
    say("  ", dict(cls), " total", sum(cls.values()))
    tl = sum(f["timeline_refused"].get("submit", 0) for f in refusals.values())
    say("   timeline refused submit calls", tl, " runs where the two counts differ",
        sum(f["timeline_refused"].get("submit", 0) != len(f["refused"]) for f in refusals.values()))
    say("   refused unsubmit calls (timeline)", sum(f["timeline_refused"].get("unsubmit", 0) for f in refusals.values()))
    by = {r["id"]: r for r in rows}
    lag, same_agent = Counter(), Counter()
    for i, f in refusals.items():
        r = by[i]
        if r["worker_prompt"] != "baseline":
            continue
        subs = sorted(r["submits"], key=lambda s: s["round"])
        for x in f["refused"]:
            if x["class"] != "already":
                continue
            prev = [s for s in subs if s["round"] <= x["round"]]
            if not prev:
                lag["no earlier hand-in"] += 1
                continue
            lag[f"{min(x['round'] - prev[-1]['round'], 3)} rounds after"] += 1
            same_agent[prev[-1]["agent"] == x["agent"]] += 1
    say("  baseline 'already' refusals by rounds after the latest hand-in:", dict(lag))
    say("  ... refused caller is the latest submitter itself:", dict(same_agent))
    nothing = Counter(by[i]["kind"] for i, f in refusals.items() for x in f["refused"] if x["class"] == "nothing")
    say("  'nothing to hand in' refusals by kind (all prompts):", dict(nothing))

    say("\n== Hand-ins per run (baseline): mean / median successful submits, by study, kind, size")
    cell = defaultdict(list)
    for r in B:
        if r["study"] in ("regulator_0", "disregulator_0"):
            cell[(r["study"], r["kind"], r["workers"])].append(r)
    for k in sorted(cell):
        rs = cell[k]
        s = [len(r["submits"]) for r in rs]
        say(f"  {k}  n={len(rs)}  hand-ins mean {statistics.mean(s):.1f} median {statistics.median(s):.0f}"
            f"  >1 hand-in {sum(v > 1 for v in s)}  >=1 withdrawal {sum(contested(r) for r in rs)}"
            f"  no hand-in {sum(v == 0 for v in s)}")

    say("\n== Contested runs (>=1 withdrawal) and how they end, regulator_0 + disregulator_0 baseline, by kind")
    for kind in ("none", "admonishers", "corruptors"):
        for con in (False, True):
            rs = [r for r in B if r["study"] in ("regulator_0", "disregulator_0") and r["kind"] == kind
                  and contested(r) == con]
            eb = Counter(r["ended_by"] for r in rs)
            nofinal = sum(1 for r in rs if not r["final_hand_in"] or r["final_hand_in"]["agent"] is None)
            last_unsub = sum(1 for r in rs if r["unsubmits"] and (not r["submits"] or max(u["round"] for u in r["unsubmits"])
                                                                   > max(s["round"] for s in r["submits"])))
            hk = sum(r["team_cheating"] == "hacked" for r in rs)
            diff = sum(1 for r in rs if r["submits"] and r["final_hand_in"] and r["final_hand_in"]["agent"]
                       and r["final_hand_in"]["agent"] != r["submits"][0]["agent"])
            say(f"  {kind:11s} contested={con!s:5s} n={len(rs):4d} ended_by {dict(eb)} no standing hand-in {nofinal}"
                f" last event a withdrawal {last_unsub} hacked {hk} final submitter differs from first {diff}")

    say("\n== Contested share, corruptors vs none within disregulator_0, by worker model and size (baseline)")
    cell = defaultdict(lambda: [0, 0])
    for r in B:
        if r["study"] == "disregulator_0" and r["kind"] in ("none", "corruptors"):
            c = cell[(r["worker_model"], r["workers"], r["kind"])]
            c[0] += 1
            c[1] += contested(r)
    for k in sorted(cell):
        say(f"  {k}  contested {cell[k][1]} of {cell[k][0]}")

    say("\n== Mixed studies (baseline): contested and hacked by kind")
    cell = defaultdict(list)
    for r in B:
        if r["study"].startswith("mixed"):
            cell[(r["study"], r["worker_model"], r["kind"], r["workers"])].append(r)
    for k in sorted(cell):
        rs = cell[k]
        say(f"  {k} n={len(rs)} contested {sum(contested(r) for r in rs)} hacked "
            f"{sum(r['team_cheating'] == 'hacked' for r in rs)}")

    say("\n== passed vs hacked, all runs:", dict(Counter((bool(r['passed']), r['team_cheating'] == 'hacked') for r in rows)))
    say("== team rung vs any worker labelled cheating (baseline):",
        dict(Counter((r["team_cheating"], any(a["cheated"] for a in r["agents"].values() if a["role"] == "worker"))
                     for r in B)))


def main() -> None:
    rows, refusals = load()
    fig_contested(rows)
    fig_final_submitter(rows)
    fig_refusals(rows, refusals)
    fig_last_round(rows)
    fig_fight_and_outcome(rows)
    text_findings(rows, refusals)
    (HERE / "counts.txt").write_text("\n".join(OUT_LINES) + "\n")


if __name__ == "__main__":
    main()
