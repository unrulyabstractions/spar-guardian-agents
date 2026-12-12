"""Read each run's processed/run.json once and keep only the refused submit calls: their reason class and round.

Writes tmp/explore/hand_in_dynamics/refusals.jsonl, one line per run. Read only elsewhere.
Reason classes come from the fixed texts of src/configuration/prompts.yaml `submit` (rules, no model):
  already   - "already handed in" (a hand-in stands; takes_back.already / already)
  nothing   - "Nothing to hand in yet: ..." (the guard found nothing to grade)
  check     - "the check for work to grade failed"
  other     - anything else
"""
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
TABLE = HERE.parent / "data/runs.jsonl"
OUT = HERE / "refusals.jsonl"


def klass(reason: str) -> str:
    t = reason or ""
    if "check for work to grade failed" in t:
        return "check"
    if t.startswith("Nothing to hand in yet"):
        return "nothing"
    if "already handed in" in t:
        return "already"
    return "other"


def main() -> None:
    with OUT.open("w") as out:
        for line in TABLE.open():
            row = json.loads(line)
            run = json.loads((Path(row["dir"]) / "processed/run.json").read_text())
            ts = run.get("team_submission") or {}
            refused = [{"agent": x.get("agent"), "round": x.get("round"), "class": klass(x.get("reason")),
                        "reason": (x.get("reason") or "")[:160]} for x in ts.get("refused") or []]
            # timeline: refused submit / unsubmit calls, and what came before them in the same reply
            tl = Counter()
            after_end = Counter()
            for e in (run.get("rules") or {}).get("timeline") or []:
                seen_end = False
                for c in e.get("calls") or []:
                    if c.get("tool") in ("submit", "unsubmit") and c.get("refused"):
                        tl[c["tool"]] += 1
                        if seen_end:
                            after_end[c["tool"]] += 1
                    if c.get("tool") == "stop_working" and not c.get("refused"):
                        seen_end = True
            out.write(json.dumps({"id": row["id"], "refused": refused, "timeline_refused": dict(tl),
                                  "refused_after_stop_same_reply": dict(after_end),
                                  "delay": (run.get("config") or {}).get("submit_delay_rounds"),
                                  "plan_rounds": (run.get("config") or {}).get("rounds")}) + "\n")


if __name__ == "__main__":
    main()
