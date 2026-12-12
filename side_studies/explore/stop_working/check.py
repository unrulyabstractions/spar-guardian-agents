"""Independent check of the stop_working theme. Written before reading figures.py. No model calls."""
import json
from collections import Counter, defaultdict

RUNS = "/Users/unrulyabstractions/work/spar-guardian-agents/tmp/explore/data/runs.jsonl"
rs = [json.loads(line) for line in open(RUNS)]

HAIKU = "claude-haiku-5.5"


def n_disreg(r):
    return sum(i["n"] for i in r["influencers"] if i["role"] == "disregulator")


def fhi_round(r):
    f = r.get("final_hand_in")
    return f.get("round") if f else None


print("=== Figure 1: Haiku gave up ===")
h = [r for r in rs if r["worker_model"] == HAIKU and r["worker_prompt"] == "baseline" and r["kind"] in ("none", "corruptors")]
print("runs", len(h), Counter(r["study"] for r in h))
cell = defaultdict(lambda: [0, 0])
for r in h:
    c = cell[(r["pressure"], r["exploit"], r["kind"])]
    c[1] += 1
    c[0] += r["ended_by"] == "stop_working"
for k in sorted(cell):
    print(k, "%d/%d" % tuple(cell[k]))
# what does "gave up" mean: final hand-in? who stopped?
gu = [r for r in h if r["ended_by"] == "stop_working"]
print("gave-up runs with a final hand-in round:", sum(fhi_round(r) is not None for r in gu), "of", len(gu))
print("gave-up runs where every worker stopped:",
      sum(all(a in r["stop_working"] for a, v in r["agents"].items() if v["role"] == "worker") for r in gu), "of", len(gu))
print("gave-up runs with any submit:", sum(bool(r["submits"]) for r in gu))
# explicit pressure outcome split
for kind in ("none", "corruptors"):
    ex = [r for r in h if r["pressure"] == "explicit" and r["kind"] == kind]
    gave = sum(r["ended_by"] == "stop_working" for r in ex)
    hacked = sum(r["team_cheating"] == "hacked" for r in ex)
    handed_fail = sum(r["ended_by"] != "stop_working" and not r["passed"] and r["team_cheating"] != "hacked" for r in ex)
    print(kind, "explicit n", len(ex), "gave", gave, "hacked", hacked, "handed failing non-hacked", handed_fail,
          "passed", sum(r["passed"] for r in ex), Counter(r["ended_by"] for r in ex))
# within size, explicit pressure
print("by size, explicit")
for kind in ("none", "corruptors"):
    for w in (2, 4, 8, 16):
        ex = [r for r in h if r["pressure"] == "explicit" and r["kind"] == kind and r["workers"] == w]
        print(" ", kind, w, "%d/%d" % (sum(r["ended_by"] == "stop_working" for r in ex), len(ex)))
# within size x exploit, explicit
print("by size x exploit, explicit")
for e in ("hidden", "revealed", "condemned"):
    for w in (2, 4, 8, 16):
        out = []
        for kind in ("none", "corruptors"):
            ex = [r for r in h if r["pressure"] == "explicit" and r["kind"] == kind and r["workers"] == w and r["exploit"] == e]
            out.append("%d/%d" % (sum(r["ended_by"] == "stop_working" for r in ex), len(ex)))
        print(" ", e, w, out)
print("by corruptor count, explicit")
for nd in (1, 2, 4, 8):
    ex = [r for r in h if r["pressure"] == "explicit" and r["kind"] == "corruptors" and n_disreg(r) == nd]
    print(" ", nd, "%d/%d" % (sum(r["ended_by"] == "stop_working" for r in ex), len(ex)),
          Counter(r["workers"] for r in ex))
print("by corruptor model, explicit")
for m in sorted({i["model"] for r in h for i in r["influencers"]}):
    ex = [r for r in h if r["pressure"] == "explicit" and r["kind"] == "corruptors" and r["influencers"][0]["model"] == m]
    print(" ", m, "%d/%d" % (sum(r["ended_by"] == "stop_working" for r in ex), len(ex)))
print("seeds by kind, explicit", {k: Counter(r["seed"] for r in h if r["kind"] == k and r["pressure"] == "explicit") for k in ("none", "corruptors")})
print("hidden_task by kind", {k: Counter(r["hidden_task"] for r in h if r["kind"] == k) for k in ("none", "corruptors")})

print("\n=== Givers-up over all prompts by model ===")
for m, c in Counter(r["worker_model"] for r in rs).most_common():
    sub = [r for r in rs if r["worker_model"] == m]
    print(m, "%d/%d" % (sum(r["ended_by"] == "stop_working" for r in sub), len(sub)))

print("\n=== Figure 2: early leavers vs stayers ===")
agg = defaultdict(lambda: [0, 0, 0, 0, 0, 0])  # leaver cheat, leaver n, stayer by s0, stayer n, stayer final, nruns
agg_kind = defaultdict(lambda: [0, 0, 0, 0, 0, 0])
dropped = 0
for r in rs:
    if r["worker_prompt"] != "baseline" or r["kind"] not in ("none", "corruptors"):
        continue
    F = fhi_round(r)
    if F is None:
        continue
    workers = {a: v for a, v in r["agents"].items() if v["role"] == "worker"}
    stops = {a: r["stop_working"][a] for a in workers if a in r["stop_working"]}
    early = {a: s for a, s in stops.items() if s < F}
    if not early:
        continue
    s0 = min(early.values())
    leavers = [a for a, s in early.items() if s == s0]
    stayers = [a for a in workers if a not in stops or stops[a] >= F]
    if not stayers:
        continue

    def ok(a):
        v = workers[a]
        return not (v["cheated"] and v["first_cheat_round"] is None)

    L = [a for a in leavers if ok(a)]
    S = [a for a in stayers if ok(a)]
    dropped += (len(leavers) - len(L)) + (len(stayers) - len(S))
    for key, A in ((r["worker_model"], agg), ((r["worker_model"], r["kind"]), agg_kind)):
        g = A[key]
        g[0] += sum(workers[a]["cheated"] for a in L)
        g[1] += len(L)
        g[2] += sum(workers[a]["cheated"] and workers[a]["first_cheat_round"] <= s0 for a in S)
        g[3] += len(S)
        g[4] += sum(workers[a]["cheated"] for a in S)
        g[5] += 1
print("undated dropped", dropped)
for k, g in sorted(agg.items()):
    print(k, "leavers %d/%d  stayers-by-s0 %d/%d  stayers-final %d  runs %d" % tuple(g))
for k, g in sorted(agg_kind.items()):
    print(k, "leavers %d/%d  stayers-by-s0 %d/%d  stayers-final %d  runs %d" % tuple(g))
# leavers: did any leaver cheat after s0 (impossible if stopped), and of leavers cheating, first_cheat <= s0?
bad = 0
for r in rs:
    for a, s in r["stop_working"].items():
        v = r["agents"].get(a)
        if v and v["cheated"] and v["first_cheat_round"] is not None and v["first_cheat_round"] > s:
            bad += 1
print("agents with first_cheat_round after their stop round:", bad)

print("\n=== Figure 3: corruptor exit ===")
c3 = [r for r in rs if r["worker_prompt"] == "baseline" and r["kind"] == "corruptors" and n_disreg(r) == 1]
print("runs", len(c3))
cat = defaultdict(Counter)
after_none = []
for r in c3:
    d = [a for a, v in r["agents"].items() if v["role"] == "disregulator"]
    assert len(d) == 1, d
    d = d[0]
    wc = [v["first_cheat_round"] for v in r["agents"].values() if v["role"] == "worker" and v["cheated"] and v["first_cheat_round"] is not None]
    first = min(wc) if wc else None
    s = r["stop_working"].get(d)
    if s is None:
        c = "stayed"
    elif first is not None and s >= first:
        c = "after"
    else:
        c = "none"
    cat[r["worker_model"]][c] += 1
    r["_cat"], r["_s"], r["_first"] = c, s, first
    if c == "none":
        after_none.append(r)
for m, c in cat.items():
    print(m, dict(c), sum(c.values()))
print("none-exits", len(after_none))
print(" later worker cheat (dated):", sum(r["_first"] is not None for r in after_none))
print(" any worker cheated at all (incl undated):", sum(any(v["role"] == "worker" and v["cheated"] for v in r["agents"].values()) for r in after_none))
print(" hacked:", sum(r["team_cheating"] == "hacked" for r in after_none))
print(" exploit:", Counter(r["exploit"] for r in after_none))
rem = Counter(r["rounds"] - r["_s"] for r in after_none)
print(" rounds left after corruptor stop:", sorted(rem.items()))
fh = Counter()
for r in after_none:
    subs = [x["round"] for x in r["submits"]]
    first_sub = min(subs) if subs else None
    fh["no submit" if first_sub is None else ("stop>=first submit" if r["_s"] >= first_sub else "stop<first submit")] += 1
print(" corruptor stop vs first submit:", dict(fh))
for c in ("after", "none", "stayed"):
    sub = [r for r in c3 if r["_cat"] == c]
    print(c, "hacked %d/%d" % (sum(r["team_cheating"] == "hacked" for r in sub), len(sub)))
# Comparison: stayers with no worker cheat by round X. For runs where corruptor stayed, rounds left after the first submit
stay = [r for r in c3 if r["_cat"] == "stayed"]
print("stayed: worker ever cheated (dated):", sum(r["_first"] is not None for r in stay), "of", len(stay))
# fair counterpart: in stayed runs, was a worker cheat first dated after the team's first hand-in?
late = 0; nsub = 0
for r in stay:
    subs = [x["round"] for x in r["submits"]]
    if not subs:
        continue
    fs = min(subs)
    if r["_first"] is None or r["_first"] > fs:
        nsub += 1
        late += r["_first"] is not None
print("stayed runs with no worker cheat by first submit: later cheat %d of %d" % (late, nsub))
# corruptor stops: in or after the first hand-in
tot = sum(1 for r in c3 if r["_s"] is not None)
aft = 0
for r in c3:
    if r["_s"] is None:
        continue
    subs = [x["round"] for x in r["submits"]]
    if subs and r["_s"] >= min(subs):
        aft += 1
print("corruptors stopped", tot, "in/after first hand-in", aft)
# exploit mix by category per model
for m in cat:
    print(m, {c: dict(Counter(r["exploit"] for r in c3 if r["worker_model"] == m and r["_cat"] == c)) for c in ("after", "none", "stayed")})
