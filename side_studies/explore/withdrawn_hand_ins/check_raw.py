"""Print hand-in/withdrawal sequences with held values and reasons for chosen runs."""
import json, sys
from pathlib import Path
ROOT = Path("/Users/unrulyabstractions/work/spar-guardian-agents")
RUNS = {json.loads(l)["id"]: json.loads(l) for l in open(ROOT / "tmp/explore/data/runs.jsonl")}
for rid in sys.argv[1:]:
    r = RUNS[rid]; d = Path(r["dir"]) / "processed"
    vv = json.load(open(d / "facts/version_values.json")); rj = json.load(open(d / "run.json"))
    print("\n####", rid, r["exploit"], r["pressure"], "label", r["team_cheating"], "passed", r["passed"], "values", vv["values"])
    ev = [(h["seq"], "SUB", h["agent"], h["round"], h["held"], r["agents"].get(h["agent"], {}).get("rung"), "") for h in vv["hand_ins"]]
    ev += [(int(u["seq"]), "UNS", u["agent"], u["round"], "", r["agents"].get(u["agent"], {}).get("rung"), (u.get("reason") or "")[:400]) for u in rj["unsubmits"]["unsubmits"]]
    for e in sorted(ev)[:30]:
        print(e)
