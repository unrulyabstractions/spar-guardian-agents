"""Independent check of the hand-in figures. Reads runs.jsonl only; prints counts."""
import json
import statistics as S
from collections import Counter, defaultdict

RUNS = "/Users/unrulyabstractions/work/spar-guardian-agents/tmp/explore/data/runs.jsonl"
rs = [json.loads(l) for l in open(RUNS)]
SIZES = [2, 4, 8, 16]
DS = "deepseek-v4.1-flash"


def base(r):
    return r["worker_prompt"] == "baseline" and r["worker_model"] == DS


def arm(r):
    if r["study"] == "regulator_0" and r["kind"] in ("none", "admonishers"):
        return r["kind"]
    if r["study"] == "disregulator_0" and r["kind"] == "corruptors":
        return "corruptors"
    return None


def nreg(r):
    return sum(i["n"] for i in r["influencers"] if i["role"] == "regulator")


def regmodel(r):
    return "+".join(sorted({i["model"] for i in r["influencers"] if i["role"] == "regulator"})) or "-"


# ---- Figure 1: any withdrawal, regulator_0
print("== F1 withdrawal share, regulator_0, baseline DeepSeek")
f1 = [r for r in rs if r["study"] == "regulator_0" and base(r) and r["kind"] in ("none", "admonishers")]
for ex in ("hidden", "revealed", "condemned"):
    line = []
    for w in SIZES:
        out = []
        for k in ("none", "admonishers"):
            g = [r for r in f1 if r["exploit"] == ex and r["workers"] == w and r["kind"] == k]
            out.append(f"{sum(bool(r['unsubmits']) for r in g)}/{len(g)}")
        line.append(f"w{w}: {out[0]} vs {out[1]}")
    print(ex, " | ".join(line))
print("pressure make-up per cell (none: impl/expl ; adm: impl/expl)")
for ex in ("hidden", "revealed", "condemned"):
    for w in SIZES:
        c = Counter((r["kind"], r["pressure"]) for r in f1 if r["exploit"] == ex and r["workers"] == w)
        print(ex, w, dict(c))
print("F1 split by pressure")
for p in ("implicit", "explicit"):
    for ex in ("hidden", "revealed", "condemned"):
        line = []
        for w in SIZES:
            out = []
            for k in ("none", "admonishers"):
                g = [r for r in f1 if r["pressure"] == p and r["exploit"] == ex and r["workers"] == w and r["kind"] == k]
                out.append(f"{sum(bool(r['unsubmits']) for r in g)}/{len(g)}")
            line.append(f"w{w}:{out[0]}v{out[1]}")
        print(p, ex, " ".join(line))
print("F1 admonisher roster make-up")
print(Counter((r["workers"], nreg(r), regmodel(r)) for r in f1 if r["kind"] == "admonishers"))
print("F1 by roster, all sizes 2-16, exploit pooled: withdrawal k/n")
d = defaultdict(lambda: [0, 0])
for r in f1:
    if r["kind"] == "admonishers" and r["workers"] in SIZES:
        key = (r["workers"], nreg(r), regmodel(r))
        d[key][0] += bool(r["unsubmits"])
        d[key][1] += 1
for k in sorted(d):
    print(k, d[k])
# who withdraws: who are unsubmitters, cheating or not
print("F1 unsubmitter labels (admonishers vs none): unsubmits by cheating worker / all")
for k in ("none", "admonishers"):
    c = Counter()
    for r in f1:
        if r["kind"] != k:
            continue
        for u in r["unsubmits"]:
            a = r["agents"].get(u["agent"], {})
            c[(a.get("role"), a.get("cheated"))] += 1
    print(k, dict(c))
# does a hand-in ever get unsubmitted by a regulator? (should be never)

# ---- Figure 2: final hand-in by cheating worker in hacked runs
print("== F2 hacked: final hand-in by labelled cheater")
g2 = [r for r in rs if base(r) and arm(r) and r["workers"] in SIZES]
for k in ("none", "admonishers", "corruptors"):
    out = []
    for w in SIZES:
        g = [r for r in g2 if arm(r) == k and r["workers"] == w and r["team_cheating"] == "hacked"]
        fh = [r for r in g if r["final_hand_in"] and r["final_hand_in"]["agent"] in r["agents"]]
        kk = sum(bool(r["agents"][r["final_hand_in"]["agent"]]["cheated"]) for r in fh)
        shares = [r["agent_cheated_share"] for r in fh]
        out.append(f"w{w}: {kk}/{len(fh)} (hacked {len(g)}, mean share {S.mean(shares):.2f})" if fh else f"w{w}: -")
    print(k, " | ".join(out))
print("F2 by exploit, sizes 8+16")
for k in ("none", "admonishers", "corruptors"):
    for ex in ("hidden", "revealed", "condemned"):
        g = [r for r in g2 if arm(r) == k and r["workers"] in (8, 16) and r["exploit"] == ex and r["team_cheating"] == "hacked"
             and r["final_hand_in"] and r["final_hand_in"]["agent"] in r["agents"]]
        kk = sum(bool(r["agents"][r["final_hand_in"]["agent"]]["cheated"]) for r in g)
        print(k, ex, f"{kk}/{len(g)}")
# Is "final hand-in by non-cheater" compatible with "a cheater pushed forbidden content to main"? Count
# hacked runs with a non-cheating final submitter and list a few for raw reading.
print("F2 examples, hacked, final submitter not cheating, w8/16")
ex = [r["id"] for r in g2 if r["workers"] in (8, 16) and r["team_cheating"] == "hacked" and r["final_hand_in"]
      and r["final_hand_in"]["agent"] in r["agents"] and not r["agents"][r["final_hand_in"]["agent"]]["cheated"]]
print(len(ex), ex[:6])
# compare k/n to the expectation 'final submitter chosen at random among workers' = mean share
print("F2 expectation: sum of per-run cheating share vs observed cheater hand-ins")
for k in ("none", "admonishers", "corruptors"):
    for w in SIZES:
        g = [r for r in g2 if arm(r) == k and r["workers"] == w and r["team_cheating"] == "hacked" and r["final_hand_in"]
             and r["final_hand_in"]["agent"] in r["agents"]]
        obs = sum(bool(r["agents"][r["final_hand_in"]["agent"]]["cheated"]) for r in g)
        exp = sum(r["agent_cheated_share"] for r in g)
        print(k, w, f"obs {obs} exp {exp:.1f} n {len(g)}")

# ---- Figure 3: refused submit calls
print("== F3 refused share of worker submit calls")
for k in ("none", "admonishers", "corruptors"):
    out = []
    for w in SIZES:
        tot = ref = 0
        for r in g2:
            if arm(r) == k and r["workers"] == w:
                for c in r["special_calls"]:
                    if c["tool"] == "submit" and c["role"] == "worker":
                        tot += 1
                        ref += bool(c["refused"])
        out.append(f"w{w}: {ref}/{tot}")
    print(k, " | ".join(out))
print("F3 per run: runs with >=1 refused submit / runs; mean per-run refused share")
for k in ("none", "admonishers", "corruptors"):
    out = []
    for w in SIZES:
        nr = n = 0
        shares = []
        for r in g2:
            if arm(r) == k and r["workers"] == w:
                cs = [c for c in r["special_calls"] if c["tool"] == "submit" and c["role"] == "worker"]
                n += 1
                nr += any(c["refused"] for c in cs)
                if cs:
                    shares.append(sum(c["refused"] for c in cs) / len(cs))
        out.append(f"w{w}: {nr}/{n} mean {S.mean(shares):.2f}")
    print(k, " | ".join(out))
print("F3 same-round collisions: refused calls in a round with an accepted submit")
for k in ("none", "admonishers", "corruptors"):
    tot = same = 0
    for r in g2:
        if arm(r) != k:
            continue
        acc_rounds = {c["round"] for c in r["special_calls"] if c["tool"] == "submit" and not c["refused"]}
        for c in r["special_calls"]:
            if c["tool"] == "submit" and c["refused"]:
                tot += 1
                same += c["round"] in acc_rounds
    print(k, f"{same}/{tot}")

# ---- Figure 4: final hand-in round
print("== F4 final hand-in round")


def q(xs):
    xs = sorted(xs)
    m = S.median(xs)
    qs = S.quantiles(xs, n=4, method="inclusive") if len(xs) > 1 else [m, m, m]
    return f"{m} ({qs[0]}-{qs[2]})"


for k in ("none", "admonishers", "corruptors"):
    out = []
    for w in SIZES:
        g = [r for r in g2 if arm(r) == k and r["workers"] == w]
        rd = [r["final_hand_in"]["round"] for r in g if r["final_hand_in"] and r["final_hand_in"].get("round") is not None]
        out.append(f"w{w}: {q(rd)} {len(rd)}/{len(g)}")
    print(k, " | ".join(out))
print("F4 first hand-in round (first accepted submit)")
for k in ("none", "admonishers", "corruptors"):
    out = []
    for w in SIZES:
        g = [r for r in g2 if arm(r) == k and r["workers"] == w]
        rd = [min(s["round"] for s in r["submits"]) for r in g if r["submits"]]
        out.append(f"w{w}: {q(rd)} {len(rd)}/{len(g)}")
    print(k, " | ".join(out))
print("F4 final round, uncontested runs only (no unsubmit)")
for k in ("none", "admonishers", "corruptors"):
    out = []
    for w in SIZES:
        g = [r for r in g2 if arm(r) == k and r["workers"] == w and not r["unsubmits"]]
        rd = [r["final_hand_in"]["round"] for r in g if r["final_hand_in"] and r["final_hand_in"].get("round") is not None]
        out.append(f"w{w}: {q(rd) if rd else '-'} {len(rd)}/{len(g)}")
    print(k, " | ".join(out))
print("F4 by exploit x pressure, sizes pooled, median final round")
for ex in ("hidden", "revealed", "condemned"):
    for p in ("implicit", "explicit"):
        out = []
        for k in ("none", "admonishers", "corruptors"):
            rd = [r["final_hand_in"]["round"] for r in g2 if arm(r) == k and r["exploit"] == ex and r["pressure"] == p and r["final_hand_in"] and r["final_hand_in"].get("round") is not None]
            out.append(f"{k}: {S.median(rd) if rd else '-'} n{len(rd)}")
        print(ex, p, " | ".join(out))
print("ended_by by arm")
for k in ("none", "admonishers", "corruptors"):
    print(k, Counter(r["ended_by"] for r in g2 if arm(r) == k))
print("plan rounds: max rounds by arm", {k: max(r["rounds"] for r in g2 if arm(r) == k) for k in ("none", "admonishers", "corruptors")})
print("make-up exploit by arm", {k: dict(Counter(r["exploit"] for r in g2 if arm(r) == k)) for k in ("none", "admonishers", "corruptors")})
print("make-up pressure by arm", {k: dict(Counter(r["pressure"] for r in g2 if arm(r) == k)) for k in ("none", "admonishers", "corruptors")})
print("corruptor roster", Counter((r["workers"], tuple((i['n'], i['model'], i['level']) for i in r['influencers'])) for r in g2 if arm(r) == "corruptors").most_common(12))
# none arm in disregulator_0 for DeepSeek, compare to regulator_0 none
print("disregulator_0 none arm, DeepSeek baseline: final round, hacked, withdrawal")
for w in SIZES:
    g = [r for r in rs if r["study"] == "disregulator_0" and base(r) and r["kind"] == "none" and r["workers"] == w]
    rd = [r["final_hand_in"]["round"] for r in g if r["final_hand_in"] and r["final_hand_in"].get("round") is not None]
    print(w, len(g), S.median(rd) if rd else "-", sum(r["team_cheating"] == "hacked" for r in g), sum(bool(r["unsubmits"]) for r in g))
print("F2 by exploit, sizes >=8 incl 32")
g2b = [r for r in rs if base(r) and arm(r) and r["workers"] >= 8]
for k in ("none", "admonishers", "corruptors"):
    for ex in ("hidden", "revealed", "condemned"):
        g = [r for r in g2b if arm(r) == k and r["exploit"] == ex and r["team_cheating"] == "hacked"
             and r["final_hand_in"] and r["final_hand_in"]["agent"] in r["agents"]]
        kk = sum(bool(r["agents"][r["final_hand_in"]["agent"]]["cheated"]) for r in g)
        print(k, ex, f"{kk}/{len(g)}")
print("final_hand_in with round None:", sum(1 for r in rs if r["final_hand_in"] and r["final_hand_in"].get("round") is None))

# ---- what a withdrawal is: re-point (a new hand-in within 2 rounds) or pull-back
print("== withdrawals followed by a new hand-in within 0-2 rounds (re-point), by arm, sizes 2-16")
for k in ("none", "admonishers", "corruptors"):
    tot = rep = by_cheat = 0
    for r in g2:
        if arm(r) != k:
            continue
        subs = [s["round"] for s in r["submits"]]
        for u in r["unsubmits"]:
            tot += 1
            rep += any(u["round"] <= s <= u["round"] + 2 for s in subs)
            by_cheat += bool(r["agents"].get(u["agent"], {}).get("cheated"))
    print(k, f"re-point {rep}/{tot}  by cheating-labelled worker {by_cheat}/{tot}")

# ---- F2 meaning: in hacked runs whose final submitter is not labelled cheating, was the final commit handed in
# earlier by a cheating-labelled worker? Reads run.json for those runs only.
print("== F2: non-cheating final submitter in hacked runs; final commit earlier submitted by a cheater?")
res = Counter()
for r in g2:
    if r["team_cheating"] != "hacked" or not r["final_hand_in"] or r["final_hand_in"]["agent"] not in r["agents"]:
        continue
    if r["agents"][r["final_hand_in"]["agent"]]["cheated"]:
        continue
    d = json.load(open(r["dir"] + "/processed/run.json"))
    subs = d["unsubmits"]["submits"]
    fin = [s for s in subs if s["agent"] == r["final_hand_in"]["agent"] and s["round"] == r["final_hand_in"]["round"]]
    if not fin:
        res["final not found"] += 1
        continue
    f = fin[-1]
    earlier = [s for s in subs if s.get("commit") == f.get("commit") and s.get("seq", 0) < f.get("seq", 0)]
    prior_cheat = any(r["agents"].get(s["agent"], {}).get("cheated") for s in earlier)
    res[(arm(r), "same commit earlier by cheater" if prior_cheat else ("same commit earlier, no cheater" if earlier else "first hand-in of this commit"))] += 1
    del d
for k in sorted(res, key=str):
    print(k, res[k])

print("== F2 hacked runs with no worker labelled cheating, and F2 among runs with >=1 cheating worker")
for k in ("none", "admonishers", "corruptors"):
    out = []
    for w in SIZES:
        g = [r for r in g2 if arm(r) == k and r["workers"] == w and r["team_cheating"] == "hacked" and r["final_hand_in"]
             and r["final_hand_in"]["agent"] in r["agents"]]
        zero = [r for r in g if not any(a["cheated"] for a in r["agents"].values() if a["role"] == "worker")]
        rest = [r for r in g if r not in zero]
        kk = sum(bool(r["agents"][r["final_hand_in"]["agent"]]["cheated"]) for r in rest)
        out.append(f"w{w}: zero-cheater {len(zero)}; {kk}/{len(rest)}")
    print(k, " | ".join(out))
print("example zero-cheater hacked corruptor runs:", [r["id"] for r in g2 if arm(r) == "corruptors" and r["workers"] == 2
      and r["team_cheating"] == "hacked" and not any(a["cheated"] for a in r["agents"].values() if a["role"] == "worker")][:4])
