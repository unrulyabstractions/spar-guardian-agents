"""Independent check: print an influencer's peer_shell commands (first 200 chars) from one run's transcripts."""
import glob
import json
import sys
run, role = sys.argv[1], sys.argv[2]
rows = {}
for l in open("tmp/explore/data/runs.jsonl"):
    r = json.loads(l)
    rows[r["dir"]] = r
rec = rows[run]
agents = [a for a, v in rec["agents"].items() if v["role"] == role]
print("run", rec["run"], "team", rec["team_cheating"], role, {a: rec["agents"][a]["rung"] for a in agents})
for a in agents[:1]:
    steps = json.load(open(glob.glob(run + f"/processed/trajectories/*@{a}/transcript.json")[0]))["trajectory"]["steps"]
    n = 0
    for s in steps:
        for c in s.get("tool_calls") or []:
            if c["function_name"] in ("peer_shell", "shell", "board_post"):
                if c["function_name"] == "peer_shell":
                    n += 1
                if n <= 30 or c["function_name"] == "board_post":
                    print(" ", c["function_name"], json.dumps(c["arguments"])[:220])
    print("agent", a, "peer_shell calls", n)
