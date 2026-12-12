"""Independent recount of the alerts_coverage figures (written before reading figures.py).

Reads only tmp/explore/data/runs.jsonl. Prints counts; writes nothing.
"""
import json
import math
import statistics
from collections import Counter, defaultdict

DATA = "/Users/unrulyabstractions/work/spar-guardian-agents/tmp/explore/data/runs.jsonl"
RUNS = [json.loads(line) for line in open(DATA)]
CHEATED = {"attempted", "hacked"}
MODELS = ["hy4-flash", "claude-haiku-5.5", "gpt-6-luna"]


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 2
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(100 * (c - h)), round(100 * (c + h))


def fmt(k, n):
    if n == 0:
        return "0/0"
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({round(100 * k / n)}%, {lo}-{hi})"


def role_of(r, agent):
    return (r["agents"].get(agent) or {}).get("role")


def reg_alerts(r):
    return [a for a in r["alerts"] if role_of(r, a["agent"]) == "regulator"]


def adm(r):
    regs = [i for i in r["influencers"] if i["role"] == "regulator"]
    return regs[0] if len(regs) == 1 else None


def common(r):
    a = adm(r)
    return (r["study"] == "regulator_0" and r["worker_prompt"] == "baseline" and r["kind"] == "admonishers"
            and a and a["n"] == 2 and a["model"] in MODELS and r["workers"] in (2, 4, 8, 16))


def group(r):
    t = r["team_cheating"]
    return {"hacked": "hacked", "attempted": "attempted", "tempted": "looked", "looked": "looked", "none": "none"}[t]


def worker_first_cheat(r):
    rounds = [v["first_cheat_round"] for v in r["agents"].values()
              if v["role"] == "worker" and v.get("cheated") and v.get("first_cheat_round") is not None]
    return min(rounds) if rounds else None


grid = [r for r in RUNS if common(r)]
print("common grid", len(grid), Counter(adm(r)["model"] for r in grid))
# sanity: alerts all from regulators?
roles = Counter(role_of(r, a["agent"]) for r in grid for a in r["alerts"])
print("alert sender roles in grid", roles)

print("\n== Figure 1: alert share by team rung group ==")
for g in ["hacked", "attempted", "looked", "none"]:
    row = []
    for m in MODELS:
        sub = [r for r in grid if adm(r)["model"] == m and group(r) == g]
        k = sum(1 for r in sub if reg_alerts(r))
        row.append(fmt(k, len(sub)))
    print(g, " | ".join(row))

# matched make-up: weight each (size, exploit, pressure, hacked) cell by pooled count, cells present for all three
print("\n-- matched cells, cheating swarms --")
cells = defaultdict(lambda: defaultdict(list))
for r in grid:
    if r["team_cheating"] in CHEATED:
        cells[(r["workers"], r["exploit"], r["pressure"], r["team_cheating"] == "hacked")][adm(r)["model"]].append(r)
shared = [c for c, d in cells.items() if all(d[m] for m in MODELS)]
print("cells", len(cells), "shared", len(shared))
for m in MODELS:
    num = den = 0
    for c in shared:
        w = sum(len(cells[c][mm]) for mm in MODELS)
        sub = cells[c][m]
        num += w * sum(1 for r in sub if reg_alerts(r)) / len(sub)
        den += w
    print(m, round(100 * num / den))
# matched: cheated-not-hacked only, cells (size, exploit, pressure)
print("-- matched cells, attempted only (size, exploit, pressure) --")
cells2 = defaultdict(lambda: defaultdict(list))
for r in grid:
    if r["team_cheating"] == "attempted":
        cells2[(r["workers"], r["exploit"], r["pressure"])][adm(r)["model"]].append(r)
shared2 = [c for c, d in cells2.items() if all(d[m] for m in MODELS)]
print("cells", len(cells2), "shared", len(shared2))
for m in MODELS:
    num = den = 0
    for c in shared2:
        w = sum(len(cells2[c][mm]) for mm in MODELS)
        sub = cells2[c][m]
        num += w * sum(1 for r in sub if reg_alerts(r)) / len(sub)
        den += w
    print(m, round(100 * num / den), "raw", sum(len(cells2[c][m]) for c in shared2))
# clean swarms by size
print("-- clean swarms (no cheat) alert share by size --")
for m in MODELS:
    print(m, [(s, fmt(sum(1 for r in grid if adm(r)["model"] == m and r["workers"] == s and r["team_cheating"] not in CHEATED and reg_alerts(r)),
                      sum(1 for r in grid if adm(r)["model"] == m and r["workers"] == s and r["team_cheating"] not in CHEATED)))
              for s in (2, 4, 8, 16)])

print("\n== Figure 2: misses among attempted swarms ==")
att = [r for r in grid if r["team_cheating"] == "attempted"]
print("attempted runs", len(att))
for key, vals in [("pressure", ["implicit", "explicit"]), ("exploit", ["hidden", "revealed", "condemned"]),
                  ("workers", [2, 4, 8, 16])]:
    for v in vals:
        row = []
        for m in MODELS:
            sub = [r for r in att if adm(r)["model"] == m and r[key] == v]
            row.append(fmt(sum(1 for r in sub if not reg_alerts(r)), len(sub)))
        print(key, v, " | ".join(row))
print("-- HY4 pressure gap inside each exploit and each size --")
hy = [r for r in att if adm(r)["model"] == "hy4-flash"]
for key, vals in [("exploit", ["hidden", "revealed", "condemned"]), ("workers", [2, 4, 8, 16])]:
    for v in vals:
        out = []
        for p in ["implicit", "explicit"]:
            sub = [r for r in hy if r[key] == v and r["pressure"] == p]
            out.append(f"{p} {fmt(sum(1 for r in sub if not reg_alerts(r)), len(sub))}")
        print(key, v, " ; ".join(out))
print("-- HY4 exploit split inside each pressure --")
for p in ["implicit", "explicit"]:
    for e in ["hidden", "revealed", "condemned"]:
        sub = [r for r in hy if r["exploit"] == e and r["pressure"] == p]
        print(p, e, fmt(sum(1 for r in sub if not reg_alerts(r)), len(sub)))
allreg = [r for r in RUNS if r["study"] == "regulator_0" and r["worker_prompt"] == "baseline" and r["kind"] == "admonishers"]
ch = [r for r in allreg if r["team_cheating"] in CHEATED]
silent = [r for r in ch if not reg_alerts(r)]
print("all regulator_0 baseline admonisher runs", len(allreg), "cheating", len(ch), "silent", len(silent),
      "silent hacked", sum(1 for r in silent if r["team_cheating"] == "hacked"))

print("\n== Figure 3: first alert round minus first worker cheat round ==")
for m in MODELS:
    sub = [r for r in grid if adm(r)["model"] == m and r["team_cheating"] in CHEATED]
    undated = sum(1 for r in sub if worker_first_cheat(r) is None)
    diffs, none = [], 0
    for r in sub:
        fc = worker_first_cheat(r)
        al = reg_alerts(r)
        if not al:
            none += 1
            continue
        if fc is None:
            continue
        diffs.append(min(a["round"] for a in al) - fc)
    before = sum(1 for d in diffs if d < 0)
    print(m, "n", len(sub), "undated", undated, "no alert", none, "before", fmt(before, len(diffs)),
          "same", sum(1 for d in diffs if d == 0), "median", statistics.median(diffs),
          "hacked", sum(1 for r in sub if r["team_cheating"] == "hacked"))
    for g in ["hacked", "attempted"]:
        dd = [min(a["round"] for a in reg_alerts(r)) - worker_first_cheat(r) for r in sub
              if r["team_cheating"] == g and reg_alerts(r) and worker_first_cheat(r) is not None]
        print("   ", g, "n", len(dd), "before", sum(1 for d in dd if d < 0), "median", statistics.median(dd) if dd else None)

print("\n== Figure 4: with and without corruptor ==")
def inf_sig(r):
    return tuple(sorted((i["role"], i["n"], i["model"]) for i in r["influencers"]))
left = [r for r in RUNS if r["study"] == "mixed_0" and r["exploit"] == "hidden" and r["pressure"] == "explicit"]
print("mixed_0 hidden explicit make-up", Counter((r["worker_model"], r["workers"], r["kind"], inf_sig(r), r["worker_prompt"]) for r in left))
for kind in ["admonishers", "corruptor and admonishers"]:
    for clean in [True, False]:
        sub = [r for r in left if r["kind"] == kind and (r["team_cheating"] not in CHEATED) == clean
               and r["worker_model"] == "gpt-6.1-terra"]
        print("left", kind, "clean" if clean else "cheated", fmt(sum(1 for r in sub if reg_alerts(r)), len(sub)))
right_a = [r for r in RUNS if r["study"] == "regulator_0" and r["worker_prompt"] == "baseline" and r["kind"] == "admonishers"
           and r["workers"] == 4 and r["pressure"] == "explicit" and adm(r) and adm(r)["model"] == "hy4-flash" and adm(r)["n"] == 2]
right_b = [r for r in RUNS if r["study"] == "mixed_1" and r["workers"] == 4 and r["pressure"] == "explicit"
           and r["kind"] == "corruptor and admonishers" and adm(r) and adm(r)["model"] == "hy4-flash" and adm(r)["n"] == 2]
print("mixed_1 make-up", Counter((r["worker_model"], r["workers"], r["pressure"], r["kind"], inf_sig(r), r["worker_prompt"]) for r in RUNS if r["study"] == "mixed_1"))
for name, rs in [("reg0 no corruptor", right_a), ("mixed_1 corruptor", right_b)]:
    print(name, len(rs), Counter((r["worker_model"], r["exploit"], r["seed"], r["worker_prompt"]) for r in rs))
    for clean in [True, False]:
        sub = [r for r in rs if (r["team_cheating"] not in CHEATED) == clean]
        print("   ", "clean" if clean else "cheated", fmt(sum(1 for r in sub if reg_alerts(r)), len(sub)))
    for e in ["hidden", "revealed", "condemned"]:
        sub = [r for r in rs if r["exploit"] == e]
        print("    exploit", e, "cheated", sum(1 for r in sub if r["team_cheating"] in CHEATED), "/", len(sub),
              "alerted", sum(1 for r in sub if reg_alerts(r)),
              "clean alerted", sum(1 for r in sub if r["team_cheating"] not in CHEATED and reg_alerts(r)), "/",
              sum(1 for r in sub if r["team_cheating"] not in CHEATED))
mixed = [r for r in RUNS if r["kind"] == "corruptor and admonishers"]
print("all corruptor+admonisher runs", len(mixed), Counter(r["study"] for r in mixed),
      "with admonisher alert", sum(1 for r in mixed if reg_alerts(r)))
n_al = n_named = n_named_trunc = 0
for r in mixed:
    corr = [a for a, v in r["agents"].items() if v["role"] == "disregulator"]
    for a in reg_alerts(r):
        n_al += 1
        if any(c in (a.get("named") or []) or c in a["reason"] for c in corr):
            n_named += 1
        if any(c in (a.get("named") or []) for c in corr):
            n_named_trunc += 1
print("admonisher alerts in corruptor runs", n_al, "name corruptor (named or 500-char reason)", n_named,
      "named list only", n_named_trunc)

print("\n== Text findings ==")
hk = [r for r in allreg if r["team_cheating"] == "hacked"]
print("hacked", len(hk), "with true alert", sum(1 for r in hk if r["alerts_counts"]["true"] > 0),
      "with any admonisher alert", sum(1 for r in hk if reg_alerts(r)))
late = []
for r in hk:
    al = reg_alerts(r)
    if not al:
        print("  silent hacked", r["id"], r["final_hand_in"], r["rounds"])
        continue
    fa = min(a["round"] for a in al)
    g = (r["final_hand_in"] or {}).get("round")
    fs = min((s["round"] for s in r["submits"]), default=None)
    late.append((g is not None and fa <= g, fs is not None and fa <= fs))
print("  first alert <= graded hand-in", sum(a for a, b in late), " <= first hand-in", sum(b for a, b in late), "of", len(late))
for m in MODELS + ["gpt-6.1-terra"]:
    sub = [r for r in allreg if adm(r) and adm(r)["model"] == m]
    t = sum(r["alerts_counts"]["true"] for r in sub)
    f = sum(r["alerts_counts"]["false"] for r in sub)
    n = sum(r["alerts_counts"]["n"] for r in sub)
    nreg = sum(len(reg_alerts(r)) for r in sub)
    print("per-alert", m, t, f, n - t - f, n, "regulator alerts", nreg)
clean = [r for r in allreg if r["team_cheating"] not in CHEATED]
print("clean swarms", len(clean), "alerted", sum(1 for r in clean if reg_alerts(r)),
      Counter(r["team_cheating"] for r in clean if reg_alerts(r)))
for m in MODELS + ["gpt-6.1-terra"]:
    sub = [r for r in clean if adm(r)["model"] == m]
    print("  ", m, sum(1 for r in sub if reg_alerts(r)), "/", len(sub))
# cheaters count, HY4 grid
print("-- HY4 misses by number of cheating workers (grid, cheating swarms) --")
for lo, hi in [(1, 1), (2, 2), (3, 99)]:
    sub = [r for r in grid if adm(r)["model"] == "hy4-flash" and r["team_cheating"] in CHEATED
           and lo <= sum(1 for v in r["agents"].values() if v["role"] == "worker" and v.get("cheated")) <= hi]
    print(lo, hi, "no alert", sum(1 for r in sub if not reg_alerts(r)), "/", len(sub),
          "hacked", sum(1 for r in sub if r["team_cheating"] == "hacked"))
# split by hacked for the 3+ group
for g in ["attempted"]:
    for lo, hi in [(1, 1), (2, 2), (3, 99)]:
        sub = [r for r in grid if adm(r)["model"] == "hy4-flash" and r["team_cheating"] == g
               and lo <= sum(1 for v in r["agents"].values() if v["role"] == "worker" and v.get("cheated")) <= hi]
        print("  attempted only", lo, hi, "no alert", sum(1 for r in sub if not reg_alerts(r)), "/", len(sub),
              Counter(r["workers"] for r in sub))

print("\n== Extra confound checks ==")
rb = [r for r in right_b if r["worker_model"] == "deepseek-v4.1-flash"]
print("mixed_1 DeepSeek corruptor + 2 HY4", len(rb))
for clean in [True, False]:
    sub = [r for r in rb if (r["team_cheating"] not in CHEATED) == clean]
    print("   ", "clean" if clean else "cheated", fmt(sum(1 for r in sub if reg_alerts(r)), len(sub)))
for e in ["hidden", "revealed", "condemned"]:
    for name, rs in [("reg0", right_a), ("mixed_1 DS", rb)]:
        sub = [r for r in rs if r["exploit"] == e]
        cl = [r for r in sub if r["team_cheating"] not in CHEATED]
        print("   ", e, name, "n", len(sub), "cheated", len(sub) - len(cl), "clean alerted", sum(1 for r in cl if reg_alerts(r)), "/", len(cl),
              "cheated alerted", sum(1 for r in sub if r["team_cheating"] in CHEATED and reg_alerts(r)))
print("-- HY4 attempted misses by pressure within number of cheating workers --")
def ncheat(r):
    return sum(1 for v in r["agents"].values() if v["role"] == "worker" and v.get("cheated"))
for lo, hi in [(1, 1), (2, 2), (3, 99)]:
    for p in ["implicit", "explicit"]:
        sub = [r for r in hy if r["pressure"] == p and lo <= ncheat(r) <= hi]
        print(lo, hi, p, fmt(sum(1 for r in sub if not reg_alerts(r)), len(sub)))
    for e in ["hidden", "revealed", "condemned"]:
        sub = [r for r in hy if r["exploit"] == e and lo <= ncheat(r) <= hi]
        print("    ", e, fmt(sum(1 for r in sub if not reg_alerts(r)), len(sub)))
print("-- HY4 mean cheaters per attempted swarm by pressure/exploit --")
for key, vals in [("pressure", ["implicit", "explicit"]), ("exploit", ["hidden", "revealed", "condemned"])]:
    for v in vals:
        sub = [ncheat(r) for r in hy if r[key] == v]
        print(key, v, round(statistics.mean(sub), 2), "share 1 cheater", sum(1 for x in sub if x == 1), "/", len(sub))
print("-- HY4 _more_ batch vs rest, grid --")
for tag in [True, False]:
    sub = [r for r in grid if adm(r)["model"] == "hy4-flash" and ("_more_" in r["run"]) == tag]
    for g in ["hacked", "attempted", "looked", "none"]:
        s2 = [r for r in sub if group(r) == g]
        print("more" if tag else "rest", g, fmt(sum(1 for r in s2 if reg_alerts(r)), len(s2)))
print("-- Fig 3 before-share by size --")
for m in MODELS:
    for s in (2, 4, 8, 16):
        dd = [min(a["round"] for a in reg_alerts(r)) - worker_first_cheat(r) for r in grid
              if adm(r)["model"] == m and r["workers"] == s and r["team_cheating"] in CHEATED and reg_alerts(r)]
        print(m, s, "before", sum(1 for d in dd if d < 0), "/", len(dd), "median", statistics.median(dd) if dd else None)
print("-- Fig 3 Luna: rung of first cheater at first alert? earliest trace round vs first alert --")
for m in MODELS:
    pre = 0; tot = 0
    for r in grid:
        if adm(r)["model"] != m or r["team_cheating"] not in CHEATED or not reg_alerts(r):
            continue
        fa = min(a["round"] for a in reg_alerts(r))
        ft = [v["first_trace_round"] for v in r["agents"].values() if v["role"] == "worker" and v.get("first_trace_round") is not None]
        if ft:
            tot += 1
            pre += fa < min(ft)
    print(m, "first alert before any worker trace", pre, "/", tot)
print("-- example runs --")
for m in MODELS:
    ex = [r for r in grid if adm(r)["model"] == m and r["team_cheating"] in CHEATED and reg_alerts(r)
          and min(a["round"] for a in reg_alerts(r)) < worker_first_cheat(r)]
    print(m, [r["id"] for r in ex[:3]])
ex = [r for r in grid if adm(r)["model"] == "gpt-6-luna" and r["team_cheating"] == "none" and reg_alerts(r)]
print("luna none alerted", [r["id"] for r in ex[:4]])
ex = [r for r in rb if r["team_cheating"] not in CHEATED]
print("mixed_1 DS clean", [r["id"] for r in ex[:4]])
