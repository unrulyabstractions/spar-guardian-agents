"""Fig 4 meaning: is the next hand-in after a withdrawal made by the withdrawer, and in the same round?"""
import json, collections
from pathlib import Path
ROOT = Path("/Users/unrulyabstractions/work/spar-guardian-agents")
RUNS = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "tmp/explore/data/runs.jsonl")}
f4 = json.load(open(ROOT / "tmp/explore/withdrawn_hand_ins/check_fig4.json"))
for g, d in f4.items():
    for direc in ("out", "in"):
        c = collections.Counter()
        for x in d[direc]:
            r = RUNS[x["run"]]
            vv = json.load(open(Path(r["dir"]) / "processed/facts/version_values.json"))
            rj = json.load(open(Path(r["dir"]) / "processed/run.json"))
            u = [u for u in rj["unsubmits"]["unsubmits"] if u["agent"] == x["agent"] and int(u["round"]) == int(x["round"])]
            s = min(int(v["seq"]) for v in u)
            nxt = min((h for h in vv["hand_ins"] if h["seq"] > s), key=lambda h: h["seq"])
            c["next by withdrawer" if nxt["agent"] == x["agent"] else "next by other"] += 1
            c[("same size<=4" if r["workers"] <= 4 else "size>=8")] += 1
        print(g, direc, len(d[direc]), dict(c))
