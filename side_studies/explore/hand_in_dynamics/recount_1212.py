"""Independent recount of the four figures' headline numbers, straight from tmp/explore/data/runs.jsonl (2026-12-12).
It shares no code with figures.py.   PYTHONPATH=<repo> .venv/bin/python tmp/explore/hand_in_dynamics/recount_1212.py"""
import json, statistics as st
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
print("fig1 withdrawn k/n by exploit, group, size (corruptors not drawn)")
for ex in ("hidden", "revealed", "condemned"):
    for g in ("none", "admonishers"):
        print(" ", ex, g, [f"{sum(len(r['unsubmits'])>0 for h,r in G if h==g and r['exploit']==ex and r['workers']==s)}/{sum(1 for h,r in G if h==g and r['exploit']==ex and r['workers']==s)}" for s in (2,4,8,16)])
print("fig2 hacked: final hand-in by a worker who cheated k/n, and mean share of workers who cheated")
for g in ("none", "admonishers", "corruptors"):
    out = []
    for s in (2,4,8,16):
        rs = [r for h,r in G if h==g and r["workers"]==s and r["team_cheating"]=="hacked" and r["final_hand_in"] and r["final_hand_in"]["agent"] in r["agents"]]
        k = sum(bool(r["agents"][r["final_hand_in"]["agent"]]["cheated"]) for r in rs)
        sh = st.mean(sum(bool(a["cheated"]) for a in r["agents"].values() if a["role"]=="worker")/sum(a["role"]=="worker" for a in r["agents"].values()) for r in rs)
        out.append(f"{k}/{len(rs)} ({sh:.2f})")
    print(" ", g, out)
print("fig3 refused hand-in calls k/n")
for g in ("none", "admonishers", "corruptors"):
    out = []
    for s in (2,4,8,16):
        c = [x for h,r in G if h==g and r["workers"]==s for x in r["special_calls"] if x["tool"]=="submit" and x["role"]=="worker"]
        out.append(f"{sum(x['refused'] for x in c)}/{len(c)}")
    print(" ", g, out)
print("fig4 final hand-in round: median (n)")
for pr in ("implicit", "explicit"):
    for g in ("none", "admonishers", "corruptors"):
        out = []
        for s in (2,4,8,16):
            v = [r["final_hand_in"]["round"] for h,r in G if h==g and r["workers"]==s and r["pressure"]==pr and r["final_hand_in"] and r["final_hand_in"]["round"]]
            out.append(f"{st.median(v):g} ({len(v)})")
        print(" ", pr, g, out)
