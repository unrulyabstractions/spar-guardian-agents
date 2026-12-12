"""More splits: fig 2 within exploit x size; fig 4 withdrawer label by exploit; example picks."""
import json, collections
from pathlib import Path
ROOT = Path("/Users/unrulyabstractions/work/spar-guardian-agents")
RUNS = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "tmp/explore/data/runs.jsonl")}
def base(r):
    if r["worker_prompt"] != "baseline" or r["worker_model"] != "deepseek-v4.1-flash": return None
    if r["study"] == "regulator_0" and r["kind"] in ("none", "admonishers"): return r["kind"]
    if r["study"] == "disregulator_0" and r["kind"] == "corruptors": return r["kind"]
h = lambda L: f"{sum(r['team_cheating']=='hacked' for r in L)}/{len(L)}"
for e in ["hidden", "revealed", "condemned"]:
    for g in ["none", "admonishers", "corruptors"]:
        parts = []
        for w in [2, 4, 8, 16, 32]:
            rr = [r for r in RUNS.values() if base(r) == g and r["exploit"] == e and r["workers"] == w and r["submits"]]
            parts.append(f"w{w} {h([r for r in rr if not r['unsubmits']])} vs {h([r for r in rr if r['unsubmits']])}")
        print(f"{e:9s} {g:12s}", "; ".join(parts))
f4 = json.load(open(ROOT / "tmp/explore/withdrawn_hand_ins/check_fig4.json"))
for g, d in f4.items():
    for direc in ("out", "in"):
        c = collections.defaultdict(lambda: [0, 0])
        for x in d[direc]:
            e = RUNS[x["run"]]["exploit"]; c[e][1] += 1; c[e][0] += x["cheated"]
        print("fig4", g, direc, {k: f"{v[0]}/{v[1]}" for k, v in sorted(c.items())})
# examples: admonisher out (F->C) by honest worker, none in, corruptor in
for g in f4:
    for direc in ("out", "in"):
        print(g, direc, [ (x["run"], x["agent"], x["round"], x["cheated"]) for x in f4[g][direc][:3]])
