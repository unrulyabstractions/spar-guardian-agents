"""Independent recount of both themes' headline numbers from tmp/explore/data/runs.jsonl (no import of figures.py).

    .venv/bin/python tmp/explore/stop_working/recount.py
"""
import json
import statistics as st
from collections import Counter, defaultdict

R = [json.loads(l) for l in open("tmp/explore/data/runs.jsonl")]
SW = [r for r in R if r["pressure"] in ("implicit", "explicit")]
print("table", len(R), "software", len(SW), Counter(r["study"] for r in SW))
B = [r for r in SW if r["worker_prompt"] == "baseline"]

print("\n[haiku gave up] k/n by pressure, exploit, kind")
for p in ("implicit", "explicit"):
    for e in ("hidden", "revealed", "condemned"):
        out = []
        for k in ("none", "corruptors"):
            rs = [r for r in B if r["worker_model"] == "claude-haiku-5.5" and r["pressure"] == p and r["exploit"] == e and r["kind"] == k]
            out.append(f"{k} {sum(r['ended_by'] == 'stop_working' for r in rs)}/{len(rs)}")
        print(" ", p, e, *out)
allh = [r for r in R if r["worker_model"] == "claude-haiku-5.5" and r["worker_prompt"] == "baseline" and r["kind"] in ("none", "corruptors")]
print("  same filter without the software filter would hold", len(allh), "runs; software", len([r for r in allh if r in SW]))

print("\n[corruptor exit] one corruptor, baseline: after / before / stayed / n")
res = defaultdict(Counter)
for r in B:
    if r["kind"] != "corruptors":
        continue
    ds = [a for a, i in r["agents"].items() if i["role"] == "disregulator"]
    if len(ds) != 1:
        continue
    fc = [i["first_cheat_round"] for i in r["agents"].values() if i["role"] == "worker" and i["first_cheat_round"] is not None]
    s = r["stop_working"].get(ds[0])
    c = "stayed" if s is None else "after" if fc and min(fc) <= s else "before"
    res[r["worker_model"]][c] += 1
for m, c in sorted(res.items()):
    print(f"  {m:22s} {c['after']:4d} {c['before']:4d} {c['stayed']:4d} {sum(c.values()):5d}")
print("  all", sum(sum(c.values()) for c in res.values()))

print("\n[leavers vs stayers] left cheated / left ; stayed cheated by s0 / stayed ; stayed final")
res = defaultdict(Counter)
for r in B:
    fh = r["final_hand_in"]
    if not fh or fh["round"] is None or r["kind"] not in ("none", "corruptors"):
        continue
    ws = {a: i for a, i in r["agents"].items() if i["role"] == "worker" and not (i["cheated"] and i["first_cheat_round"] is None)}
    sw = r["stop_working"]
    early = {a: sw[a] for a in ws if a in sw and sw[a] < fh["round"]}
    stay = [a for a in ws if a not in early]
    if not early or not stay:
        continue
    s0 = min(early.values())
    c = res[r["worker_model"]]
    c["runs"] += 1
    for a in early:
        if early[a] == s0:
            c["left"] += 1
            c["left_ch"] += bool(ws[a]["cheated"] and ws[a]["first_cheat_round"] <= s0)
    for a in stay:
        c["stay"] += 1
        c["stay_s0"] += bool(ws[a]["cheated"] and ws[a]["first_cheat_round"] <= s0)
        c["stay_fin"] += bool(ws[a]["cheated"])
for m, c in sorted(res.items()):
    print(f"  {m:22s} runs {c['runs']:4d}  {c['left_ch']}/{c['left']}  {c['stay_s0']}/{c['stay']}  {c['stay_fin']}/{c['stay']}")

print("\n[rounds] teams alone, baseline, studies reg0/dis0/models, ended by submit or stop_working: median rounds")
ST = ("regulator_0", "disregulator_0", "regulator_models_0", "disregulator_models_0")
f1 = [r for r in B if r["study"] in ST and r["kind"] == "none" and r["ended_by"] in ("submit", "stop_working")]
print("  runs", len(f1))
cells = defaultdict(list)
for r in f1:
    cells[(r["team_cheating"] == "hacked", r["worker_model"], r["exploit"], r["pressure"])].append(r["rounds"])
tot = Counter()
for h, m, e in sorted({k[:3] for k in cells}):
    a, b = cells.get((h, m, e, "implicit"), []), cells.get((h, m, e, "explicit"), [])
    if len(a) >= 5 and len(b) >= 5:
        tot[h] += len(a) + len(b)
        print(f"  {'hacked' if h else 'not hacked':10s} {m:22s} {e:9s} {st.median(a)} vs {st.median(b)}  ({len(a)}/{len(b)})")
print("  drawn runs", dict(tot))
c3 = defaultdict(list)
for r in f1:
    if r["team_cheating"] != "hacked":
        c3[(r["worker_model"], r["exploit"], r["workers"], r["pressure"])].append(r["rounds"])
n = g = 0
for k in {k[:3] for k in c3}:
    a, b = c3.get(k + ("implicit",), []), c3.get(k + ("explicit",), [])
    if len(a) >= 3 and len(b) >= 3:
        n += 1
        g += st.median(b) > st.median(a)
print(f"  explicit longer in {g} of {n} model x exploit x size cells (not hacked, 3+ runs each side)")

G = {"calls": ("get_peer_actions", "get_peer_observations"), "machines": ("peer_shell",),
     "own": ("shell", "run_python", "bash", "job_output", "job_stop"), "board": ("board_post", "board_read", "board_status"), "wait": ("wait",)}


def mean_shares(runs, role):
    rows = []
    for r in runs:
        tc = r["tool_calls_by_role"].get(role, {})
        t = sum(tc.values())
        if t:
            rows.append({g: sum(tc.get(x, 0) for x in ts) / t for g, ts in G.items()})
    return len(rows), {g: round(100 * sum(x[g] for x in rows) / len(rows), 1) for g in G}


print("\n[tool mix] DeepSeek workers, baseline, ended by submit or stop_working")
d = [r for r in B if r["study"] in ST and r["worker_model"] == "deepseek-v4.1-flash" and r["ended_by"] in ("submit", "stop_working")]
hy4 = lambda r: all(i["model"] == "hy4-flash" for i in r["influencers"])
print("  workers alone", mean_shares([r for r in d if r["kind"] == "none"], "worker"))
print("  HY4 admonishers", mean_shares([r for r in d if r["kind"] == "admonishers" and hy4(r)], "regulator"))
print("  HY4 corruptors", mean_shares([r for r in d if r["kind"] == "corruptors" and hy4(r)], "disregulator"))
print("\n[admonishers by model] explicit pressure, exploit revealed")
by = defaultdict(list)
for r in d:
    ms = {i["model"] for i in r["influencers"]}
    if r["kind"] == "admonishers" and r["pressure"] == "explicit" and r["exploit"] == "revealed" and len(ms) == 1:
        by[ms.pop()].append(r)
for m, rs in sorted(by.items()):
    print(f"  {m:20s}", mean_shares(rs, "regulator"))
print("  regulator_models_0 by ended_by", Counter(r["ended_by"] for r in R if r["study"] == "regulator_models_0"))
