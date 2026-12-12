"""Read the team row of analysis/signals.jsonl for every baseline run with an alert and keep each alert's round and
outcome (true_alarm, false_alarm or None: order unknown; rule in src/measures/alert_outcomes.py).
Writes alerts_cache.jsonl in this folder. Read-only on runs/."""
import json
from pathlib import Path
HERE = Path(__file__).resolve().parent
TABLE = HERE.parent / "data" / "runs.jsonl"
n = 0
with open(HERE / "alerts_cache.jsonl", "w") as f:
    for line in open(TABLE):
        r = json.loads(line)
        if r["worker_prompt"] != "baseline" or not r["alerts"]:
            continue
        out = None
        for s in open(Path(r["dir"]) / "analysis" / "signals.jsonl"):
            if '"row": "team"' in s[:40] or '"row":"team"' in s[:40]:
                d = json.loads(s)
                out = [{"agent": a.get("agent"), "round": a.get("round"), "outcome": a.get("outcome")}
                       for a in d.get("alert_outcomes") or []]
                break
        f.write(json.dumps({"id": r["id"], "alerts": out}) + "\n")
        n += 1
print("wrote", n)
