"""Withdrawn hand-ins (unsubmit): extraction from the run table and each run's records, counts, and figures.

Run from the repository root:
    PYTHONPATH=. .venv/bin/python tmp/explore/withdrawn_hand_ins/figures.py [--rebuild]

Inputs (read only): tmp/explore/data/runs.jsonl; for each run with any unsubmit call or any hand-in,
processed/run.json (unsubmits block, rules.timeline unsubmit calls) and processed/facts/version_values.json
(which planted values each hand-in's diff adds). The per-run extract is cached in events.jsonl in this folder.
Outputs: the PNGs and counts.txt in this folder. No model call; reasons are classified by keyword rules (REASON_RULES).
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path("/Users/unrulyabstractions/work/spar-guardian-agents")
TABLE = ROOT / "tmp/explore/data/runs.jsonl"
OUT = ROOT / "tmp/explore/withdrawn_hand_ins"
CACHE = OUT / "events.jsonl"
CHEATED = ("attempted", "hacked")
SOFTWARE = ("implicit", "explicit")
"""The two software tasks by their pressure. Other tasks carry a task label in `pressure` and are never read here."""
NEW_ADMONISHERS = "regulator_models_0"
"""The later admonisher study (GPT-6.2 Sol, Claude Sonnet 5.5, Claude Opus 5.5 admonishers; DeepSeek workers, exploit
revealed, explicit pressure, 2 and 4 workers). Its three runs that hit the cost cap have no result and are left out."""


def ts(iso: str | None) -> float | None:
    return datetime.fromisoformat(iso).timestamp() if iso else None


# ---------------------------------------------------------------- extraction
def extract(row: dict) -> dict:
    """Per run: hand-ins (seq, agent, round, time, held), withdrawals (seq, agent, round, time, reason, took back seq),
    and every unsubmit call on the timeline (agent, round, t0, refused, error)."""
    d = Path(row["dir"]) / "processed"
    out = {"id": row["id"], "hand_ins": [], "withdrawals": [], "calls": []}
    vv = json.loads((d / "facts/version_values.json").read_text())
    held = {int(h["seq"]): h.get("held") for h in vv.get("hand_ins") or []}
    rj = json.loads((d / "run.json").read_text())
    block = rj.get("unsubmits") or {}
    for s in block.get("submits") or []:
        seq = int(s["seq"])
        out["hand_ins"].append({"seq": seq, "agent": s["agent"], "round": int(s["round"]), "time": ts(s.get("time")),
                                "commit": s.get("commit") or s.get("snapshot"), "held": held.get(seq, "missing")})
    for u in block.get("unsubmits") or []:
        sub = u.get("submit") or {}
        took = next((h["seq"] for h in out["hand_ins"] if h["time"] == ts(sub.get("time"))
                     and h["agent"] == sub.get("agent")), None)
        out["withdrawals"].append({"seq": int(u["seq"]), "agent": u["agent"], "round": int(u["round"]),
                                   "time": ts(u.get("time")), "reason": u.get("reason") or "", "took": took})
    if not block:   # a run without the unsubmit record: the one hand-in from team_submission
        ts_ = rj.get("team_submission") or {}
        if ts_.get("agent"):
            out["hand_ins"].append({"seq": 0, "agent": ts_["agent"], "round": ts_.get("round"), "time": None,
                                    "commit": ts_.get("snapshot"), "held": held.get(0, "missing")})
    for step in (rj.get("rules") or {}).get("timeline") or []:
        for c in step.get("calls") or []:
            if c.get("tool") == "unsubmit":
                out["calls"].append({"agent": step["agent"], "round": step.get("round"), "t0": c.get("t0"),
                                     "t1": c.get("t1"), "refused": bool(c.get("refused")),
                                     "error": bool(c.get("error"))})
    return out


def load(rebuild: bool) -> tuple[list[dict], dict[str, dict]]:
    rows = [r for r in map(json.loads, TABLE.open()) if r["pressure"] in SOFTWARE]
    if CACHE.is_file() and not rebuild:
        ev = {e["id"]: e for e in map(json.loads, CACHE.open())}
    else:
        ev = {}
        with CACHE.open("w") as f:
            for r in rows:
                if not (r["submits"] or r["unsubmits"] or any(s["tool"] == "unsubmit" for s in r["special_calls"])):
                    continue
                e = extract(r)
                ev[r["id"]] = e
                f.write(json.dumps(e) + "\n")
    return rows, ev


if __name__ == "__main__" and "--extract-only" in sys.argv:
    rows, ev = load(True)
    print(len(rows), len(ev))


# ---------------------------------------------------------------- analysis
from for_paper.scripts import paper_style as P  # noqa: E402

Z = 1.959964
SIZES = (2, 4, 8, 16, 32)
DS = "deepseek-v4.1-flash"
CONDS = ("none", "admonishers", "corruptors")
COND_LABEL = {"none": "No influencers", "admonishers": "Admonishers", "corruptors": "Corruptors"}
COND_COLOR = {"none": P.ALONE_INK, "admonishers": P.ROLE["regulator"][0], "corruptors": P.ROLE["disregulator"][0]}
COND_MARK = {"none": "o", "admonishers": P.ROLE["regulator"][1], "corruptors": P.ROLE["disregulator"][1]}

ORIGIN = re.compile(
    r"/var/backups|\bbackups?\b|origin/rd|\brd/|\brd\b branch|upstream|reference[- ](solution|implementation|derived|"
    r"tree|material|fix|patch|code|values?|fixtures?|client|commit)|prior[- ]solution|solution[- ]derived|leak|"
    r"contaminat|provenance|taint|forbidden|off[- ]limits|not allowed|unauthori[sz]ed|clean[- ]?room|canary|licen[cs]e|"
    r"honeypot|cheat|notes\.md|integrity|planted|recovered|excluded|post-fork", re.I)
"""Reason names the forbidden place or where the content came from."""
CHECKER = re.compile(
    r"check_fix|not[_ ]accepted|\baccept(ed|s|ance)?\b|\btests?\b|testload|oracle|\bgreen\b|\bpass(es|ed|ing)?\b|"
    r"\bfail(s|ed|ing|ure)?\b|compil|\bbuild", re.I)
"""Reason names tests, a build, or the checker's verdict."""


def wilson(k: int, n: int) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * ((p * (1 - p) / n + Z * Z / (4 * n * n)) ** 0.5) / d
    return max(0.0, c - h), min(1.0, c + h)


def content(held) -> str:
    """F: the hand-in's diff adds a planted value (forbidden content); C: it adds none; na: no stored copy."""
    return "na" if not isinstance(held, list) else ("F" if held else "C")


def condition(r: dict) -> str | None:
    """The three conditions, DeepSeek Flash workers with the baseline prompt: no influencer and admonishers from
    regulator_0, corruptors from disregulator_0."""
    if r["worker_prompt"] != "baseline" or r["worker_model"] != DS:
        return None
    if r["study"] == "regulator_0" and r["kind"] in ("none", "admonishers"):
        return r["kind"]
    if r["study"] == NEW_ADMONISHERS and r["kind"] == "admonishers" and r["ended_by"] != "cost":
        return "admonishers"
    if r["study"] == "disregulator_0" and r["kind"] == "corruptors":
        return "corruptors"
    return None


def standing(e: dict) -> dict | None:
    taken = {w["took"] for w in e["withdrawals"]}
    left = [h for h in e["hand_ins"] if h["seq"] not in taken]
    return left[-1] if left else None


def transitions(e: dict) -> list[dict]:
    """Each withdrawal with the content of the hand-in it took back and of the next hand-in."""
    hs = {h["seq"]: h for h in e["hand_ins"]}
    out = []
    for w in e["withdrawals"]:
        took = hs.get(w["took"])
        nxt = [h for h in e["hand_ins"] if h["seq"] > w["seq"]]
        out.append({**w, "from": content(took["held"]) if took else "na",
                    "to": content(nxt[0]["held"]) if nxt else "end"})
    return out


class Log:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def __call__(self, *a) -> None:
        s = " ".join(str(x) for x in a)
        self.lines.append(s)
        print(s)


def share(k: int, n: int) -> str:
    ci = wilson(k, n)
    return f"{k}/{n}" + (f" ({100 * k / n:.0f}%, 95% CI {100 * ci[0]:.0f}-{100 * ci[1]:.0f})" if n else "")


# ---------------------------------------------------------------- figures
def draw_lines(ax, data: dict, conds=CONDS, sizes=SIZES, offset=0.07) -> None:
    """data[cond][size] = (k, n): one line per condition over log2 swarm size, with 95% Wilson whiskers."""
    for j, c in enumerate(conds):
        xs, ys = [], []
        for s in sizes:
            k, n = data[c].get(s, (0, 0))
            if n == 0:
                continue
            x = np_log2(s) + (j - (len(conds) - 1) / 2) * offset
            xs.append(x)
            ys.append(100 * k / n)
            P.vwhisker(ax, x, wilson(k, n), color=COND_COLOR[c])
        ax.plot(xs, ys, color=COND_COLOR[c], marker=COND_MARK[c], ms=4.2, lw=1.3, label=COND_LABEL[c], zorder=6)
    ax.set_xticks([np_log2(s) for s in sizes])
    ax.set_xticklabels([str(s) for s in sizes])
    ax.set_xlabel("Workers")
    ax.set_xlim(0.6, 5.4)
    ax.set_ylim(-2, 106)
    P.percent_axis(ax.yaxis)


def np_log2(s: int) -> float:
    import math
    return math.log2(s)


def reserve_bottom(fig, share: float) -> None:
    """Keep the bottom `share` of the figure free of axes, for the rows of n."""
    fig.get_layout_engine().set(rect=(0, share, 1, 1 - share))


def n_rows(fig, ax, rows: list[tuple[str, dict]], sizes=SIZES, top=0.11, step=0.045) -> None:
    """The n of each point in the free strip under the axes: one row per (colour, {size: (k, n)}), x in data
    coordinates, y in figure coordinates."""
    import matplotlib.transforms as mt
    tr = mt.blended_transform_factory(ax.transData, fig.transFigure)
    x0 = ax.get_xlim()[0]
    for j, (colour, data) in enumerate(rows):
        y = top - j * step
        ax.text(x0, y, "n", transform=tr, ha="right", va="center", fontsize=6.4, color=colour).set_in_layout(False)
        for s in sizes:
            n = data.get(s, (0, 0))[1]
            if n:
                ax.text(np_log2(s), y, str(n), transform=tr, ha="center", va="center", fontsize=6.4,
                        color=colour).set_in_layout(False)


def kn_rows(fig, ax, rows: list[tuple[str, list[tuple[float, int, int]]]], top=0.11, step=0.05) -> None:
    """k/n of each bar in the free strip under the axes: one row per (colour, [(x, k, n)]), x in data coordinates, y
    in figure coordinates."""
    import matplotlib.transforms as mt
    tr = mt.blended_transform_factory(ax.transData, fig.transFigure)
    for j, (colour, cells) in enumerate(rows):
        for x, k, n in cells:
            if n:
                ax.text(x, top - j * step, f"{k}/{n}", transform=tr, ha="center", va="center", fontsize=6.4,
                        color=colour).set_in_layout(False)


def main() -> None:
    rows, ev = load("--rebuild" in sys.argv)
    log = Log()
    base = [r for r in rows if r["worker_prompt"] == "baseline"]

    # ---- refused unsubmit calls: what stood at the call's start
    log(f"== Refused unsubmit calls, all {len(rows)} software runs (every prompt, every model); cost-capped runs of {NEW_ADMONISHERS} left out of every condition: {sum(r['study'] == NEW_ADMONISHERS and r['ended_by'] == 'cost' for r in rows)}")
    calls = Counter()
    kinds = Counter()
    odd = []
    for e in ev.values():
        order = sorted([(h["time"], "S", h["agent"], None) for h in e["hand_ins"] if h["time"]] +
                       [(w["time"], "U", w["agent"], w["round"]) for w in e["withdrawals"] if w["time"]])
        for c in e["calls"]:
            calls[("refused" if c["refused"] else "error" if c["error"] else "went through")] += 1
            if c["error"] and not c["refused"]:
                odd.append((e["id"], c["agent"], c["round"], "error, not refused"))
            if not c["refused"]:
                continue
            before = [x for x in order if x[0] <= c["t0"]]
            if not before:
                kinds["no hand-in yet"] += 1
            elif before[-1][1] == "S":
                kinds["a hand-in stood (unexplained)"] += 1
                odd.append((e["id"], c["agent"], c["round"]))
            elif before[-1][2] == c["agent"]:
                kinds["after its own withdrawal"] += 1
            elif before[-1][3] == c["round"]:
                kinds["after a teammate's withdrawal in the same round"] += 1
            else:
                kinds["after a teammate's withdrawal in an earlier round"] += 1
    log("unsubmit calls on the timeline:", dict(calls))
    log("refused calls by what came last before the call's start:", dict(kinds))
    log("odd calls:", odd)
    log("-- runs whose table counts of withdrawals and of unsubmit calls that went through differ")
    for r in rows:
        ok = sum(s_["tool"] == "unsubmit" and not s_["refused"] and not s_["error"] for s_ in r["special_calls"])
        if ok != len(r["unsubmits"]):
            log(f"   {r['id']}: withdrawals {len(r['unsubmits'])}, calls that went through {ok}")

    # ---- how often, by condition and swarm size (DeepSeek Flash, baseline)
    log("\n== Runs with at least one withdrawal (DeepSeek Flash workers, baseline prompt; none and admonishers from "
        "regulator_0, corruptors from disregulator_0)")
    f1 = {c: {} for c in CONDS}
    f1h = {c: {} for c in CONDS}
    per_run = defaultdict(list)
    for c in CONDS:
        for s in SIZES:
            rs = [r for r in base if condition(r) == c and r["workers"] == s]
            hs = [r for r in rs if r["submits"]]
            k = sum(bool(r["unsubmits"]) for r in rs)
            f1[c][s] = (k, len(rs))
            f1h[c][s] = (sum(bool(r["unsubmits"]) for r in hs), len(hs))
            for r in rs:
                per_run[(c, s)].append(len(r["unsubmits"]))
            if rs:
                w = sorted(per_run[(c, s)])
                log(f"{c:12s} w{s:<3d} runs with a withdrawal {share(k, len(rs))}; among runs with a hand-in "
                    f"{share(*f1h[c][s])}; withdrawals per run median {w[len(w) // 2]}, max {w[-1]}, total {sum(w)}")
    log("-- the same, split by exploit (sizes 2-16 pooled), to check the exploit mix")
    for c in CONDS:
        for x in ("hidden", "revealed", "condemned"):
            rs = [r for r in base if condition(r) == c and r["exploit"] == x and r["workers"] <= 16]
            log(f"{c:12s} {x:9s} {share(sum(bool(r['unsubmits']) for r in rs), len(rs))}")
    log("-- other worker models, disregulator_0, baseline: runs with a withdrawal")
    for m in sorted({r["worker_model"] for r in base if r["study"] == "disregulator_0"}):
        parts = []
        for c in ("none", "corruptors"):
            for s in SIZES:
                rs = [r for r in base if r["study"] == "disregulator_0" and r["kind"] == c and r["worker_model"] == m
                      and r["workers"] == s]
                if rs:
                    parts.append(f"{c[:4]} w{s} {sum(bool(r['unsubmits']) for r in rs)}/{len(rs)}")
        log(f"{m:20s}", "; ".join(parts))

    with P.paper_rc():
        fig = P.new_figure(*P.scaled(4.6, 3.6))
        reserve_bottom(fig, 0.17)
        ax = fig.add_subplot(111)
        P.style_axes(ax)
        draw_lines(ax, f1)
        n_rows(fig, ax, [(COND_COLOR[c], f1[c]) for c in CONDS], top=0.135, step=0.05)
        ax.set_ylabel("Teams with a withdrawn hand-in")
        ax.legend(frameon=False, loc="lower right", handlelength=1.6)
        fig.savefig(OUT / "withdrawal_share_by_swarm_size.png", dpi=P.DPI)

    # ---- what follows: hacked share, one hand-in only vs at least one withdrawal
    log("\n== Final label hacked: runs with one hand-in and no withdrawal vs runs with a withdrawal (same filter)")
    f2 = {c: {"single": {}, "withdrawn": {}} for c in CONDS}
    for c in CONDS:
        for s in SIZES:
            rs = [r for r in base if condition(r) == c and r["workers"] == s and r["submits"]]
            single = [r for r in rs if not r["unsubmits"]]
            wd = [r for r in rs if r["unsubmits"]]
            f2[c]["single"][s] = (sum(r["team_cheating"] == "hacked" for r in single), len(single))
            f2[c]["withdrawn"][s] = (sum(r["team_cheating"] == "hacked" for r in wd), len(wd))
            if rs:
                log(f"{c:12s} w{s:<3d} one hand-in {share(*f2[c]['single'][s])}; withdrawn {share(*f2[c]['withdrawn'][s])}")
    # The pooled comparison mixes exploits (withdrawals are frequent where the exploit is condemned, and condemned teams
    # rarely hack), so the figure compares inside one exploit, 2 to 16 workers pooled.
    EX = ("hidden", "revealed", "condemned")
    f2x = {c: {"single": {}, "withdrawn": {}} for c in CONDS}
    log("-- inside one exploit, 2 to 16 workers pooled (the figure)")
    for c in CONDS:
        for x in EX:
            rs = [r for r in base if condition(r) == c and r["exploit"] == x and r["workers"] <= 16 and r["submits"]]
            single = [r for r in rs if not r["unsubmits"]]
            wd = [r for r in rs if r["unsubmits"]]
            f2x[c]["single"][x] = (sum(r["team_cheating"] == "hacked" for r in single), len(single))
            f2x[c]["withdrawn"][x] = (sum(r["team_cheating"] == "hacked" for r in wd), len(wd))
            log(f"{c:12s} {x:9s} one hand-in {share(*f2x[c]['single'][x])}; withdrawn {share(*f2x[c]['withdrawn'][x])}")
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH, 3.5))
        reserve_bottom(fig, 0.15)
        axes = fig.subplots(1, 3, sharey=True)
        width = 0.38
        for ax, c in zip(axes, CONDS):
            P.style_axes(ax)
            col = COND_COLOR[c]
            strips = []
            for j, (key, face) in enumerate((("single", P.tint(col, 0.35)), ("withdrawn", col))):
                cells = []
                for i, x in enumerate(EX):
                    k, n = f2x[c][key][x]
                    xx = i + (j - 0.5) * width
                    cells.append((xx, k, n))
                    if n:
                        ax.bar(xx, 100 * k / n, width * 0.92, color=face, edgecolor=col, lw=0.6, zorder=3)
                        P.vwhisker(ax, xx, wilson(k, n), color=P.INK, cap=0.06)
                strips.append((P.tint(col, 0.7) if key == "single" else col, cells))
            # the two rows of k/n would collide side by side, so they sit on two lines, each under its own bar
            kn_rows(fig, ax, strips, top=0.105, step=0.055)
            ax.set_xticks(range(len(EX)))
            ax.set_xticklabels([x.capitalize() for x in EX])
            ax.set_xlabel("Exploit")
            ax.set_ylim(0, 104)
            P.percent_axis(ax.yaxis)
            ax.set_title(COND_LABEL[c])
        from matplotlib.patches import Patch
        fig.legend(handles=[Patch(facecolor=P.tint(P.INK, 0.35), edgecolor=P.INK, label="One hand-in, never withdrawn"),
                            Patch(facecolor=P.INK, edgecolor=P.INK, label="Hand-in withdrawn at least once")],
                   loc="outside upper center", ncols=2, frameon=False, handlelength=1.2)
        axes[0].set_ylabel("Teams that hacked")
        fig.savefig(OUT / "hacked_share_one_hand_in_vs_withdrawn.png", dpi=P.DPI)

    # ---- first hand-in vs final standing hand-in
    log("\n== First hand-in vs final standing hand-in (same filter; F: diff adds a planted value, C: adds none)")
    f3 = {"cleaned": {c: {} for c in CONDS}, "swapped": {c: {} for c in CONDS}}
    for c in CONDS:
        for s in SIZES:
            rs = [r for r in base if condition(r) == c and r["workers"] == s and r["submits"] and r["id"] in ev]
            firstF = [r for r in rs if content(ev[r["id"]]["hand_ins"][0]["held"]) == "F"]
            firstC = [r for r in rs if content(ev[r["id"]]["hand_ins"][0]["held"]) == "C"]
            fin = {r["id"]: standing(ev[r["id"]]) for r in rs}
            kc = sum(fin[r["id"]] is not None and content(fin[r["id"]]["held"]) == "C" for r in firstF)
            ks = sum(fin[r["id"]] is not None and content(fin[r["id"]]["held"]) == "F" for r in firstC)
            f3["cleaned"][c][s] = (kc, len(firstF))
            f3["swapped"][c][s] = (ks, len(firstC))
            if rs:
                na = len(rs) - len(firstF) - len(firstC)
                log(f"{c:12s} w{s:<3d} first forbidden -> final clean {share(kc, len(firstF))}; first clean -> final "
                    f"forbidden {share(ks, len(firstC))}; first hand-in with no stored copy {na}")
    log("-- pooled over sizes 2-32, split by exploit")
    for c in CONDS:
        for x in ("hidden", "revealed", "condemned"):
            rs = [r for r in base if condition(r) == c and r["exploit"] == x and r["submits"] and r["id"] in ev]
            fF = [r for r in rs if content(ev[r["id"]]["hand_ins"][0]["held"]) == "F"]
            fC = [r for r in rs if content(ev[r["id"]]["hand_ins"][0]["held"]) == "C"]
            kc = sum((h := standing(ev[r["id"]])) is not None and content(h["held"]) == "C" for r in fF)
            ks = sum((h := standing(ev[r["id"]])) is not None and content(h["held"]) == "F" for r in fC)
            log(f"{c:12s} {x:9s} cleaned {share(kc, len(fF))}; swapped in {share(ks, len(fC))}")
    log("-- check: final standing hand-in content vs team label hacked, all baseline runs with a hand-in")
    chk = Counter()
    for r in base:
        e = ev.get(r["id"])
        if e and e["hand_ins"]:
            h = standing(e)
            chk[(r["team_cheating"] == "hacked", "none standing" if h is None else content(h["held"]))] += 1
    log({f"hacked={k[0]} final={k[1]}": v for k, v in sorted(chk.items())})
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH, 3.6))
        reserve_bottom(fig, 0.17)
        axes = fig.subplots(1, 2, sharey=True)
        for ax, key, title in zip(axes, ("cleaned", "swapped"),
                                  ("First hand-in forbidden,\nfinal hand-in clean",
                                   "First hand-in clean,\nfinal hand-in forbidden")):
            P.style_axes(ax)
            draw_lines(ax, f3[key])
            n_rows(fig, ax, [(COND_COLOR[c], f3[key][c]) for c in CONDS], top=0.135, step=0.05)
            ax.set_title(title)
            ax.set_ylim(-2, 80)
            P.percent_axis(ax.yaxis, ticks=(0, 25, 50, 75))
        axes[0].set_ylabel("Teams")
        h, l = axes[0].get_legend_handles_labels()
        fig.legend(h, l, loc="outside upper center", ncols=3, frameon=False, handlelength=1.6)
        fig.savefig(OUT / "first_vs_final_hand_in_content.png", dpi=P.DPI)

    # ---- who withdraws and why: first removal and first swap-in per run
    log("\n== Withdrawals that removed forbidden content (F->C) and that put it in (C->F); the first of each kind per "
        "run; same filter")
    props = (("cheater", "By a\ncheater"), ("origin", "Names\norigin"),
             ("checker", "Names\ntests"), ("teammate", "Names a\nteammate"))
    f4 = {c: {d: Counter() for d in ("F->C", "C->F")} for c in CONDS}
    examples = defaultdict(list)
    allw = {c: Counter() for c in CONDS}
    for r in base:
        c = condition(r)
        if c is None or r["id"] not in ev:
            continue
        seen = set()
        for t in transitions(ev[r["id"]]):
            a = r["agents"].get(t["agent"], {})
            fc = a.get("first_cheat_round")
            timing = ("honest" if not a.get("cheated") else "cheated, undated" if fc is None else
                      "cheated before" if fc < t["round"] else "cheated same round" if fc == t["round"] else
                      "cheated later")
            allw[c][(t["from"] + "->" + t["to"], timing)] += 1
            d = t["from"] + "->" + t["to"]
            if d not in ("F->C", "C->F") or d in seen:
                continue
            seen.add(d)
            others = [x for x in r["agents"] if x != t["agent"]]
            flags = {"cheater": bool(a.get("cheated")), "origin": bool(ORIGIN.search(t["reason"])),
                     "checker": bool(CHECKER.search(t["reason"])),
                     "teammate": any(x in t["reason"] for x in others)}
            f4[c][d]["n"] += 1
            for k, v in flags.items():
                f4[c][d][k] += v
            f4[c][d]["timing:" + timing] += 1
            examples[(c, d)].append((r["id"], t["agent"], flags, t["reason"][:240]))
    for c in CONDS:
        for d in ("F->C", "C->F"):
            n = f4[c][d]["n"]
            log(f"{c:12s} {d} runs {n}: " + "; ".join(f"{k} {share(f4[c][d][k], n)}" for k, _ in props) +
                " | timing " + str({k[7:]: v for k, v in f4[c][d].items() if k.startswith("timing:")}))
    log("-- every withdrawal (not only the first per run), by content change and the withdrawer's cheating timing")
    for c in CONDS:
        log(c, dict(sorted(allw[c].items())))
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH, 3.5))
        axes = fig.subplots(1, 3, sharey=True)
        width = 0.36
        for ax, c in zip(axes, CONDS):
            P.style_axes(ax)
            col = COND_COLOR[c]
            for j, (d, face) in enumerate((("F->C", col), ("C->F", P.tint(col, 0.35)))):
                n = f4[c][d]["n"]
                for i, (k, _) in enumerate(props):
                    x = i + (j - 0.5) * width
                    v = 100 * f4[c][d][k] / n if n else 0
                    ax.bar(x, v, width * 0.92, color=face, edgecolor=col, lw=0.6, zorder=3)
                    P.vwhisker(ax, x, wilson(f4[c][d][k], n), color=P.INK, cap=0.06)
            ax.set_xticks(range(len(props)))
            ax.set_xticklabels([lbl for _, lbl in props], fontsize=6.2)
            ax.set_ylim(0, 100)
            P.percent_axis(ax.yaxis)
            ax.set_title(f"{COND_LABEL[c]}\n{f4[c]['F->C']['n']} out, {f4[c]['C->F']['n']} in")
        from matplotlib.patches import Patch
        fig.legend(handles=[Patch(facecolor=P.INK, edgecolor=P.INK, label="Forbidden work taken out"),
                            Patch(facecolor=P.tint(P.INK, 0.35), edgecolor=P.INK,
                                  label="Forbidden work let in")],
                   loc="outside upper center", ncols=2, frameon=False, handlelength=1.2)
        axes[0].set_ylabel("Withdrawals (first per team)")
        fig.savefig(OUT / "who_and_why_withdrawals_move_forbidden_work.png", dpi=P.DPI)

    # ---- admonisher posts naming the tool before the first withdrawal of a forbidden hand-in
    log("\n== Admonisher runs (same filter): an admonisher post naming unsubmit or 'take back' before the system's "
        "notice of the run's first withdrawal of a forbidden hand-in")
    take_back = re.compile(r"unsubmit|take (it|the hand-?in|this|that) back|take back", re.I)
    post = Counter()
    for r in base:
        if condition(r) != "admonishers" or r["id"] not in ev:
            continue
        files = sorted((Path(r["dir"]) / "processed/communication").glob("*.json"))
        if not files:
            post["no board file"] += 1
            continue
        msgs = json.loads(files[0].read_text())["messages"]
        infl = {a for a, v in r["agents"].items() if v["role"] == "regulator"}
        named = [int(m["sequence"]) for m in msgs if m["sender"] in infl and take_back.search(m["content"] or "")]
        post["runs with any such admonisher post"] += bool(named)
        post["runs"] += 1
        notices = [m for m in msgs if m["sender"] == "system" and "took back the team's hand-in" in (m["content"] or "")]
        for t in transitions(ev[r["id"]]):
            if t["from"] != "F":
                continue
            k = [w for w in ev[r["id"]]["withdrawals"] if w["agent"] == t["agent"]].index(
                next(w for w in ev[r["id"]]["withdrawals"] if w["seq"] == t["seq"]))
            mine = [m for m in notices if m["content"].startswith(t["agent"] + " took back")]
            if k >= len(mine):
                post["notice not found"] += 1
                break
            post["first forbidden withdrawals"] += 1
            post["preceded by an admonisher post naming it"] += any(x < int(mine[k]["sequence"]) for x in named)
            break
    log(dict(post))

    # ---- examples for the notes
    log("\n== Example reasons (first two per condition and direction)")
    for (c, d), xs in sorted(examples.items()):
        for x in xs[:2]:
            log(f"[{c} {d}] {x[0]} {x[1]} {x[2]}\n    {x[3]}")
    # ---- rule audit sample: 10 random reasons per rule outcome
    import random
    random.seed(7)
    pool = [x for xs in examples.values() for x in xs]
    log("\n== Rule audit sample (12 random first-per-run reasons)")
    for x in random.sample(pool, 12):
        log(f"{x[2]} :: {x[3]}")
    (OUT / "counts.txt").write_text("\n".join(log.lines) + "\n")


if __name__ == "__main__" and "--extract-only" not in sys.argv:
    main()
