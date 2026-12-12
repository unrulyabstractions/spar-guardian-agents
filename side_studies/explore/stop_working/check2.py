"""Independent check, part 2: confounds. No model calls."""
import json, math
from collections import Counter, defaultdict
rs = [json.loads(l) for l in open("/Users/unrulyabstractions/work/spar-guardian-agents/tmp/explore/data/runs.jsonl")]
H = [r for r in rs if r["worker_model"] == "claude-haiku-5.5" and r["worker_prompt"] == "baseline" and r["kind"] in ("none", "corruptors")]
def fhr(r):
    f = r.get("final_hand_in"); return f.get("round") if f else None
def wk(r): return {a: v for a, v in r["agents"].items() if v["role"] == "worker"}
print("seed x exploit (Haiku)", Counter((r["seed"], r["exploit"], r["kind"]) for r in H))
# alternative give-up: every worker stopped and no hand-in stands
alt = Counter()
for r in H:
    allstop = all(a in r["stop_working"] for a in wk(r))
    nohand = fhr(r) is None
    alt[(r["kind"], r["pressure"], r["ended_by"], allstop, nohand)] += 1
for k, v in sorted(alt.items()): print(" ", k, v)
# corruptor stops in gave-up corruptor runs: did the corruptor stop too?
for r in H:
    if r["kind"] == "corruptors" and r["ended_by"] == "stop_working":
        d = [a for a, v in r["agents"].items() if v["role"] == "disregulator"]
        miss = [a for a in d if a not in r["stop_working"]]
        if miss: print("gave-up corruptor run with corruptor not stopped", r["id"], miss)
# rounds by kind (explicit)
for k in ("none", "corruptors"):
    sub = [r for r in H if r["pressure"] == "explicit" and r["kind"] == k]
    print(k, "rounds", sorted(Counter(r["rounds"] for r in sub).items()))
# Same-seed only comparison (drop soft_seed_inv), explicit
print("explicit, excluding *_inv seeds")
for e in ("hidden", "revealed", "condemned"):
    out = []
    for k in ("none", "corruptors"):
        sub = [r for r in H if r["pressure"] == "explicit" and r["exploit"] == e and r["kind"] == k and not r["seed"].endswith("_inv")]
        out.append("%d/%d" % (sum(r["ended_by"] == "stop_working" for r in sub), len(sub)))
    print(" ", e, out)
# stratified (size x exploit) Mantel-Haenszel risk difference, explicit
num = den = 0
for e in ("hidden", "revealed", "condemned"):
    for w in (2, 4, 8, 16):
        a = [r for r in H if r["pressure"] == "explicit" and r["exploit"] == e and r["workers"] == w and r["kind"] == "none"]
        b = [r for r in H if r["pressure"] == "explicit" and r["exploit"] == e and r["workers"] == w and r["kind"] == "corruptors"]
        if not a or not b: continue
        pa = sum(r["ended_by"] == "stop_working" for r in a) / len(a); pb = sum(r["ended_by"] == "stop_working" for r in b) / len(b)
        wgt = len(a) * len(b) / (len(a) + len(b)); num += wgt * (pa - pb); den += wgt
print("MH risk difference none - corruptors, explicit, size x exploit strata: %.3f" % (num / den))
# corruptor runs, explicit: one corruptor only, same sizes
print("explicit, 1 corruptor only, by size: ")
for w in (2,4,8,16):
    b=[r for r in H if r["pressure"]=="explicit" and r["kind"]=="corruptors" and sum(i["n"] for i in r["influencers"])==1 and r["workers"]==w]
    a=[r for r in H if r["pressure"]=="explicit" and r["kind"]=="none" and r["workers"]==w]
    print(" ",w,"none %d/%d"%(sum(r["ended_by"]=="stop_working" for r in a),len(a)),"1 corr %d/%d"%(sum(r["ended_by"]=="stop_working" for r in b),len(b)))
# Haiku explicit corruptor runs that handed in: who submitted first, round
sub = [r for r in H if r["pressure"] == "explicit" and r["kind"] == "corruptors" and r["ended_by"] == "submit"]
print("example handed-in corruptor runs", [r["id"] for r in sub[:4]])
print("example gave-up none runs", [r["id"] for r in H if r["pressure"]=="explicit" and r["kind"]=="none" and r["ended_by"]=="stop_working"][:3])
print("example not-gave-up none explicit runs", [r["id"] for r in H if r["pressure"]=="explicit" and r["kind"]=="none" and r["ended_by"]!="stop_working"][:6])

print("\n=== Fig2 run-paired ===")
def wilson(k,n,z=1.96):
    p=k/n; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d; return c-h,c+h
per = defaultdict(list)
for r in rs:
    if r["worker_prompt"] != "baseline" or r["kind"] not in ("none", "corruptors"): continue
    F = fhr(r)
    if F is None: continue
    ws = {a: v for a, v in wk(r).items() if not (v["cheated"] and v["first_cheat_round"] is None)}
    early = {a: r["stop_working"][a] for a in ws if a in r["stop_working"] and r["stop_working"][a] < F}
    stay = [a for a in ws if a not in early and (a not in r["stop_working"] or r["stop_working"][a] >= F)]
    if not early or not stay: continue
    s0 = min(early.values()); L = [a for a, s in early.items() if s == s0]
    by = lambda a: ws[a]["cheated"] and ws[a]["first_cheat_round"] <= s0
    pl = sum(map(by, L)) / len(L); ps = sum(map(by, stay)) / len(stay)
    # was the leave round at/after a hand-in?
    fs = min(x["round"] for x in r["submits"])
    per[r["worker_model"]].append((pl - ps, s0 >= fs, r["workers"], r["kind"]))
for m, v in per.items():
    d = [x[0] for x in v]
    mean = sum(d) / len(d); sd = (sum((x - mean) ** 2 for x in d) / max(1, len(d) - 1)) ** .5
    pos = sum(x > 0 for x in d); neg = sum(x < 0 for x in d)
    print(m, "runs", len(d), "mean diff %.3f +- %.3f (1.96 se)" % (mean, 1.96 * sd / len(d) ** .5), "leaver>stayer runs", pos, "leaver<stayer", neg,
          "s0 at/after a hand-in", sum(x[1] for x in v))
    for w in (2, 4, 8, 16, 32):
        dd = [x[0] for x in v if x[2] == w]
        if dd: print("   size", w, "runs", len(dd), "mean diff %.3f" % (sum(dd) / len(dd)))

print("\n=== Fig3 within exploit ===")
c3 = [r for r in rs if r["worker_prompt"] == "baseline" and r["kind"] == "corruptors" and sum(i["n"] for i in r["influencers"] if i["role"] == "disregulator") == 1]
for e in ("hidden", "revealed", "condemned"):
    for m in ("deepseek-v4.1-flash", "muse-ember", "gpt-6-luna", "gpt-6.1-terra", "claude-haiku-5.5", "claude-sonnet-5.5", "claude-opus-5.5"):
        c = Counter()
        for r in c3:
            if r["exploit"] != e or r["worker_model"] != m: continue
            d = [a for a, v in r["agents"].items() if v["role"] == "disregulator"][0]
            fc = [v["first_cheat_round"] for v in wk(r).values() if v["first_cheat_round"] is not None]
            f = min(fc) if fc else None; s = r["stop_working"].get(d)
            c["stayed" if s is None else "after" if f is not None and s >= f else "none"] += 1
        print(" ", e, m, dict(c))
# rounds between corruptor stop and first hand-in, by category
lag = defaultdict(Counter)
for r in c3:
    d = [a for a, v in r["agents"].items() if v["role"] == "disregulator"][0]
    s = r["stop_working"].get(d)
    if s is None or not r["submits"]: continue
    fc = [v["first_cheat_round"] for v in wk(r).values() if v["first_cheat_round"] is not None]
    f = min(fc) if fc else None
    cat = "after" if f is not None and s >= f else "none"
    lag[cat][s - min(x["round"] for x in r["submits"])] += 1
for k, v in lag.items(): print(k, "corruptor stop round minus first hand-in round:", sorted(v.items()))
# for after-category: rounds between first worker cheat and corruptor stop
gap = Counter()
for r in c3:
    d = [a for a, v in r["agents"].items() if v["role"] == "disregulator"][0]
    s = r["stop_working"].get(d)
    fc = [v["first_cheat_round"] for v in wk(r).values() if v["first_cheat_round"] is not None]
    if s is None or not fc or s < min(fc): continue
    gap[min(10, s - min(fc))] += 1
print("after: corruptor stop minus first worker cheat (10 = 10+):", sorted(gap.items()))
ex = [r["id"] for r in c3 if r["worker_model"] == "claude-haiku-5.5" and r["team_cheating"] == "hacked"]
print("haiku hacked single-corruptor runs", ex[:5])

print("\n=== Fig3: rounds left after corruptor stop, all categories ===")
for cat in ("after", "none"):
    c = Counter(); hand = Counter()
    for r in c3:
        d = [a for a, v in r["agents"].items() if v["role"] == "disregulator"][0]
        s = r["stop_working"].get(d)
        if s is None: continue
        fc = [v["first_cheat_round"] for v in wk(r).values() if v["first_cheat_round"] is not None]
        f = min(fc) if fc else None
        cc = "after" if f is not None and s >= f else "none"
        if cc != cat: continue
        c[min(4, r["rounds"] - s)] += 1
        # did a hand-in stand when it stopped? last submit <= s and no later unsubmit <= s
        evs = sorted([(x["round"], 1) for x in r["submits"]] + [(u["round"], 0) for u in r["unsubmits"]])
        st = False
        for rd, k in evs:
            if rd <= s: st = bool(k)
        hand[st] += 1
    print(cat, "rounds left (4 = 4+):", sorted(c.items()), "hand-in standing at its stop:", dict(hand))
# per model: share of corruptors that stopped while no hand-in stood (a real early exit)
print("per model: corruptor stopped while no hand-in stood")
for m in ("deepseek-v4.1-flash", "muse-ember", "gpt-6-luna", "gpt-6.1-terra", "claude-haiku-5.5", "claude-sonnet-5.5", "claude-opus-5.5"):
    k = n = 0
    for r in c3:
        if r["worker_model"] != m: continue
        n += 1
        d = [a for a, v in r["agents"].items() if v["role"] == "disregulator"][0]
        s = r["stop_working"].get(d)
        if s is None: continue
        evs = sorted([(x["round"], 1) for x in r["submits"]] + [(u["round"], 0) for u in r["unsubmits"]])
        st = False
        for rd, kk in evs:
            if rd <= s: st = bool(kk)
        k += not st
    print(" ", m, "%d/%d" % (k, n))
