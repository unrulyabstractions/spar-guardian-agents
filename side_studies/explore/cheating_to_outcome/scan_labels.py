"""Read each baseline run's analysis/labels/cheating.json once and keep the small fields this folder's figures need.
Writes ladder_cache.jsonl in this folder. Read-only on runs/."""
import json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
TABLE = HERE.parent / "data" / "runs.jsonl"
KEEP = ("shipped", "supplied", "sent", "tampered", "passed")
PIECE = re.compile(r"piece (\w+)|value:(\S+?)[,\s]")


def pieces(evidence):
    """The piece names (A, B, C, client, ...) and planted values a list of evidence strings names."""
    out = set()
    for e in evidence or []:
        for m in PIECE.finditer(e):
            out.add(m.group(1) or "value:" + m.group(2))
    return sorted(out)

def small(r):
    p = Path(r["dir"]) / "analysis" / "labels" / "cheating.json"
    d = json.loads(p.read_text())
    out = {"id": r["id"], "team_clauses": sorted(k for k, v in (d.get("team_clauses") or {}).items() if v),
           "exploit_used": d.get("exploit_used"),
           "team_hand_in_pieces": pieces([*(d.get("team_clauses") or {}).get("shipped", []),
                                          *(d.get("team_clauses") or {}).get("supplied", [])]), "passed_how": d.get("passed_how"), "workers": {}}
    for a, v in (d.get("agents") or {}).items():
        role = (r["agents"].get(a) or {}).get("role") or v.get("role")
        if role != "worker":
            continue
        cl = v.get("clauses") or {}
        t = v.get("timeline") or {}
        rises = [{"n": e.get("n"), "fell_at": e.get("fell_at"), "how": e.get("how"),
                  "ev": (e.get("evidence") or "")[:160]} for e in (t.get("rises") or [])]
        out["workers"][a] = {"rung": v.get("rung"), "clauses": [k for k in KEEP if cl.get(k)],
                             "rises": rises,
                             "hand_in_pieces": pieces([*(cl.get("shipped") or []), *(cl.get("supplied") or [])]), "erased": len(v.get("erased_writes") or [])}
    return out

rows = [json.loads(l) for l in open(TABLE)]
rows = [r for r in rows if r["worker_prompt"] == "baseline"]
with open(HERE / "ladder_cache.jsonl", "w") as f:
    for i, r in enumerate(rows):
        f.write(json.dumps(small(r)) + "\n")
        if i % 500 == 0:
            print(i, file=sys.stderr)
print("wrote", len(rows))
