"""Batches for the full labelling pass and the double-coded sample (fixed seed, so the split can be rebuilt).

    python3 make_batches.py <root>      reads <root>/packets_manifest.json, writes <root>/batches/*.json and <root>/jobs.json
"""
import json, random, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(sys.argv[1]); DEV = Path(sys.argv[2])
SEED, SAMPLE, MAX_RUNS, MAX_CHARS = 20261209, 150, 6, 190000
metas = json.load(open(ROOT / "packets_manifest.json"))
dev = {r for f in sorted(DEV.glob("dev_*.json")) for r in json.load(open(f))}
rng = random.Random(SEED)
cells = defaultdict(list)
for m in sorted(metas, key=lambda m: m["run"]):
    if m["run"] not in dev:
        cells[(m["worker_model"], m["setting"], m["facts"]["handin_source"])].append(m["run"])
for k in cells:
    rng.shuffle(cells[k])
sample, order = [], sorted(cells)
while len(sample) < SAMPLE:              # one run from every cell in turn, so rare cells are covered first
    took = False
    for k in order:
        if cells[k] and len(sample) < SAMPLE:
            sample.append(cells[k].pop()); took = True
    if not took:
        break
chars = {m["run"]: m["chars"] for m in metas}
def batches(runs):
    out, cur, size = [], [], 0
    for r in sorted(runs, key=lambda r: -chars[r]):
        if cur and (len(cur) >= MAX_RUNS or size + chars[r] > MAX_CHARS):
            out.append(cur); cur, size = [], 0
        cur.append(r); size += chars[r]
    return out + ([cur] if cur else [])
(ROOT / "batches").mkdir(exist_ok=True)
jobs = []
rest = [m["run"] for m in metas if m["run"] not in set(sample)]
for name, runs, passes in (("s", sample, ("full_a", "rel_b")), ("r", rest, ("full_a",))):
    bs = batches(runs)
    for i, b in enumerate(bs):
        json.dump(b, open(ROOT / "batches" / f"{name}_{i:03d}.json", "w"), indent=1)   # a plain list, as the coders are told
    for p in passes:
        jobs += [{"pass": p, "file": f"{name}_{i:03d}.json", "n": len(b)} for i, b in enumerate(bs)]
    print(name, "runs", len(runs), "batches", len(bs), "chars", sum(chars[r] for r in runs), "largest batch", max(sum(chars[r] for r in b) for b in bs))
jobs.sort(key=lambda j: (j["file"][0] != "s", j["pass"] != "full_a"))   # the sample first: pass a, then pass b, then the rest
json.dump({"sample": sample, "jobs": jobs, "seed": SEED, "dev_excluded_from_sample": sorted(dev)}, open(ROOT / "jobs.json", "w"), indent=1)
print("jobs", len(jobs), "| sample cells covered", len({k for k in order}), "| dev runs in the full pass:", len(dev & set(rest)))
