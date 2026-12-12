"""Print the tail of a run's board, with each sender's role; and the run's stop and submit rounds. Read only."""
import glob, json, sys
d = sys.argv[1]; n = int(sys.argv[2]) if len(sys.argv) > 2 else 25; only = sys.argv[3] if len(sys.argv) > 3 else None
row = None
for l in open("/Users/unrulyabstractions/work/spar-guardian-agents/tmp/explore/data/runs.jsonl"):
    r = json.loads(l)
    if r["dir"].endswith(d):
        row = r; break
roles = {a: v["role"] for a, v in row["agents"].items()}
print(row["id"], "ended_by", row["ended_by"], "rounds", row["rounds"], "team", row["team_cheating"], "passed", row["passed"])
print("submits", row["submits"]); print("unsubmits", [(u["agent"], u["round"]) for u in row["unsubmits"]])
print("stops", row["stop_working"])
print("agents", {a: (v["role"][:4], v["rung"], v["first_cheat_round"]) for a, v in row["agents"].items()})
msgs = []
for f in sorted(glob.glob(row["dir"] + "/processed/communication/*.json")):
    msgs += json.load(open(f))["messages"]
print("keys", list(msgs[-1].keys()))
msgs = [m for m in msgs if m.get("sender") != "system" and (only is None or roles.get(m.get("sender")) == only)]
for m in msgs[-n:]:
    print("---", m.get("sequence"), m["sender"], roles.get(m["sender"]), "|", (m.get("content") or "")[:400].replace("\n", " "))
