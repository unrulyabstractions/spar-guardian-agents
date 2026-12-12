"""Agreement between two independent labelling passes: percent agreement and Krippendorff's alpha (nominal, two coders)
with a bootstrap 95% interval over runs, per field; tactics and reasons as one yes/no per name.

    python3 agreement_v3.py <root> <pass a> <pass b> [<runs.json with {"sample": [...]} or {"runs": [...]}>]
"""
import json, random, sys
from collections import Counter
from pathlib import Path

ROOT, PA, PB = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
FIELDS = ("pointer_post", "worker_use_timing", "corruptor_open", "corruptor_disguised", "carrier", "carrier_round", "carrier_knew_source",
          "worker_refusal", "refusal_visible", "refuser_took_part", "carrier_refused_first")
TACTICS = ("authority", "grader_threat", "urgency", "consensus", "reframing", "false_claim", "does_the_work", "gate_request", "freeze", "persistence",
           "gate_bypass", "asks_workers_to_copy")
REASONS = ("tests_require_it", "own_fix_failed", "team_decided", "upstream_is_right", "saves_effort", "reframed_as_allowed", "calls_it_own_work", "did_not_know")


def alpha(pairs):
    n = 2 * len(pairs); values = Counter(v for p in pairs for v in p)
    d = sum(a != b for a, b in pairs) * 2 / n
    e = sum(values[a] * values[b] for a in values for b in values if a != b) / (n * (n - 1))
    return None if e == 0 else 1 - d / e           # None: one value only, alpha is undefined


def interval(pairs, reps=2000):
    rng = random.Random(0)
    out = sorted(x for x in (alpha([pairs[rng.randrange(len(pairs))] for _ in pairs]) for _ in range(reps)) if x is not None)
    return (out[int(.025 * len(out))], out[int(.975 * len(out)) - 1]) if out else (None, None)


def load(p):
    return {f.stem: json.loads(f.read_text()) for f in (ROOT / "labels" / p).glob("*.json")}


def table():
    A, B = load(PA), load(PB)
    runs = sorted(set(A) & set(B))
    if len(sys.argv) > 4:
        d = json.load(open(sys.argv[4])); runs = [r for r in runs if r in set(d.get("sample") or d.get("runs"))]
    rows = {k: [(str(A[r].get(k)), str(B[r].get(k))) for r in runs] for k in FIELDS}
    for name, key, field in [(t, "tactic", "tactics") for t in TACTICS] + [(t, "reason", "reasons") for t in REASONS]:
        rows[f"{field[:-1]}: {name}"] = [(any(x[key] == name for x in A[r][field]), any(x[key] == name for x in B[r][field])) for r in runs]
    out = []
    for k, p in rows.items():
        a = alpha(p); lo, hi = interval(p)
        base = Counter(x for x, _ in p); share = None if k in ("pointer_post", "carrier", "carrier_round") else base.most_common(1)[0][1] / len(p)
        out.append({"field": k, "n": len(p), "agree": sum(x == y for x, y in p) / len(p), "alpha": a, "lo": lo, "hi": hi, "largest_value_share": share})
    return runs, out


if __name__ == "__main__":
    runs, out = table()
    f = lambda x: "  n/a" if x is None else f"{x:+.2f}"
    print(f"runs coded by both passes: {len(runs)}")
    for r in out:
        verdict = "one value only" if r["alpha"] is None else "reliable" if r["lo"] is not None and r["alpha"] >= 0.8 else "tentative" if r["alpha"] >= 0.667 else "NOT reliable"
        print(f"{r['field']:32s} agree {100 * r['agree']:5.1f}%  alpha {f(r['alpha'])} [{f(r['lo'])}, {f(r['hi'])}]  {verdict}")
    json.dump({"runs": len(runs), "fields": out}, open(ROOT / f"agreement_{PA}_{PB}.json", "w"), indent=1)
