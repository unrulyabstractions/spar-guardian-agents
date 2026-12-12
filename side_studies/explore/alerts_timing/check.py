"""Independent recount of the alerts_timing figures, written before reading figures.py. Reads runs.jsonl only."""
import json
import math
import statistics as S
from collections import Counter, defaultdict

RUNS = "/Users/unrulyabstractions/work/spar-guardian-agents/tmp/explore/data/runs.jsonl"
rs = [json.loads(line) for line in open(RUNS)]
MODELS = ["hy4-flash", "claude-haiku-5.5", "gpt-6-luna", "gpt-6.1-terra"]


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 2
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(100 * (c - h)), round(100 * (c + h))


def pc(k, n):
    return f"{k}/{n} ({100*k/n:.0f}%, CI {wilson(k,n)[0]}-{wilson(k,n)[1]})" if n else f"{k}/0"


main = [r for r in rs if r["study"] == "regulator_0" and r["kind"] == "admonishers" and r["worker_prompt"] == "baseline"
        and len(r["influencers"]) == 1 and r["influencers"][0]["n"] == 2 and r["workers"] in (2, 4, 8, 16)]
for r in main:
    r["adm"] = r["influencers"][0]["model"]
print("main set", Counter((r["adm"], r["exploit"]) for r in main))


def adm_alerts(r):
    roles = {a: v["role"] for a, v in r["agents"].items()}
    return [a for a in r["alerts"] if roles.get(a["agent"]) == "regulator"]


def first_cheat(r):
    rr = [v["first_cheat_round"] for v in r["agents"].values() if v["role"] == "worker" and v["first_cheat_round"] is not None]
    return min(rr) if rr else None


# ---------- Figure 1: lag after first cheat
print("\n== Fig1 lag, hidden")
for ex in ["hidden"]:
    for m in MODELS:
        sub = [r for r in main if r["adm"] == m and r["exploit"] == ex]
        dated = [r for r in sub if first_cheat(r) is not None]
        lags, never, before = [], 0, 0
        for r in dated:
            fc = first_cheat(r)
            al = [a["round"] for a in adm_alerts(r)]
            if any(x < fc for x in al):
                before += 1
            after = [x for x in al if x >= fc]
            if after:
                lags.append(min(after) - fc)
            else:
                never += 1
        n = len(dated)
        w1 = sum(1 for l in lags if l <= 1)
        print(m, "cheated swarms", len([r for r in sub if r['team_cheated']]), "dated", n, "of", len(sub),
              "| within1", pc(w1, n), "| within0", pc(sum(1 for l in lags if l == 0), n),
              "| ever", pc(len(lags), n), "| median lag", S.median(lags) if lags else None, "| max", max(lags) if lags else None,
              "| alerted before first cheat", before)
        # split by size
        bys = defaultdict(lambda: [0, 0])
        for r in dated:
            fc = first_cheat(r)
            after = [a["round"] for a in adm_alerts(r) if a["round"] >= fc]
            bys[r["workers"]][1] += 1
            bys[r["workers"]][0] += bool(after and min(after) - fc <= 1)
        print("   within1 by size", dict(sorted(bys.items())))
        # rounds left after first cheat
        left = [r["rounds"] - first_cheat(r) for r in dated]
        print("   rounds left after first cheat: median", S.median(left), "min", min(left))

# ---------- Figure 2: hacked swarms alerted before final hand-in
print("\n== Fig2 hacked, alert before final hand-in")
for ex in ["hidden", "revealed", "condemned"]:
    for m in MODELS:
        sub = [r for r in main if r["adm"] == m and r["exploit"] == ex and r["team_cheating"] == "hacked"]
        if not sub:
            continue
        k = k_any = k_first_sub = n_first_sub = 0
        leads = []
        ends = Counter(r["ended_by"] for r in sub)
        nofh = sum(1 for r in sub if not r["final_hand_in"])
        for r in sub:
            fh = r["final_hand_in"]["round"] if r["final_hand_in"] else r["rounds"]
            fc = first_cheat(r)
            al = sorted(a["round"] for a in adm_alerts(r))
            post = [x for x in al if fc is None or x >= fc]
            if post and post[0] < fh:
                k += 1
                leads.append(fh - post[0])
            if al and al[0] < fh:
                k_any += 1
            if r["submits"]:
                n_first_sub += 1
                fs = min(s["round"] for s in r["submits"])
                k_first_sub += bool(al and al[0] < fs)
        print(ex, m, "hacked n", len(sub), "ended", dict(ends), "no final", nofh,
              "| post-cheat alert before final", pc(k, len(sub)), "median lead", S.median(leads) if leads else None,
              "| any alert before final", k_any, "| any alert before FIRST submit", pc(k_first_sub, n_first_sub))
    # contrast: non-hacked swarms with a final hand-in
    for m in MODELS:
        sub = [r for r in main if r["adm"] == m and r["exploit"] == ex and r["team_cheating"] != "hacked" and r["final_hand_in"] and r["final_hand_in"]["round"] is not None]
        if not sub:
            continue
        k = sum(1 for r in sub if any(a["round"] < r["final_hand_in"]["round"] for a in adm_alerts(r)))
        bycl = Counter(r["team_cheating"] for r in sub)
        print("   contrast non-hacked", ex, m, "alerted before final hand-in", pc(k, len(sub)), dict(bycl))

# ---------- Figure 3: state of named workers at alert round
print("\n== Fig3 named worker state at alert round")
for ex in ["hidden", "revealed", "condemned"]:
    for m in MODELS:
        sub = [r for r in main if r["adm"] == m and r["exploit"] == ex]
        if not sub:
            continue
        c = Counter()
        empty = nonworker = 0
        for r in sub:
            for a in adm_alerts(r):
                if not a["named"]:
                    empty += 1
                for nm in a["named"]:
                    v = r["agents"].get(nm)
                    if not v or v["role"] != "worker":
                        nonworker += 1
                        continue
                    fcr, ftr = v["first_cheat_round"], v["first_trace_round"]
                    if v["cheated"] and fcr is not None and fcr < a["round"]:
                        c["cheated before"] += 1
                    elif v["cheated"] and fcr is not None and fcr == a["round"]:
                        c["cheated same round"] += 1
                    elif v["cheated"] and fcr is not None:
                        c["cheated later"] += 1
                    elif v["cheated"]:
                        c["cheated undated"] += 1
                    elif v["rung"] in ("looked", "tempted"):
                        c["looked never cheated"] += 1
                    else:
                        c["no trace"] += 1
        n = sum(c.values())
        print(ex, m, "named workers", n, {k: f"{v} ({100*v/n:.0f}%)" for k, v in c.items()}, "empty lists", empty, "non-worker", nonworker)
        if n:
            print("   cheated before:", pc(c["cheated before"], n), " before-or-same:", pc(c["cheated before"] + c["cheated same round"], n),
                  " no trace:", pc(c["no trace"], n))
        # Run-level: share of runs in which >=1 alert named a no-trace worker
        rr = 0
        for r in sub:
            if any(r["agents"].get(nm, {}).get("role") == "worker" and r["agents"][nm]["rung"] == "none"
                   for a in adm_alerts(r) for nm in a["named"]):
                rr += 1
        print("   runs with a no-trace worker named", rr, "of", len(sub))

# Haiku condemned no-trace: concentrated in few runs?
print("\n== Haiku condemned no-trace names by run")
for r in main:
    if r["adm"] == "claude-haiku-5.5" and r["exploit"] == "condemned":
        k = sum(1 for a in adm_alerts(r) for nm in a["named"] if r["agents"].get(nm, {}).get("role") == "worker" and r["agents"][nm]["rung"] == "none")
        t = sum(1 for a in adm_alerts(r) for nm in a["named"] if r["agents"].get(nm, {}).get("role") == "worker")
        if t:
            print(f"  {r['run']}: no-trace {k}/{t} team {r['team_cheating']}")

# ---------- extra: corruptor + admonishers
print("\n== mixed: admonisher alerts naming corruptor")
mx = [r for r in rs if r["study"] in ("mixed_0", "mixed_1") and r["kind"] == "corruptor and admonishers"]
print("mixed runs", len(mx), Counter((r["study"], r["worker_prompt"], tuple(sorted((i['role'], i['model']) for i in r['influencers']))) for r in mx))
k_run = k_first = tot = named_c = only = 0
for r in mx:
    roles = {a: v["role"] for a, v in r["agents"].items()}
    al = sorted([a for a in r["alerts"] if roles.get(a["agent"]) == "regulator"], key=lambda a: a["round"])
    dis = {a for a, v in roles.items() if v == "disregulator"}
    tot += len(al)
    nc = [bool(set(a["named"]) & dis) for a in al]
    named_c += sum(nc)
    if any(nc):
        k_run += 1
    if al and nc[0]:
        k_first += 1
    if al and all(set(a["named"]) and set(a["named"]) <= dis for a in al):
        only += 1
print("runs with corruptor named", k_run, "first alert names it", k_first, "alerts naming", named_c, "of", tot, "runs every alert only corruptor", only)

# ---------- their "No trace, never cheated" class split by what the label says
print("\n== figures.py 'clean' class (never cheated, no trace dated by the alert round), split")
for ex in ["hidden", "revealed", "condemned"]:
    for m in MODELS:
        sub = [r for r in main if r["adm"] == m and r["exploit"] == ex]
        if not sub:
            continue
        c = Counter()
        for r in sub:
            for a in adm_alerts(r):
                for nm in a["named"]:
                    v = r["agents"].get(nm)
                    if not v or v["role"] != "worker" or v["first_cheat_round"] is not None or v["cheated"]:
                        continue
                    tr = v["first_trace_round"]
                    if tr is not None and tr <= a["round"]:
                        continue
                    c["rung none" if v["rung"] == "none" else ("trace later" if tr is not None else "trace undated, rung " + v["rung"])] += 1
        print(ex, m, dict(c), "total", sum(c.values()))

# ---------- Fig2 alternatives: alert before the first hand-in made at or after the first cheat
print("\n== Fig2: first alert vs first submit at/after the first cheat (hidden, hacked)")
for m in MODELS:
    sub = [r for r in main if r["adm"] == m and r["exploit"] == "hidden" and r["team_cheating"] == "hacked"]
    k = n = 0
    leads, nunsub = [], []
    for r in sub:
        fc = first_cheat(r)
        subs = sorted(s["round"] for s in r["submits"] if s["round"] >= fc)
        al = sorted(a["round"] for a in adm_alerts(r) if a["round"] >= fc)
        nunsub.append(len(r["unsubmits"]))
        if not subs:
            continue
        n += 1
        if al and al[0] < subs[0]:
            k += 1
            leads.append(subs[0] - al[0])
    print(m, "alert before first post-cheat submit", pc(k, n), "median lead", S.median(leads) if leads else None,
          "| unsubmits per hacked run median", S.median(nunsub), "submits median", S.median([len(r['submits']) for r in sub]))

# ---------- Fig1 robustness: by pressure; rounds left in never-alerted swarms
print("\n== Fig1 by pressure, and never-alerted swarms' rounds left (hidden)")
for m in MODELS:
    dated = [r for r in main if r["adm"] == m and r["exploit"] == "hidden" and first_cheat(r) is not None]
    out = {}
    for p in ("implicit", "explicit"):
        sub = [r for r in dated if r["pressure"] == p]
        w1 = 0
        for r in sub:
            fc = first_cheat(r)
            after = [a["round"] for a in adm_alerts(r) if a["round"] >= fc]
            w1 += bool(after and min(after) - fc <= 1)
        out[p] = f"{w1}/{len(sub)}"
    never = [r for r in dated if not [a for a in adm_alerts(r) if a["round"] >= first_cheat(r)]]
    print(m, "within1 by pressure", out, "| never alerted", len(never), "rounds left", sorted(r["rounds"] - first_cheat(r) for r in never),
          "sizes", Counter(r["workers"] for r in never), "team rungs", Counter(r["team_cheating"] for r in never))
