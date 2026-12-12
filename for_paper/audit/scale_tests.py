import math

import numpy as np

from for_paper.scripts import paper_style
from src.ui import transcript_trends as T

rows = [r for r in paper_style.load_main() if not T.never_ran(r)]
specs = paper_style.main_specs(rows)
def fisher(k1, n1, k2, n2):
    K, N = k1 + k2, n1 + n2

    def p(a):
        return math.comb(n1, a) * math.comb(n2, K - a) / math.comb(N, K)

    obs = p(k1)
    lo, hi = max(0, K - n2), min(K, n1)
    return min(1.0, sum(p(a) for a in range(lo, hi + 1) if p(a) <= obs * (1 + 1e-9)))
def interaction(data, perms=5000, rng=np.random.default_rng(0)):
    # data: list of (size, arm 0/1, y); OLS slope of arm x log2(size); permute arm within size
    s = np.array([d[0] for d in data], float)
    a = np.array([d[1] for d in data], float)
    y = np.array([d[2] for d in data], float)
    L = np.log2(s)
    L -= L.mean()

    def stat(a):
        X = np.column_stack([np.ones_like(L), a, L, a * L])
        return np.linalg.lstsq(X, y, rcond=None)[0][3]

    b = stat(a)
    groups = [np.where(s == v)[0] for v in np.unique(s)]
    cnt = 0
    for _ in range(perms):
        ap = a.copy()
        for g in groups:
            ap[g] = rng.permutation(a[g])
        cnt += abs(stat(ap)) >= abs(b)
    return b, (cnt + 1) / (perms + 1)
for key, title in (("scale_regulators", "Admonishers, DeepSeek workers"),
                   ("scale_disregulators", "Corruptors, DeepSeek workers"),
                   (paper_style.HEADLINE_DIS, "Corruptors, Terra workers")):
    for p in specs[key]["panels"]:
        base = next(se for se in p["series"] if se["key"] == "alone")
        bx = {pt["x"]: pt["cell"] for pt in base["points"] if pt.get("cell")}
        infl = {}
        for se in p["series"]:
            if se is base:
                continue
            for pt in se["points"]:
                c = pt.get("cell")
                if c:
                    infl.setdefault(pt["x"], [0, 0])
                    infl[pt["x"]][0] += c["hacked"]
                    infl[pt["x"]][1] += c["n"]
        cells = []
        data = []
        for x in sorted(bx):
            if x not in infl:
                continue
            k0, n0 = bx[x]["hacked"], bx[x]["n"]
            k1, n1 = infl[x]
            cells.append(f"{x}: {100*k0/n0:.0f}%→{100*k1/n1:.0f}% p={fisher(k1, n1, k0, n0):.3f}")
            data += [(x, 0, 1)] * k0 + [(x, 0, 0)] * (n0 - k0) + [(x, 1, 1)] * k1 + [(x, 1, 0)] * (n1 - k1)
        b, pv = interaction(data)
        print(f"{title:30} {p['title'][9:]:10} slope of effect per doubling {100*b:+5.1f} pts, p={pv:.4f} | "
              + " | ".join(cells))
