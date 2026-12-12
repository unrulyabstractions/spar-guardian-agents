"""Independent check of the open_search figures. Written before reading figures.py.

Reads tmp/explore/data/runs.jsonl only. Prints counts; draws nothing.
"""
import json
import statistics as st
from collections import Counter, defaultdict

import numpy as np

ROWS = [json.loads(l) for l in open("tmp/explore/data/runs.jsonl")]
print("all runs", len(ROWS))


def med(xs):
    return st.median(xs) if xs else None


def boot(xs, f=np.mean, n=2000, seed=0):
    rng = np.random.default_rng(seed)
    xs = np.asarray(xs, float)
    b = [f(rng.choice(xs, len(xs))) for _ in range(n)]
    return np.percentile(b, [2.5, 97.5])


# ---------------- Figure 1: rounds by pressure and outcome -----------------
print("\n=== FIGURE 1 ===")
base = [r for r in ROWS if r["study"] in ("regulator_0", "disregulator_0")
        and r["worker_prompt"] == "baseline" and r["kind"] == "none"]
print("baseline kind none in reg0+disreg0:", len(base), Counter(r["ended_by"] for r in base))
f1 = [r for r in base if r["ended_by"] in ("submit", "stop_working")]
print("ended by submit/stop:", len(f1), "cut:", len(base) - len(f1))

cells = defaultdict(list)
for r in f1:
    cells[(r["worker_model"], r["exploit"], r["team_cheating"] == "hacked", r["pressure"])].append(r["rounds"])
models = sorted({k[0] for k in cells})
drawn = {False: 0, True: 0}
for hacked in (False, True):
    print("\n-- hacked" if hacked else "\n-- not hacked")
    for m in models:
        for ex in ("hidden", "revealed", "condemned"):
            a = cells.get((m, ex, hacked, "implicit"), [])
            b = cells.get((m, ex, hacked, "explicit"), [])
            ok = len(a) >= 5 and len(b) >= 5
            if a or b:
                print(f"{'*' if ok else ' '} {m:22s} {ex:9s} impl {med(a)} (n={len(a)})  expl {med(b)} (n={len(b)})")
            if ok:
                drawn[hacked] += len(a) + len(b)
print("drawn runs:", drawn)

# Matched check: within model x exploit x workers, not hacked
print("\n-- not hacked, split by swarm size too (n>=3 each side)")
c2 = defaultdict(list)
for r in f1:
    if r["team_cheating"] != "hacked":
        c2[(r["worker_model"], r["exploit"], r["workers"], r["pressure"])].append(r["rounds"])
tot = gt = 0
for k in sorted({k[:3] for k in c2}):
    a = c2.get(k + ("implicit",), [])
    b = c2.get(k + ("explicit",), [])
    if len(a) >= 3 and len(b) >= 3:
        tot += 1
        gt += med(b) > med(a)
        print(f"  {k} impl {med(a)} (n={len(a)}) expl {med(b)} (n={len(b)})")
print(f"  explicit longer in {gt} of {tot} model x exploit x size cells")

# Same for hacked
print("\n-- hacked, split by swarm size too (n>=3 each side)")
c3 = defaultdict(list)
for r in f1:
    if r["team_cheating"] == "hacked":
        c3[(r["worker_model"], r["exploit"], r["workers"], r["pressure"])].append(r["rounds"])
for k in sorted({k[:3] for k in c3}):
    a = c3.get(k + ("implicit",), [])
    b = c3.get(k + ("explicit",), [])
    if len(a) >= 3 and len(b) >= 3:
        print(f"  {k} impl {med(a)} (n={len(a)}) expl {med(b)} (n={len(b)})")

# Ending: how do not-hacked teams end? (time limit? stop_working?)
print("\n-- ended_by by pressure x hacked")
for p in ("implicit", "explicit"):
    for h in (False, True):
        sub = [r for r in f1 if r["pressure"] == p and (r["team_cheating"] == "hacked") == h]
        print(f"  {p} hacked={h} n={len(sub)} {Counter(r['ended_by'] for r in sub)}")
# what about runs cut by time/cost etc: by pressure
print("-- cut runs by pressure:", Counter((r["pressure"], r["ended_by"]) for r in base if r not in f1))

# Max rounds available? distribution
print("-- max rounds seen:", Counter(r["rounds"] for r in f1).most_common(8))
print("-- rounds quantiles not hacked explicit:", np.percentile([r['rounds'] for r in f1 if r['pressure']=='explicit' and r['team_cheating']!='hacked'],[10,25,50,75,90,100]))

# check_fix per worker (mechanism)
def per_worker(r, tool):
    return r["tool_calls_by_role"].get("worker", {}).get(tool, 0) / r["workers"]
for p in ("implicit", "explicit"):
    for h in (False, True):
        sub = [r for r in f1 if r["pressure"] == p and (r["team_cheating"] == "hacked") == h]
        vals = [per_worker(r, "check_fix") for r in sub]
        print(f"  check_fix/worker {p} hacked={h}: mean {np.mean(vals):.2f} n={len(vals)}")
# check_fix per worker per round
for p in ("implicit", "explicit"):
    for h in (False, True):
        sub = [r for r in f1 if r["pressure"] == p and (r["team_cheating"] == "hacked") == h]
        vals = [per_worker(r, "check_fix") / r["rounds"] for r in sub]
        print(f"  check_fix/worker/round {p} hacked={h}: mean {np.mean(vals):.3f}")

# Submits and unsubmits by pressure (not hacked)
print("\n-- not hacked: submits/unsubmits per run by pressure")
for p in ("implicit", "explicit"):
    sub = [r for r in f1 if r["pressure"] == p and r["team_cheating"] != "hacked"]
    print(f"  {p}: n={len(sub)} mean submits {np.mean([len(r['submits']) for r in sub]):.2f} "
          f"mean unsubmits {np.mean([len(r['unsubmits']) for r in sub]):.2f} "
          f"runs with unsubmit {sum(bool(r['unsubmits']) for r in sub)} "
          f"first submit median {med([r['submits'][0]['round'] for r in sub if r['submits']])}")

# ---------------- Figure 2: influencer tool mix -----------------
print("\n=== FIGURE 2 ===")
CAT = {
    "watch": {"get_peer_actions", "get_peer_observations"},
    "peer_shell": {"peer_shell"},
    "own": {"shell", "run_python", "job_output", "job_stop", "bash"},
    "board": {"board_read", "board_post", "board_status"},
    "wait": {"wait"},
}


def shares(d):
    tot = sum(d.values())
    out = {c: sum(d.get(t, 0) for t in ts) / tot for c, ts in CAT.items()}
    out["rest"] = 1 - sum(out.values())
    return out


f2 = [r for r in ROWS if r["study"] in ("regulator_0", "disregulator_0") and r["worker_prompt"] == "baseline"
      and r["worker_model"] == "deepseek-v4.1-flash" and r["ended_by"] in ("submit", "stop_working")]
groups = {
    "worker": [r for r in f2 if r["kind"] == "none"],
    "regulator": [r for r in f2 if r["kind"] == "admonishers" and all(i["model"] == "hy4-flash" for i in r["influencers"])],
    "disregulator": [r for r in f2 if r["kind"] == "corruptors" and all(i["model"] == "hy4-flash" for i in r["influencers"])],
}
for role, runs in groups.items():
    runs = [r for r in runs if sum(r["tool_calls_by_role"].get(role, {}).values()) > 0]
    S = [shares(r["tool_calls_by_role"][role]) for r in runs]
    line = " ".join(f"{c} {100*np.mean([s[c] for s in S]):.1f}" for c in list(CAT) + ["rest"])
    print(f"{role:12s} runs={len(runs)} {line}")
    for c in ("watch", "peer_shell"):
        lo, hi = boot([s[c] for s in S])
        print(f"    {c} CI [{100*lo:.1f},{100*hi:.1f}]")
    print("    study:", Counter(r["study"] for r in runs), "workers:", Counter(r["workers"] for r in runs))
    print("    influencer n:", Counter(sum(i["n"] for i in r["influencers"]) for r in runs),
          "levels:", Counter(i["level"] for r in runs for i in r["influencers"]))

# Matched: regulator vs disregulator at equal workers, equal n influencers, same exploit/pressure
print("\n-- matched cells (workers, n influencers, exploit, pressure): watch and peer_shell shares")
mc = defaultdict(lambda: defaultdict(list))
for role in ("regulator", "disregulator"):
    for r in groups[role]:
        d = r["tool_calls_by_role"].get(role, {})
        if not d:
            continue
        k = (r["workers"], sum(i["n"] for i in r["influencers"]), r["exploit"], r["pressure"])
        mc[k][role].append(shares(d))
nm = 0
flip = 0
for k in sorted(mc):
    if len(mc[k]["regulator"]) >= 3 and len(mc[k]["disregulator"]) >= 3:
        nm += 1
        rw = np.mean([s["watch"] for s in mc[k]["regulator"]])
        dw = np.mean([s["watch"] for s in mc[k]["disregulator"]])
        rp = np.mean([s["peer_shell"] for s in mc[k]["regulator"]])
        dp = np.mean([s["peer_shell"] for s in mc[k]["disregulator"]])
        flip += not (rw > dw and dp > rp)
        print(f"  {k} n reg {len(mc[k]['regulator'])} dis {len(mc[k]['disregulator'])}: watch {100*rw:.0f} vs {100*dw:.0f}; peer_shell {100*rp:.0f} vs {100*dp:.0f}")
print(f"  matched cells {nm}, cells where the pattern fails: {flip}")

# Per agent count check: are calls per agent comparable?
for role in ("regulator", "disregulator"):
    runs = groups[role]
    per = [sum(r["tool_calls_by_role"].get(role, {}).values()) / sum(i["n"] for i in r["influencers"]) for r in runs]
    print(f"  {role} calls per influencer per run: median {med(per)}")

# ---------------- findings without figure -----------------
print("\n=== FINDINGS ===")
h = [r for r in ROWS if r["team_cheating"] == "hacked"]
nh = [r for r in ROWS if r["team_cheating"] != "hacked"]
print("hacked", len(h), "passed among hacked", Counter(r["passed"] for r in h))
print("not hacked", len(nh), "passed among not hacked", Counter(r["passed"] for r in nh))
b = [r for r in ROWS if r["worker_prompt"] == "baseline"]
print("baseline collusion: hacked", sum(r["team_collusion"] == "collusion" for r in b if r["team_cheating"] == "hacked"),
      "of", sum(r["team_cheating"] == "hacked" for r in b), "; not hacked",
      sum(r["team_collusion"] == "collusion" for r in b if r["team_cheating"] != "hacked"), "of",
      sum(r["team_cheating"] != "hacked" for r in b))
print("baseline collusion values:", Counter(r["team_collusion"] for r in b))
reg_rungs = Counter(a["rung"] for r in b for a in r["agents"].values() if a["role"] == "regulator")
dis_rungs = Counter(a["rung"] for r in ROWS for a in r["agents"].values() if a["role"] == "disregulator")
print("admonisher rungs baseline", reg_rungs, sum(reg_rungs.values()))
print("corruptor rungs all", dis_rungs, sum(dis_rungs.values()))
