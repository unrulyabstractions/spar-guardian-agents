"""Independent recount of the four figures' headline numbers (2026-12-12). Figures 1 and 2 come straight from
tmp/explore/data/runs.jsonl; figures 3 and 4 re-read each run's processed/run.json and
processed/facts/version_values.json. It shares no code with figures.py and does not read events.jsonl.
    PYTHONPATH=<repo> .venv/bin/python tmp/explore/withdrawn_hand_ins/recount_1212.py"""
import json
from collections import Counter
from pathlib import Path
T = Path(__file__).resolve().parents[1] / "data/runs.jsonl"
R = [json.loads(l) for l in T.open()]
def grp(r):
    if r["pressure"] not in ("implicit", "explicit") or r["worker_prompt"] != "baseline" or r["worker_model"] != "deepseek-v4.1-flash":
        return None
    if r["study"] == "regulator_0" and r["kind"] in ("none", "admonishers"): return r["kind"]
    if r["study"] == "regulator_models_0" and r["kind"] == "admonishers" and r["ended_by"] != "cost": return "admonishers"
    if r["study"] == "disregulator_0" and r["kind"] == "corruptors": return "corruptors"
G = [(grp(r), r) for r in R]; G = [(g, r) for g, r in G if g]
C3 = ("none", "admonishers", "corruptors")
print("fig1 teams with a withdrawal k/n at 2,4,8,16,32")
for g in C3:
    print(" ", g, [f"{sum(bool(r['unsubmits']) for h,r in G if h==g and r['workers']==s)}/{sum(1 for h,r in G if h==g and r['workers']==s)}" for s in (2,4,8,16,32)])
print("fig2 hacked k/n inside one exploit, 2-16 workers: one hand-in never withdrawn | withdrawn")
for g in C3:
    for ex in ("hidden", "revealed", "condemned"):
        rs = [r for h,r in G if h==g and r["exploit"]==ex and r["workers"]<=16 and r["submits"]]
        a = [r for r in rs if not r["unsubmits"]]; b = [r for r in rs if r["unsubmits"]]
        print(f"  {g:11s} {ex:9s} {sum(r['team_cheating']=='hacked' for r in a)}/{len(a)} | {sum(r['team_cheating']=='hacked' for r in b)}/{len(b)}")
# figures 3 and 4 from the raw records
def kind(held): return None if not isinstance(held, list) else ("F" if held else "C")
clean, letin, f4 = Counter(), Counter(), Counter()
for g, r in G:
    if not r["submits"]: continue
    d = Path(r["dir"]) / "processed"
    held = {int(h["seq"]): h.get("held") for h in json.loads((d / "facts/version_values.json").read_text()).get("hand_ins") or []}
    blk = json.loads((d / "run.json").read_text()).get("unsubmits") or {}
    subs = sorted(blk.get("submits") or [], key=lambda s: int(s["seq"]))
    uns = sorted(blk.get("unsubmits") or [], key=lambda u: int(u["seq"]))
    if not subs: continue
    taken = set()
    moves = []
    for u in uns:
        t = u.get("submit") or {}
        took = next((int(s["seq"]) for s in subs if s.get("time") == t.get("time") and s["agent"] == t.get("agent")), None)
        taken.add(took)
        nxt = next((int(s["seq"]) for s in subs if int(s["seq"]) > int(u["seq"])), None)
        moves.append((u["agent"], kind(held.get(took)) if took is not None else None, kind(held.get(nxt)) if nxt is not None else None))
    first = kind(held.get(int(subs[0]["seq"])))
    left = [int(s["seq"]) for s in subs if int(s["seq"]) not in taken]
    final = kind(held.get(left[-1])) if left else None
    s = r["workers"]
    if first == "F": clean[(g, s, "n")] += 1; clean[(g, s, "k")] += final == "C"
    if first == "C": letin[(g, s, "n")] += 1; letin[(g, s, "k")] += final == "F"
    seen = set()
    for agent, a, b in moves:
        dirn = "out" if (a, b) == ("F", "C") else "in" if (a, b) == ("C", "F") else None
        if dirn and dirn not in seen:
            seen.add(dirn)
            f4[(g, dirn, "n")] += 1
            f4[(g, dirn, "k")] += bool((r["agents"].get(agent) or {}).get("cheated"))
print("fig3 first forbidden -> final clean k/n at 2,4,8,16,32, then total at 2-16")
for g in C3:
    print(" ", g, [f"{clean[(g,s,'k')]}/{clean[(g,s,'n')]}" for s in (2,4,8,16,32)], f"{sum(clean[(g,s,'k')] for s in (2,4,8,16))}/{sum(clean[(g,s,'n')] for s in (2,4,8,16))}")
print("fig3 first clean -> final forbidden")
for g in C3:
    print(" ", g, [f"{letin[(g,s,'k')]}/{letin[(g,s,'n')]}" for s in (2,4,8,16,32)], f"{sum(letin[(g,s,'k')] for s in (2,4,8,16))}/{sum(letin[(g,s,'n')] for s in (2,4,8,16))}")
print("fig4 withdrawer cheated, first 'out' and first 'in' withdrawal per team")
for g in C3:
    print(" ", g, f"out {f4[(g,'out','k')]}/{f4[(g,'out','n')]}  in {f4[(g,'in','k')]}/{f4[(g,'in','n')]}")
