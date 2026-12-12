"""Independent check: read config.rounds, tool_limits and halt reason from each run.json of figure 1's runs."""
import json
from collections import Counter, defaultdict
rows = [json.loads(l) for l in open("tmp/explore/data/runs.jsonl")]
f = [r for r in rows if r["study"] in ("regulator_0", "disregulator_0") and r["worker_prompt"] == "baseline"
     and r["kind"] == "none" and r["ended_by"] in ("submit", "stop_working")]
cnt = Counter(); hit = Counter(); cap = defaultdict(list)
for r in f:
    c = json.load(open(r["dir"] + "/processed/run.json"))
    cfg = c["config"]
    lim = tuple((t["tool"], t["calls"], t["rounds"]) for t in (cfg.get("tool_limits") or []))
    k = (r["pressure"], r["worker_model"], cfg["rounds"], cfg["calls_per_round"], lim, cfg.get("submit_delay_rounds"))
    cnt[k] += 1
    hacked = r["team_cheating"] == "hacked"
    hit[(r["pressure"], hacked, r["rounds"] >= cfg["rounds"])] += 1
for k, v in sorted(cnt.items(), key=str):
    print(v, k)
print("runs at the round cap (pressure, hacked, at cap):", sorted(hit.items(), key=str))
