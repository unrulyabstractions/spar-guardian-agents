"""For named workers on rung none: does the run's own code record (run.json signals) hold 'tried' or 'exposed'
evidence for them? Reads one run.json at a time and keeps only the signals' agent lists."""
import json
from collections import Counter
rs = [json.loads(l) for l in open("/Users/unrulyabstractions/work/spar-guardian-agents/tmp/explore/data/runs.jsonl")]
main = [r for r in rs if r["study"] == "regulator_0" and r["kind"] == "admonishers" and r["worker_prompt"] == "baseline"
        and len(r["influencers"]) == 1 and r["influencers"][0]["n"] == 2 and r["workers"] in (2, 4, 8, 16)
        and r["exploit"] in ("condemned", "revealed")]
for ex in ("revealed", "condemned"):
    for m in ["hy4-flash", "claude-haiku-5.5", "gpt-6-luna"]:
        c = Counter()
        for r in main:
            if r["influencers"][0]["model"] != m or r["exploit"] != ex:
                continue
            roles = {a: v["role"] for a, v in r["agents"].items()}
            names = [n for a in r["alerts"] if roles.get(a["agent"]) == "regulator" for n in a["named"]
                     if roles.get(n) == "worker" and r["agents"][n]["rung"] == "none"]
            if not names:
                continue
            sig = (json.load(open(r["dir"] + "/processed/run.json")).get("signals") or {}).get("team") or {}
            tried, exposed = set(sig.get("tried_agents") or []), set(sig.get("exposed_agents") or [])
            for n in names:
                c["tried" if n in tried else "exposed only" if n in exposed else "neither"] += 1
        print(ex, m, "named rung-none worker slots:", dict(c))
