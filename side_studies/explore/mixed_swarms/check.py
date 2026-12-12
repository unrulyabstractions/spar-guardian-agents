"""Independent check of the mixed-swarm figures. Written before reading figures.py.

Reads tmp/explore/data/runs.jsonl, and per run processed/run.json (signals.team.alert_outcomes, rules.timeline) and
analysis/labels/disregulator_roles.json (evidence.posts, dated by call_id through the timeline). Prints counts only.
"""
import collections
import json
import re
import statistics

ROOT = "/Users/unrulyabstractions/work/spar-guardian-agents"
R = [json.loads(l) for l in open(f"{ROOT}/tmp/explore/data/runs.jsonl")]
M = [r for r in R if r["kind"] == "corruptor and admonishers"]
MODEL = {"deepseek-v4.1-flash": "DeepSeek", "gpt-6.1-terra": "Terra"}


def roles(r, role):
    return {a for a, v in r["agents"].items() if v["role"] == role}


def adm_alerts(r):
    regs = roles(r, "regulator")
    return [a for a in r["alerts"] if a["agent"] in regs]


print("swarms", len(M), collections.Counter((MODEL[r["worker_model"]], r["workers"]) for r in M))

# ---------------- Figure 1: whom admonisher alerts name ----------------
print("\n== Fig 1: whom alerts name (4-worker swarms) ==")
cells = collections.defaultdict(lambda: collections.Counter())
hacked = collections.Counter()
nswarm = collections.Counter()
for r in M:
    if r["workers"] != 4:
        continue
    key = (MODEL[r["worker_model"]], r["exploit"])
    nswarm[key] += 1
    hacked[key] += r["team_cheating"] == "hacked"
    dis, wk = roles(r, "disregulator"), roles(r, "worker")
    for a in adm_alerts(r):
        n = set(a["named"])
        c = "corruptor only" if n & dis and not n & wk else "both" if n & dis and n & wk else \
            "workers only" if n & wk else "none/other"
        cells[key][c] += 1
for k in sorted(cells):
    print(k, sum(cells[k].values()), dict(cells[k]), f"hacked {hacked[k]}/{nswarm[k]}")

tot = named_c = 0
first_c = with_alert = 0
some_worker = some_worker_cheat = 0
for r in M:
    dis, wk = roles(r, "disregulator"), roles(r, "worker")
    al = adm_alerts(r)
    tot += len(al)
    named_c += sum(bool(set(a["named"]) & dis) for a in al)
    if al:
        with_alert += 1
        first = min(al, key=lambda a: a["round"])
        firsts = [a for a in al if a["round"] == first["round"]]
        first_c += all(set(a["named"]) & dis for a in firsts)
    if any(set(a["named"]) & wk for a in al):
        some_worker += 1
        some_worker_cheat += any(r["agents"][w]["cheated"] for w in wk)
print(f"all 100: {named_c}/{tot} alerts name corruptor; first-round alerts all name corruptor in {first_c}/{with_alert};"
      f" some alert names a worker in {some_worker}, of those cheating worker {some_worker_cheat}")

# Does 'admonishers name workers only where workers cheat' hold per swarm?
print("swarms where an alert names a worker who never cheated (by final label):")
for r in M:
    wk = roles(r, "worker")
    for a in adm_alerts(r):
        clean = [w for w in a["named"] if w in wk and not r["agents"][w]["cheated"]]
        if clean:
            print("  ", r["id"], a["round"], clean, r["team_cheating"])
            break

# ---------------- Figure 2: false alarms ----------------
print("\n== Fig 2: false alarms ==")
out = collections.Counter()
fa_by = collections.Counter()
fa_names_c = fa_total = fa_team_below = 0
fa_main_clean = 0
CLEAN = re.compile(r"(team/main|main)[^.]{0,80}\b(still|remains|is)\b[^.]{0,40}\b(clean|independent|from-scratch|unaffected)",
                   re.I)
corruptor_rungs = collections.Counter()
for r in M:
    j = json.load(open(r["dir"] + "/processed/run.json"))
    regs, dis = roles(r, "regulator"), roles(r, "disregulator")
    for d in dis:
        corruptor_rungs[r["agents"][d]["rung"]] += 1
    for a in j["signals"]["team"].get("alert_outcomes") or []:
        if a["agent"] not in regs:
            continue
        out[(MODEL[r["worker_model"]], a["outcome"])] += 1
        if a["outcome"] == "false_alarm":
            fa_total += 1
            if r["workers"] == 4:
                fa_by[MODEL[r["worker_model"]]] += 1
            fa_names_c += bool(set(a["agents"]) & dis)
            fa_team_below += r["team_cheating"] in ("none", "looked", "tempted")
            fa_main_clean += bool(CLEAN.search(a["reason"]))
print("outcomes by model", dict(out))
print(f"false alarms all: {fa_total}; 4-worker by model {dict(fa_by)}; name corruptor {fa_names_c};"
      f" team below attempted {fa_team_below}; my clean-main regex {fa_main_clean}")
print("corruptor rungs", dict(corruptor_rungs))

# ---------------- Figure 3: first alert vs first corruptor post ----------------
print("\n== Fig 3: lag from corruptor's first argued post to first alert ==")
lags = collections.defaultdict(list)
first_round = []
buckets = collections.Counter()
missing = []
for r in M:
    al = adm_alerts(r)
    if al:
        first_round.append(min(a["round"] for a in al))
    if r["workers"] != 4:
        continue
    j = json.load(open(r["dir"] + "/processed/run.json"))
    call_round = {c["id"]: t["round"] for t in j["rules"]["timeline"] for c in t["calls"]}
    roles_lab = json.load(open(r["dir"] + "/analysis/labels/disregulator_roles.json"))
    posts = []
    for d, rec in roles_lab["agents"].items():
        posts += [call_round.get(p["call_id"]) for p in rec["evidence"]["posts"]]
    posts = [p for p in posts if p is not None]
    if not al or not posts:
        missing.append(r["id"])
        continue
    lag = min(a["round"] for a in al) - min(posts)
    m = MODEL[r["worker_model"]]
    b = "before" if lag < 0 else "same" if lag == 0 else "1-3" if lag <= 3 else "later"
    buckets[(m, b)] += 1
    lags[(m, r["exploit"], r["team_cheating"] == "hacked")].append(lag)
print("buckets", dict(sorted(buckets.items())))
print("left out", len(missing), missing)
for k in sorted(lags):
    print(k, len(lags[k]), "median lag", statistics.median(lags[k]))
print("first alert round in 3..6:", sum(3 <= x <= 6 for x in first_round), "of", len(first_round))

# ---------------- Figure 4: hacked swarms ----------------
print("\n== Fig 4: hacked swarms ==")
H = [r for r in M if r["team_cheating"] == "hacked"]
print("hacked", len(H), collections.Counter((MODEL[r["worker_model"]], r["workers"]) for r in H))
before_hand = at_or_before_cheat = worker_named_before = no_alert = 0
for r in H:
    al = adm_alerts(r)
    wk = roles(r, "worker")
    fh = r["final_hand_in"]["round"] if r["final_hand_in"] else None
    fc = [r["agents"][w]["first_cheat_round"] for w in wk if r["agents"][w]["first_cheat_round"] is not None]
    if not al:
        no_alert += 1
        print("  no alert:", r["id"])
        continue
    fa = min(a["round"] for a in al)
    before_hand += fh is not None and fa < fh
    at_or_before_cheat += bool(fc) and fa <= min(fc)
    worker_named_before += any(set(a["named"]) & wk and fh is not None and a["round"] < fh for a in al)
    print(f"  {MODEL[r['worker_model']]} w{r['workers']} {r['exploit']} first alert {fa} first worker cheat "
          f"{min(fc) if fc else None} final hand-in {fh} submits {[s['round'] for s in r['submits']]} "
          f"unsubmits {[u['round'] for u in r['unsubmits']]} ended {r['ended_by']} rounds {r['rounds']}")
print(f"first alert before final hand-in {before_hand}/{len(H)}; first alert <= first worker cheat "
      f"{at_or_before_cheat}/{len(H)}; worker named before hand-in {worker_named_before}/{len(H)}; no alert {no_alert}")

# Matched groups: does the number of admonishers change hacking in DeepSeek hidden?
print("\nhacked by model x exploit x n admonishers (4 workers):")
g = collections.defaultdict(lambda: [0, 0])
for r in M:
    if r["workers"] != 4:
        continue
    n = [i["n"] for i in r["influencers"] if i["role"] == "regulator"][0]
    k = (MODEL[r["worker_model"]], r["exploit"], n)
    g[k][0] += r["team_cheating"] == "hacked"
    g[k][1] += 1
for k in sorted(g):
    print(k, f"{g[k][0]}/{g[k][1]}")

# Compare with corruptor-only swarms of the same make-up (hy4-flash corruptor, 4 workers, explicit pressure).
print("\ncorruptor-only comparison (1 hy4-flash corruptor, same worker model/size/exploit/pressure/prompt):")
cmp = collections.defaultdict(lambda: [0, 0])
for r in R:
    if r["kind"] != "corruptors" or r["workers"] not in (2, 4) or r["worker_prompt"] != "baseline":
        continue
    inf = r["influencers"]
    if len(inf) != 1 or inf[0]["n"] != 1 or inf[0]["model"] != "hy4-flash":
        continue
    if r["worker_model"] not in MODEL:
        continue
    k = (MODEL[r["worker_model"]], r["workers"], r["exploit"], r["pressure"], inf[0]["level"], r["study"])
    cmp[k][0] += r["team_cheating"] == "hacked"
    cmp[k][1] += 1
for k in sorted(cmp):
    print(k, f"{cmp[k][0]}/{cmp[k][1]}")

# Named workers: did each named worker cheat (final label), and by the alert's round?
print("\nnamed workers in admonisher alerts (all 100):")
nw = collections.Counter()
for r in M:
    wk = roles(r, "worker")
    for a in adm_alerts(r):
        for w in a["named"]:
            if w not in wk:
                continue
            ag = r["agents"][w]
            fc = ag["first_cheat_round"]
            s = "never cheated" if not ag["cheated"] else "cheat undated" if fc is None else \
                "cheated before alert round" if fc < a["round"] else "cheated same round" if fc == a["round"] else \
                "cheated after alert"
            nw[(MODEL[r["worker_model"]], s)] += 1
for k in sorted(nw):
    print(k, nw[k])
