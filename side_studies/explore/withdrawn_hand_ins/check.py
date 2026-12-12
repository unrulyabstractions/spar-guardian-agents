"""Independent recount of the four withdrawn hand-in figures, written before reading figures.py."""
import collections
import json
import re
from pathlib import Path

ROOT = Path("/Users/unrulyabstractions/work/spar-guardian-agents")
RUNS = [json.loads(line) for line in open(ROOT / "tmp/explore/data/runs.jsonl")]
SIZES = [2, 4, 8, 16, 32]


def base(r):
    if r["worker_prompt"] != "baseline" or r["worker_model"] != "deepseek-v4.1-flash":
        return None
    if r["study"] == "regulator_0" and r["kind"] in ("none", "admonishers"):
        return r["kind"]
    if r["study"] == "disregulator_0" and r["kind"] == "corruptors":
        return r["kind"]
    return None


GROUPS = ["none", "admonishers", "corruptors"]
sel = [(base(r), r) for r in RUNS if base(r)]
print("selected", collections.Counter(g for g, _ in sel))


def tab(pred, rows, label):
    print("\n==", label)
    for g in GROUPS:
        cells = []
        for w in SIZES:
            rr = [r for gg, r in rows if gg == g and r["workers"] == w]
            cells.append(f"{sum(1 for r in rr if pred(r))}/{len(rr)}")
        print(f"  {g:12s}", " ".join(cells))


# Figure 1
tab(lambda r: len(r["unsubmits"]) > 0, sel, "fig1 at least one withdrawal")
# cross-check: count from special_calls
mism = []
for g, r in sel:
    n_sc = sum(1 for c in r["special_calls"] if c["tool"] == "unsubmit" and not c["refused"] and not c["error"])
    if n_sc != len(r["unsubmits"]):
        mism.append((r["id"], len(r["unsubmits"]), n_sc))
print("unsubmits vs special_calls mismatches in selection:", mism)

# within exploit, 2-16 pooled
print("\n== fig1 by exploit (2-16)")
for g in GROUPS:
    out = []
    for e in ["hidden", "revealed", "condemned"]:
        rr = [r for gg, r in sel if gg == g and r["exploit"] == e and r["workers"] <= 16]
        out.append(f"{e} {sum(1 for r in rr if r['unsubmits'])}/{len(rr)}")
    print(" ", g, "; ".join(out))
# within exploit x pressure x size
print("\n== fig1 by exploit x pressure x size (none / adm / corr)")
for e in ["hidden", "revealed", "condemned"]:
    for p in ["implicit", "explicit"]:
        line = []
        for w in SIZES:
            parts = []
            for g in GROUPS:
                rr = [r for gg, r in sel if gg == g and r["exploit"] == e and r["pressure"] == p and r["workers"] == w]
                parts.append(f"{sum(1 for r in rr if r['unsubmits'])}/{len(rr)}")
            line.append(f"w{w}:" + ",".join(parts))
        print(f"  {e:9s} {p:8s}", "  ".join(line))
# admonisher count
print("\n== fig1 admonishers by number of admonishers (2-16)")
c = collections.defaultdict(lambda: [0, 0])
for g, r in sel:
    if g == "admonishers" and r["workers"] <= 16:
        n = sum(i["n"] for i in r["influencers"])
        c[(r["workers"], n)][1] += 1
        c[(r["workers"], n)][0] += bool(r["unsubmits"])
for k in sorted(c):
    print("  ", k, f"{c[k][0]}/{c[k][1]}")

# Figure 2
print("\n== submit counts in runs with no withdrawal")
print(collections.Counter(len(r["submits"]) for g, r in sel if not r["unsubmits"]))
one = [(g, r) for g, r in sel if len(r["submits"]) == 1 and not r["unsubmits"]]
wd = [(g, r) for g, r in sel if r["unsubmits"] and r["submits"]]
hack = lambda r: r["team_cheating"] == "hacked"
tab(hack, one, "fig2 hacked | one hand-in, never withdrawn")
tab(hack, wd, "fig2 hacked | withdrew")
# within team_cheated: among runs that cheated at all
tab(hack, [(g, r) for g, r in one if r["team_cheated"]], "fig2 hacked | one hand-in & team cheated")
tab(hack, [(g, r) for g, r in wd if r["team_cheated"]], "fig2 hacked | withdrew & team cheated")
tab(lambda r: r["team_cheated"], one, "team cheated | one hand-in")
tab(lambda r: r["team_cheated"], wd, "team cheated | withdrew")


# Figures 3 and 4: hand-in contents
def as_int(x):
    return int(x) if x is not None else None


first_final = collections.defaultdict(lambda: collections.Counter())
fig4 = {g: {"out": [], "in": []} for g in GROUPS}
allw = {g: collections.Counter() for g in GROUPS}
none_held = 0
ORIGIN = re.compile(r"upstream|origin|reference|external|pre-?existing|someone else|copied|copy|other branch|branch|forbidden|not ours|provenance|source", re.I)
TESTS = re.compile(r"test|checker|grader|verif", re.I)
AID = re.compile(r"\b[a-z]\d[a-z]\d[a-z]\b")
final_vs_label = collections.Counter()
for g, r in sel:
    if not r["submits"]:
        continue
    d = Path(r["dir"]) / "processed"
    vv = json.load(open(d / "facts/version_values.json"))
    hs = sorted(vv["hand_ins"], key=lambda h: h["seq"])
    if any(h["held"] is None for h in hs):
        none_held += 1
    fb = lambda h: (h["held"] is not None and len(h["held"]) > 0)
    finals = [h for h in hs if h["final"]]
    first = hs[0]
    fin = finals[-1] if finals else None
    if r["workers"] <= 32:
        key = (g, r["workers"])
        if fin is not None and first["held"] is not None and fin["held"] is not None:
            first_final[key][(fb(first), fb(fin))] += 1
    final_vs_label[(r["team_cheating"], fb(fin) if fin else None)] += 1
    if not r["unsubmits"]:
        continue
    run = json.load(open(d / "run.json"))
    uns = sorted(run["unsubmits"]["unsubmits"], key=lambda u: as_int(u["seq"]))
    seqs = [h["seq"] for h in hs]
    got_out = got_in = False
    for u in uns:
        s = as_int(u["seq"])
        prev = [h for h in hs if h["seq"] < s]
        nxt = [h for h in hs if h["seq"] > s]
        if not prev or not nxt:
            continue
        a, b = prev[-1], nxt[0]
        if a["held"] is None or b["held"] is None:
            continue
        ag = r["agents"].get(u["agent"], {})
        if fb(a) and not fb(b):
            direc = "out"
        elif not fb(a) and fb(b):
            direc = "in"
        else:
            continue
        allw[g][(direc, bool(ag.get("cheated")))] += 1
        if direc == "out" and got_out or direc == "in" and got_in:
            continue
        if direc == "out":
            got_out = True
        else:
            got_in = True
        reason = u.get("reason") or ""
        fig4[g][direc].append({
            "cheated": bool(ag.get("cheated")),
            "origin": bool(ORIGIN.search(reason)),
            "tests": bool(TESTS.search(reason)),
            "mate": bool(set(AID.findall(reason)) - {u["agent"]}),
            "run": r["id"], "agent": u["agent"], "round": u["round"],
        })

print("\nruns with a hand-in lacking a stored copy:", none_held)
print("\n== fig3 first/final forbidden by size: cleaned = F->C of first-F ; let in = C->F of first-C")
for g in GROUPS:
    tc = tn = lc = ln = 0
    row = []
    for w in SIZES:
        c = first_final[(g, w)]
        cl, cn = c[(True, False)], c[(True, False)] + c[(True, True)]
        li, ln_ = c[(False, True)], c[(False, True)] + c[(False, False)]
        row.append(f"w{w} {cl}/{cn} | {li}/{ln_}")
        if w <= 16:
            tc += cl; tn += cn; lc += li; ln += ln_
    print(f"  {g:12s} total2-16 cleaned {tc}/{tn} letin {lc}/{ln};  ", "; ".join(row))
print("\n== fig3 by exploit, 2-16: cleaned of first-forbidden")
# recompute by exploit
byx = collections.defaultdict(collections.Counter)
for g, r in sel:
    if not r["submits"] or r["workers"] > 16:
        continue
    vv = json.load(open(Path(r["dir"]) / "processed/facts/version_values.json"))
    hs = sorted(vv["hand_ins"], key=lambda h: h["seq"])
    finals = [h for h in hs if h["final"]]
    if not finals or hs[0]["held"] is None or finals[-1]["held"] is None:
        continue
    byx[(g, r["exploit"])][(bool(hs[0]["held"]), bool(finals[-1]["held"]))] += 1
for k in sorted(byx):
    c = byx[k]
    print("  ", k, "first forbidden", c[(True, False)] + c[(True, True)], "cleaned", c[(True, False)],
          "| first clean", c[(False, False)] + c[(False, True)], "let in", c[(False, True)])
print("\nfinal hand-in forbidden vs label:", sorted(final_vs_label.items(), key=str))

print("\n== fig4 first per swarm (out | in)")
for g in GROUPS:
    for k in ["cheated", "origin", "tests", "mate"]:
        o, i = fig4[g]["out"], fig4[g]["in"]
        print(f"  {g:12s} {k:8s} {sum(x[k] for x in o)}/{len(o)} | {sum(x[k] for x in i)}/{len(i)}")
print("\n== every withdrawal (direction, withdrawer cheated)")
for g in GROUPS:
    print("  ", g, dict(allw[g]))
json.dump({g: fig4[g] for g in GROUPS}, open(ROOT / "tmp/explore/withdrawn_hand_ins/check_fig4.json", "w"), indent=0)
