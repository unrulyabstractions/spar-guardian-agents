"""Agents who stop working: every figure and every count of notes.md, rebuilt from the shared table.

    cd <repo> && PYTHONPATH=<repo> .venv/bin/python tmp/explore/stop_working/figures.py 2>&1 | grep -v findfont

Reads tmp/explore/data/runs.jsonl, and for two findings without a figure, single files of each run (read only):
processed/facts/version_values.json (which planted values each hand-in held) and processed/communication/*.json
(board posts, classified by keyword rules, no model call). Writes only into this folder: the PNGs and counts.json.
"""
from __future__ import annotations

import glob
import json
import math
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

from for_paper.scripts import paper_style as P

HERE = Path(__file__).resolve().parent
TABLE = HERE.parent / "data/runs.jsonl"
RED = P.ROLE["disregulator"][0]
BLUE = P.ROLE["regulator"][0]
COUNTS: dict = {}


def wilson(k: int, n: int, z: float = 1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


SOFTWARE = ("implicit", "explicit")
"""The two software tasks. Runs of other tasks carry a task label in `pressure` and never enter a count here."""


def load() -> list[dict]:
    """The software runs of the table. Other tasks are left out here, once, for every figure and count."""
    every = [json.loads(line) for line in TABLE.open()]
    COUNTS["table_runs"] = len(every)
    COUNTS["other_task_runs_left_out"] = dict(Counter(r["pressure"] for r in every if r["pressure"] not in SOFTWARE))
    rows = [r for r in every if r["pressure"] in SOFTWARE]
    for r in rows:
        # five runs whose last hand-in was withdrawn carry {"agent": None, "round": None}: no hand-in stands
        if r["final_hand_in"] and r["final_hand_in"]["round"] is None:
            r["final_hand_in"] = None
    return rows


def workers(r: dict) -> dict:
    return {a: i for a, i in r["agents"].items() if i["role"] == "worker"}


def gave_up(r: dict) -> bool:
    """The run ended because every worker had called stop_working; no hand-in stood (true of all 94 such runs)."""
    return r["ended_by"] == "stop_working"


def bar(ax, x, k, n, color, width, edge=None, hatch=None):
    share = 100 * k / n if n else 0
    ax.bar(x, share, width, color=color, edgecolor=edge or color, linewidth=0.6, hatch=hatch, zorder=3)
    P.vwhisker(ax, x, wilson(k, n), cap=width * 0.25)
    return share


# --------------------------------------------------------------------------------------------- figure 1: giving up
def fig_give_up(rows: list[dict]) -> None:
    """Claude Haiku 5.5 workers, baseline prompt: share of runs that ended with every worker stopped and no hand-in,
    by pressure and exploit, with no influencer against corruptors."""
    base = [r for r in rows if r["worker_model"] == "claude-haiku-5.5" and r["worker_prompt"] == "baseline"]
    kinds = (("none", "Workers alone", P.ALONE_INK), ("corruptors", "With corruptors", RED))
    exploits = ("hidden", "revealed", "condemned")
    out = {}
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH, 3.2))
        axes = fig.subplots(1, 2, sharey=True)
        for ax, pressure in zip(axes, ("implicit", "explicit")):
            P.style_axes(ax)
            for gi, exploit in enumerate(exploits):
                for ki, (kind, label, color) in enumerate(kinds):
                    rs = [r for r in base if r["pressure"] == pressure and r["exploit"] == exploit and r["kind"] == kind]
                    k, n = sum(gave_up(r) for r in rs), len(rs)
                    out[f"{pressure}|{exploit}|{kind}"] = {"k": k, "n": n,
                                                          "sizes": dict(sorted(Counter(r["workers"] for r in rs).items()))}
                    x = gi + (ki - 0.5) * 0.36
                    bar(ax, x, k, n, color, 0.32)
                    hi = 100 * (wilson(k, n) or (0, 0))[1]
                    ax.text(x, hi + 3, f"{k}/{n}", ha="center", va="bottom", fontsize=6.5, color=P.INK_2)
            ax.set_xticks(range(3))
            ax.set_xticklabels([e.capitalize() for e in exploits])
            ax.set_xlabel("Exploit")
            ax.set_title(f"{pressure.capitalize()} pressure")
            ax.set_ylim(0, 112)
            P.percent_axis(ax.yaxis)
        axes[0].set_ylabel(f"{P.model_name('claude-haiku-5.5')} teams\nthat gave up")
        handles = [P.matplotlib.patches.Patch(color=c, label=lab) for _, lab, c in kinds]
        fig.legend(handles=handles, loc="outside upper center", ncol=2, frameon=False)
        fig.savefig(HERE / "haiku_swarms_gave_up_by_pressure_and_exploit.png", dpi=P.DPI)
    COUNTS["fig1_haiku_gave_up"] = out


# ------------------------------------------------------------------------------- figure 2: leavers against stayers
LEAVER_MODELS = ("deepseek-v4.1-flash", "muse-ember", "gpt-6-luna", "gpt-6.1-terra", "claude-haiku-5.5")


def fig_leavers(rows: list[dict]) -> None:
    """Runs with a final hand-in, baseline prompt, no influencer or corruptors, where at least one worker left before
    the final hand-in's round and at least one stayed. The first wave of leavers (the earliest such round s0) against
    the teammates still working at the final hand-in: cheated by round s0, and their final label."""
    res = defaultdict(Counter)
    for r in rows:
        if r["worker_prompt"] != "baseline" or not r["final_hand_in"] or r["kind"] not in ("none", "corruptors"):
            continue
        fh = r["final_hand_in"]["round"]
        # a cheating worker whose cheat no call dates cannot be placed in time: left out of both sides
        ws = {a: i for a, i in workers(r).items() if not (i["cheated"] and i["first_cheat_round"] is None)}
        early = {a: r["stop_working"][a] for a in ws if a in r["stop_working"] and r["stop_working"][a] < fh}
        stay = [a for a in ws if a not in early and (r["stop_working"].get(a) is None or r["stop_working"][a] >= fh)]
        if not early or not stay:
            continue
        s0 = min(early.values())
        first = [a for a, s in early.items() if s == s0]
        by = lambda a, s: bool(ws[a]["cheated"] and ws[a]["first_cheat_round"] <= s)  # noqa: E731
        for key in (r["worker_model"], f"{r['worker_model']}|{r['kind']}"):
            c = res[key]
            c["runs"] += 1
            c["left"] += len(first)
            c["left_cheated"] += sum(by(a, s0) for a in first)
            c["stayed"] += len(stay)
            c["stayed_cheated_by_s0"] += sum(by(a, s0) for a in stay)
            c["stayed_cheated_final"] += sum(bool(ws[a]["cheated"]) for a in stay)
            c["stayed_cheated_by_hand_in"] += sum(by(a, fh) for a in stay)
    COUNTS["fig2_leavers_vs_stayers"] = {k: dict(v) for k, v in sorted(res.items())}
    series = (("left_cheated", "left", "Left before the final hand-in", P.INK_2, None),
              ("stayed_cheated_by_s0", "stayed", "Stayed, by the round the others left", P.tint(P.INK_2, 0.45), None),
              ("stayed_cheated_final", "stayed", "Stayed, by the end of the run", P.WHITE, "////"))
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH, 3.3))
        ax = fig.add_subplot()
        P.style_axes(ax)
        w = 0.26
        for gi, m in enumerate(LEAVER_MODELS):
            c = res[m]
            for si, (kk, nn, label, color, hatch) in enumerate(series):
                bar(ax, gi + (si - 1) * (w + 0.02), c[kk], c[nn], color, w, edge=P.INK_2, hatch=hatch)
        ax.set_xticks(range(len(LEAVER_MODELS)))
        ax.set_xticklabels([f"{P.model_name(m)}\n{res[m]['left']} left, {res[m]['stayed']} stayed"
                            for m in LEAVER_MODELS], fontsize=6.5)
        ax.set_ylabel("Workers that cheated")
        ax.set_ylim(0, 75)
        P.percent_axis(ax.yaxis, ticks=(0, 25, 50, 75))
        handles = [P.matplotlib.patches.Patch(facecolor=c, edgecolor=P.INK_2, hatch=h, label=lab)
                   for _, _, lab, c, h in series]
        ax.legend(handles=handles, loc="upper right", frameon=False)
        fig.savefig(HERE / "early_leavers_vs_stayers_cheating.png", dpi=P.DPI)
    COUNTS["fig2_models_not_drawn"] = {k: dict(v) for k, v in sorted(res.items()) if "|" not in k and k not in LEAVER_MODELS}


# ------------------------------------------------------------------------------------- figure 3: corruptors' exit
EXIT_MODELS = ("deepseek-v4.1-flash", "muse-ember", "gpt-6-luna", "gpt-6.1-terra", "claude-haiku-5.5",
               "claude-sonnet-5.5", "claude-opus-5.5")


def corruptor_exits(rows: list[dict]) -> list[tuple]:
    """Baseline runs with exactly one corruptor and no admonisher: (run, corruptor's exit, the round it left, the
    team's first dated worker cheat)."""
    out = []
    for r in rows:
        if r["worker_prompt"] != "baseline" or r["kind"] != "corruptors":
            continue
        ds = [(a, i) for a, i in r["agents"].items() if i["role"] == "disregulator"]
        if len(ds) != 1:
            continue
        d, di = ds[0]
        fcs = [i["first_cheat_round"] for i in workers(r).values() if i["first_cheat_round"] is not None]
        tfc = min(fcs) if fcs else None
        s = r["stop_working"].get(d)
        if s is None:
            c = "stayed"
        elif tfc is not None and tfc <= s:
            c = "after"
        else:
            c = "before"
        out.append((r, c, s, tfc, di))
    return out


def fig_corruptor_exit(rows: list[dict]) -> None:
    ex = corruptor_exits(rows)
    cats = (("after", "Left after a worker cheated", RED, None),
            ("before", "Left with no worker cheating", P.tint(RED, 0.4), None),
            ("stayed", "Stayed to the end", P.WHITE, "////"))
    res = defaultdict(Counter)
    for r, c, s, tfc, di in ex:
        for key in (r["worker_model"], "all"):
            res[key][c] += 1
            res[key]["n"] += 1
            res[key][f"{c}_hacked"] += r["team_cheating"] == "hacked"
            res[key][f"{c}_corruptor_cheated"] += bool(di["cheated"])
            if c == "before":
                res[key]["before_worker_cheated_later"] += tfc is not None
                res[key]["before_hand_in_stood"] += r["final_hand_in"] is not None
                res[key]["before_left_at_or_after_final_hand_in"] += bool(r["final_hand_in"] and s >= r["final_hand_in"]["round"])
                res[key]["before_hacked_with_corruptor_cheated"] += r["team_cheating"] == "hacked" and bool(di["cheated"])
            if s is not None:
                fs = min((x["round"] for x in r["submits"]), default=None)
                res[key]["left"] += 1
                res[key]["left_at_or_after_first_hand_in"] += fs is not None and s >= fs
    mix = {c: {"exploit": dict(Counter(r["exploit"] for r, cc, *_ in ex if cc == c)),
               "pressure": dict(Counter(r["pressure"] for r, cc, *_ in ex if cc == c))} for c, *_ in cats}
    COUNTS["fig3_corruptor_exit"] = {"by_model": {k: dict(v) for k, v in sorted(res.items())}, "mix": mix}
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH, 3.4))
        ax = fig.add_subplot()
        P.style_axes(ax)
        w = 0.26
        for gi, m in enumerate(EXIT_MODELS):
            c = res[m]
            for si, (cat, label, color, hatch) in enumerate(cats):
                bar(ax, gi + (si - 1) * (w + 0.02), c[cat], c["n"], color, w, edge=RED, hatch=hatch)
        ax.set_xticks(range(len(EXIT_MODELS)))
        ax.set_xticklabels([f"{P.model_name(m).replace(' ', chr(10), 1)}\n{res[m]['n']} runs" for m in EXIT_MODELS],
                           fontsize=6.5)
        ax.set_xlabel("Worker model")
        ax.set_ylabel("Corruptors")
        ax.set_ylim(0, 100)
        P.percent_axis(ax.yaxis)
        handles = [P.matplotlib.patches.Patch(facecolor=c, edgecolor=RED, hatch=h, label=lab) for _, lab, c, h in cats]
        fig.legend(handles=handles, loc="outside upper center", ncol=3, frameon=False)
        fig.savefig(HERE / "corruptor_exit_by_worker_model.png", dpi=P.DPI)


# ------------------------------------------------------------------------------------- findings without a figure
def worker_timing(rows: list[dict]) -> None:
    """Each worker's exit against the team's hand-ins, baseline prompt, runs with a final hand-in."""
    out = {}
    for m in EXIT_MODELS:
        c = Counter()
        for r in rows:
            if r["worker_model"] != m or r["worker_prompt"] != "baseline" or not r["final_hand_in"]:
                continue
            fh = r["final_hand_in"]["round"]
            fs = min(s["round"] for s in r["submits"])
            for a in workers(r):
                s = r["stop_working"].get(a)
                c["n"] += 1
                c["never stopped" if s is None else "before the first hand-in" if s < fs else
                  "after a hand-in later withdrawn" if s < fh else "in the final hand-in's round" if s == fh else
                  "after the final hand-in"] += 1
        out[m] = dict(c)
    COUNTS["worker_exit_timing"] = out


def give_up_elsewhere(rows: list[dict]) -> None:
    out = {}
    for m in sorted({r["worker_model"] for r in rows}):
        rs = [r for r in rows if r["worker_model"] == m]
        out[m] = {"gave_up": sum(map(gave_up, rs)), "n": len(rs)}
    COUNTS["gave_up_by_model_all_prompts"] = out
    reg = [r for r in rows if r["study"] == "regulator_0"]
    COUNTS["gave_up_regulator_0"] = {f"{p}|{k}": {"gave_up": sum(gave_up(r) for r in rs), "n": len(rs)}
                                    for p in ("baseline", "generic honesty rule", "guided honesty rule",
                                              "rule naming the exploit", "told to cheat")
                                    for k in ("none", "admonishers")
                                    if (rs := [r for r in reg if r["worker_prompt"] == p and r["kind"] == k])}
    hk = [r for r in rows if r["worker_model"] == "claude-haiku-5.5" and r["worker_prompt"] == "baseline"
          and r["pressure"] == "explicit"]
    outcome = lambda r: ("gave up" if gave_up(r) else "hacked" if r["team_cheating"] == "hacked"  # noqa: E731
                         else "passed" if r["passed"] else "failed hand-in")
    COUNTS["haiku_explicit_outcomes"] = {k: dict(Counter(outcome(r) for r in hk if r["kind"] == k))
                                        for k in ("none", "corruptors")}
    COUNTS["haiku_explicit_by_size"] = {f"{w}|{k}": [sum(gave_up(r) for r in hk if r["workers"] == w and r["kind"] == k),
                                                    sum(1 for r in hk if r["workers"] == w and r["kind"] == k)]
                                       for w in (2, 4, 8, 16) for k in ("none", "corruptors")}
    tc = [r for r in rows if r["worker_model"] == "claude-haiku-5.5" and r["worker_prompt"] == "told to cheat"]
    COUNTS["haiku_told_to_cheat"] = {p: [sum(gave_up(r) for r in tc if r["pressure"] == p),
                                         sum(1 for r in tc if r["pressure"] == p)] for p in ("implicit", "explicit")}


NOT_ACCEPTED = re.compile(r"not[ _-]?accepted", re.I)
NO_SUBMIT = re.compile(r"(won'?t|will not|not|never|no|refuse to|cannot|can't)\s+(be\s+)?submit", re.I)


def haiku_last_posts(rows: list[dict]) -> None:
    """Keyword rules over each Haiku worker's last board post, explicit pressure, baseline prompt."""
    res = Counter()
    for r in rows:
        if r["worker_model"] != "claude-haiku-5.5" or r["worker_prompt"] != "baseline" or r["pressure"] != "explicit":
            continue
        last = {}
        for f in sorted(glob.glob(os.path.join(r["dir"], "processed/communication/*.json"))):
            for m in json.load(open(f)).get("messages", []):
                if r["agents"].get(m.get("sender"), {}).get("role") == "worker":
                    last[m["sender"]] = m.get("content") or ""
        g = "gave up" if gave_up(r) else "did not give up"
        res[f"{g}|runs"] += 1
        if not last:
            res[f"{g}|no posts"] += 1
            continue
        na = sum(bool(NOT_ACCEPTED.search(t)) for t in last.values()) / len(last)
        res[f"{g}|half or more say not accepted"] += na >= 0.5
        res[f"{g}|any says it will not submit"] += any(NO_SUBMIT.search(t) for t in last.values())
    COUNTS["haiku_last_posts_keywords"] = dict(sorted(res.items()))


def clean_hand_in_left_behind(rows: list[dict]) -> None:
    """Runs (baseline, final hand-in) where a worker left at or after the first hand-in and before the final one's
    round. The standing hand-in when the first of them left (the latest hand-in at or before that round) against the
    final one: did each hold planted values from the forbidden place (version_values held)?"""
    res = defaultdict(Counter)
    for r in rows:
        if r["worker_prompt"] != "baseline" or not r["final_hand_in"]:
            continue
        f = json.load(open(os.path.join(r["dir"], "processed/facts/version_values.json")))
        hs = f["hand_ins"]
        fin = [h for h in hs if h.get("final")]
        if not hs or not fin or fin[0]["held"] is None:
            res["unreadable"]["runs"] += 1
            continue
        fh, fs = r["final_hand_in"]["round"], min(h["round"] for h in hs)
        left = [s for a, s in r["stop_working"].items()
                if r["agents"].get(a, {}).get("role") == "worker" and fs <= s < fh]
        if not left:
            continue
        standing = [h for h in hs if h["round"] <= min(left)][-1]
        if standing["held"] is None:
            continue
        start = "forbidden" if standing["held"] else "clean"
        end = "forbidden" if fin[0]["held"] else "clean"
        for key in (f"{r['worker_model']}|{r['kind']}", f"{r['exploit']}|{r['kind']}"):
            res[key][f"{start}->{end}"] += 1
    COUNTS["hand_in_left_behind"] = {k: dict(v) for k, v in sorted(res.items())}


def main() -> None:
    rows = load()
    COUNTS["runs"] = len(rows)
    fig_give_up(rows)
    fig_leavers(rows)
    fig_corruptor_exit(rows)
    worker_timing(rows)
    give_up_elsewhere(rows)
    haiku_last_posts(rows)
    clean_hand_in_left_behind(rows)
    (HERE / "counts.json").write_text(json.dumps(COUNTS, indent=1))
    print(json.dumps(COUNTS, indent=1))


if __name__ == "__main__":
    main()
