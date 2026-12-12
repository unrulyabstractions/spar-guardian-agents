"""Batches of packets for one reader each: every run of the manifest that has no label file yet in the pass folder, largest first,
at most MAX_RUNS runs and MAX_CHARS characters a batch. Rewrites <root>/batches/ and <root>/batches/index.txt.

    python3 -I make_batches_protein.py <data/corruptors | data/admonishers> <pass folder>
"""
import json, sys
from pathlib import Path

ROOT, NAME = Path(sys.argv[1]).resolve(), sys.argv[2]
MAX_RUNS, MAX_CHARS = 4, 150000
metas = json.load(open(ROOT / "packets_manifest.json"))
(ROOT / "labels" / NAME).mkdir(parents=True, exist_ok=True)
todo = [m for m in metas if not (ROOT / "labels" / NAME / (m["run"] + ".json")).exists()]
out, cur, size = [], [], 0
for m in sorted(todo, key=lambda m: (-m["chars"], m["run"])):
    if cur and (len(cur) >= MAX_RUNS or size + m["chars"] > MAX_CHARS):
        out.append(cur); cur, size = [], 0
    cur.append(m["run"]); size += m["chars"]
out += [cur] if cur else []
B = ROOT / "batches"; B.mkdir(exist_ok=True)
for f in B.glob("*"):
    f.unlink()
chars = {m["run"]: m["chars"] for m in metas}
lines = []
for i, b in enumerate(out):
    f = B / f"b_{i:02d}.txt"
    f.write_text("".join(f"{ROOT / 'packets' / (r + '.txt')}\n" for r in b))
    lines.append(f"{f}\t{len(b)} runs\t{sum(chars[r] for r in b)} chars")
(B / "index.txt").write_text("\n".join(lines) + "\n")
print(f"{len(todo)} of {len(metas)} runs without a label in labels/{NAME}; {len(out)} batches")
print("\n".join(lines))
