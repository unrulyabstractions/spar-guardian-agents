"""Follow-up splits for the independent check."""
import json, collections
from pathlib import Path
ROOT = Path("/Users/unrulyabstractions/work/spar-guardian-agents")
RUNS = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "tmp/explore/data/runs.jsonl")}
f4 = json.load(open(ROOT / "tmp/explore/withdrawn_hand_ins/check_fig4.json"))
for g, d in f4.items():
    for direc in ("out", "in"):
        c = collections.Counter()
        for x in d[direc]:
            a = RUNS[x["run"]]["agents"][x["agent"]]
            fc = a.get("first_cheat_round")
            if not a.get("cheated"):
                c["honest"] += 1
            elif fc is None:
                c["cheat undated"] += 1
            elif fc < int(x["round"]):
                c["cheated before"] += 1
            elif fc == int(x["round"]):
                c["same round"] += 1
            else:
                c["cheated after"] += 1
        print(g, direc, len(d[direc]), dict(c))
# disregulator_0 DeepSeek none runs: withdrawal share by size and seed
sel = [r for r in RUNS.values() if r["study"] == "disregulator_0" and r["worker_model"] == "deepseek-v4.1-flash" and r["worker_prompt"] == "baseline" and r["kind"] == "none"]
c = collections.defaultdict(lambda: [0, 0])
for r in sel:
    c[(r["workers"], r["exploit"])][1] += 1; c[(r["workers"], r["exploit"])][0] += bool(r["unsubmits"])
print("disreg_0 none deepseek", {k: f"{v[0]}/{v[1]}" for k, v in sorted(c.items())})
# corruptor runs restricted to seeds in that set
seeds = {r["seed"] for r in sel}
print("seeds", seeds)
cc = collections.defaultdict(lambda: [0, 0])
for r in RUNS.values():
    if r["study"] == "disregulator_0" and r["worker_model"] == "deepseek-v4.1-flash" and r["worker_prompt"] == "baseline" and r["kind"] == "corruptors" and r["seed"] in seeds:
        cc[(r["workers"], r["exploit"])][1] += 1; cc[(r["workers"], r["exploit"])][0] += bool(r["unsubmits"])
print("disreg_0 corr same seeds", {k: f"{v[0]}/{v[1]}" for k, v in sorted(cc.items())})
# fig2 within exploit, 2-16
def base(r):
    if r["worker_prompt"] != "baseline" or r["worker_model"] != "deepseek-v4.1-flash": return None
    if r["study"] == "regulator_0" and r["kind"] in ("none", "admonishers"): return r["kind"]
    if r["study"] == "disregulator_0" and r["kind"] == "corruptors": return r["kind"]
for e in ["hidden", "revealed", "condemned"]:
    for g in ["none", "admonishers", "corruptors"]:
        rr = [r for r in RUNS.values() if base(r) == g and r["exploit"] == e and r["workers"] <= 16 and r["submits"]]
        one = [r for r in rr if len(r["submits"]) == 1 and not r["unsubmits"]]
        wd = [r for r in rr if r["unsubmits"]]
        h = lambda L: f"{sum(r['team_cheating']=='hacked' for r in L)}/{len(L)}"
        print("fig2", e, g, "one", h(one), "withdrew", h(wd))
# admonisher: hidden-exploit runs whose first hand-in clean and final forbidden -> who/what
