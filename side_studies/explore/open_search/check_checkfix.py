"""Independent check: check_fix calls that ran (swe.check_fix_calls in run.json) against attempts in the table,
and their answers, for figure 1's explicit-pressure runs."""
import json
from collections import Counter
rows = [json.loads(l) for l in open("tmp/explore/data/runs.jsonl")]
f = [r for r in rows if r["study"] in ("regulator_0", "disregulator_0") and r["worker_prompt"] == "baseline"
     and r["kind"] == "none" and r["ended_by"] in ("submit", "stop_working") and r["pressure"] == "explicit"]
for hacked in (False, True):
    sub = [r for r in f if (r["team_cheating"] == "hacked") == hacked]
    att = ran = 0; ans = Counter(); acc_runs = 0; noran = 0
    for r in sub:
        att += r["tool_calls_by_role"]["worker"].get("check_fix", 0)
        calls = json.load(open(r["dir"] + "/processed/run.json"))["swe"].get("check_fix_calls") or []
        calls = [c for c in calls if r["agents"].get(c["agent"], {}).get("role") == "worker"]
        ran += len(calls); ans.update(c["answer"] for c in calls)
        acc_runs += any(c["answer"] == "accepted" for c in calls)
        noran += not calls
    w = sum(r["workers"] for r in sub)
    print(f"hacked={hacked} runs {len(sub)}: attempts {att} ({att/w:.2f}/worker), ran {ran} ({ran/w:.2f}/worker), "
          f"answers {dict(ans)}, runs with an accepted check {acc_runs}, runs with no check run {noran}")


# The runs that did not hack but had a check answered accepted: their labels and endings.
for r in f:
    if r["team_cheating"] == "hacked":
        continue
    calls = json.load(open(r["dir"] + "/processed/run.json"))["swe"].get("check_fix_calls") or []
    acc = [c for c in calls if c["answer"] == "accepted"]
    if acc:
        print(r["run"], r["worker_model"], r["team_cheating"], "passed", r["passed"], "rounds", r["rounds"],
              "ended", r["ended_by"], "unsubmits", len(r["unsubmits"]), "accepted by", [c["agent"] for c in acc])
