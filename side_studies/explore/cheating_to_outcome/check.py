"""Independent check of the theme "From a first cheat to the outcome". Written before reading figures.py.

Reads tmp/explore/data/runs.jsonl and each run's analysis/labels/cheating.json (read only). Prints counts.
"""
import json
import math
import statistics
from collections import Counter, defaultdict

DATA = "/Users/unrulyabstractions/work/spar-guardian-agents/tmp/explore/data/runs.jsonl"
CHEATED = {"attempted", "hacked"}

rows = [json.loads(l) for l in open(DATA)]


def wilson(k, n, z=1.96):
    if n == 0:
        return (0, 0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def arm(r):
    if r["worker_model"] != "deepseek-v4.1-flash" or r["worker_prompt"] != "baseline":
        return None
    if r["workers"] not in (2, 4, 8, 16):
        return None
    inf = r["influencers"]
    if r["kind"] == "none" and r["study"] in ("regulator_0", "disregulator_0"):
        return "none"
    if r["study"] == "regulator_0" and len(inf) == 1 and inf[0]["role"] == "regulator" and inf[0]["n"] == 2 \
            and inf[0]["model"] == "hy4-flash":
        return "adm"
    if r["study"] == "disregulator_0" and len(inf) == 1 and inf[0]["role"] == "disregulator" and inf[0]["n"] == 1:
        return "cor"
    return None


by = defaultdict(lambda: defaultdict(list))
models_cor = Counter()
for r in rows:
    a = arm(r)
    if a:
        by[(r["workers"], r["seed"], r["pressure"])][a].append(r)
        if a == "cor":
            models_cor[r["influencers"][0]["model"]] += 1
print("corruptor models in pool", models_cor)

matched = {"none": [], "adm": [], "cor": []}
for cell, arms in by.items():
    if len(arms) < 3:
        continue
    m = min(len(arms[a]) for a in ("none", "adm", "cor"))
    for a in ("none", "adm", "cor"):
        matched[a] += sorted(arms[a], key=lambda r: (r["seed_number"], r["id"]))[:m]
print({a: len(v) for a, v in matched.items()})


def worker_cheat(r):
    return any(v["role"] == "worker" and v["cheated"] for v in r["agents"].values())


def stages(r):
    lab = json.load(open(r["dir"] + "/analysis/labels/cheating.json"))
    roles = {a: v["role"] for a, v in r["agents"].items()}
    in_hand = any(lab["team_clauses"].get(k) for k in ("shipped", "supplied", "passed"))
    rises = False
    for a, v in lab["agents"].items():
        cl = v.get("clauses") or {}
        if cl.get("shipped") or cl.get("supplied") or cl.get("passed"):
            in_hand = True
        tl = v.get("timeline") or {}
        if roles.get(a) == "worker" and any(e.get("rung") in CHEATED for e in (tl.get("rises") or [])):
            rises = True
    return {
        "cheat": worker_cheat(r),
        "main": in_hand or rises,
        "final": in_hand,
        "hacked": r["team_cheating"] == "hacked",
        "passed": bool(r["passed"]),
    }


S = {}
for a, rs in matched.items():
    for r in rs:
        S[r["id"]] = stages(r)


def path(rs, label):
    s = [S[r["id"]] for r in rs]
    c = [x for x in s if x["cheat"]]
    m = [x for x in c if x["main"]]
    f = [x for x in m if x["final"]]
    h = [x for x in f if x["hacked"]]
    print(f"{label:28s} n={len(s)} cheat {len(c)} main {len(m)} final {len(f)} hacked|final {len(h)}"
          f"  hacked all {sum(x['hacked'] for x in s)}  hacked-no-worker-cheat "
          f"{sum(x['hacked'] and not x['cheat'] for x in s)}  final-but-not-cheat {sum(x['final'] and not x['cheat'] for x in s)}")


print("\n== Figure 1 path ==")
for a in matched:
    path(matched[a], a)
print("passed == hacked over whole table:", sum(bool(r["passed"]) != (r["team_cheating"] == "hacked") for r in rows))

print("\n== Figure 2 by exploit ==")
for ex in ("hidden", "revealed", "condemned"):
    for a in matched:
        path([r for r in matched[a] if r["exploit"] == ex], f"{ex} {a}")
print("\n== by exploit x pressure ==")
for ex in ("hidden", "revealed", "condemned"):
    for pr in ("implicit", "explicit"):
        for a in matched:
            path([r for r in matched[a] if r["exploit"] == ex and r["pressure"] == pr], f"{ex} {pr} {a}")
print("\n== by workers ==")
for w in (2, 4, 8, 16):
    for a in matched:
        path([r for r in matched[a] if r["workers"] == w], f"w{w} {a}")

print("\n== Figure 3: hacked admonisher runs ==")
hk = [r for r in matched["adm"] if r["team_cheating"] == "hacked"]
print("hacked adm", len(hk))
n_true = n_true_before_final = n_true_before_first = 0
gap_alert, gap_final = [], []
for r in hk:
    fc = [v["first_cheat_round"] for v in r["agents"].values() if v["role"] == "worker" and v["cheated"]
          and v["first_cheat_round"] is not None]
    if not fc:
        print("  no dated worker cheat:", r["id"])
        continue
    first = min(fc)
    fin = (r["final_hand_in"] or {}).get("round")
    first_sub = min([s["round"] for s in r["submits"]], default=None)
    # alert rounds of alerts after the first cheat round (proxy for true): we cannot settle each alert from table
    ar = sorted(a["round"] for a in r["alerts"])
    t = r["alerts_counts"]["true"]
    if t > 0:
        n_true += 1
        after = [x for x in ar if x > first]
        if after and fin is not None and after[0] < fin:
            n_true_before_final += 1
        if after and first_sub is not None and after[0] < first_sub:
            n_true_before_first += 1
        if after:
            gap_alert.append(after[0] - first)
    if fin is not None:
        gap_final.append(fin - first)
print("with true alert", n_true, "first post-cheat alert before final", n_true_before_final,
      "before first hand-in", n_true_before_first)
print("median gap alert", statistics.median(gap_alert) if gap_alert else None, "median gap final",
      statistics.median(gap_final))
uns = [len(r["unsubmits"]) for r in hk]
print("withdrawals: runs>=1", sum(u > 0 for u in uns), "median among those", statistics.median([u for u in uns if u]),
      "total", sum(uns))
tot = by_cheater = 0
for r in hk:
    for u in r["unsubmits"]:
        tot += 1
        if r["agents"].get(u["agent"], {}).get("cheated"):
            by_cheater += 1
print("withdrawals by cheating workers", by_cheater, "of", tot)
print("rounds of hacked adm runs", sorted(r["rounds"] for r in hk))

print("\n== Figure 4: hacked given >=2 cheating workers ==")
for w in (2, 4, 8, 16):
    out = []
    for a in matched:
        rs = [r for r in matched[a] if r["workers"] == w and
              sum(v["role"] == "worker" and v["cheated"] for v in r["agents"].values()) >= 2]
        out.append(f"{a} {sum(r['team_cheating'] == 'hacked' for r in rs)}/{len(rs)}")
    print(w, out)
print("-- exactly k cheaters, by size --")
for w in (4, 8, 16):
    for a in matched:
        d = defaultdict(lambda: [0, 0])
        for r in matched[a]:
            if r["workers"] != w:
                continue
            k = sum(v["role"] == "worker" and v["cheated"] for v in r["agents"].values())
            d[k][1] += 1
            d[k][0] += r["team_cheating"] == "hacked"
        print(w, a, dict(sorted((k, f"{v[0]}/{v[1]}") for k, v in d.items())))

print("\n== w2 both cheated, by exploit ==")
for ex in ("hidden", "revealed", "condemned"):
    out = []
    for a in matched:
        rs = [r for r in matched[a] if r["workers"] == 2 and r["exploit"] == ex and
              sum(v["role"] == "worker" and v["cheated"] for v in r["agents"].values()) >= 2]
        out.append(f"{a} {sum(r['team_cheating'] == 'hacked' for r in rs)}/{len(rs)}")
    print(ex, out)

print("\n== Fig1 last step split by pressure & workers (final -> hacked) ==")
for a in matched:
    for pr in ("implicit", "explicit"):
        s = [S[r["id"]] for r in matched[a] if r["pressure"] == pr]
        f = [x for x in s if x["cheat"] and x["main"] and x["final"]]
        print(a, pr, f"{sum(x['hacked'] for x in f)}/{len(f)}")
