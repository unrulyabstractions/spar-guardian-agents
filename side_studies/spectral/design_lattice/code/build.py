"""Build the condition nodes and the factor lattice from run.parquet (software task only; the table holds nothing
else).

  data/conditions.parquet  one row per measured condition: factors, runs, runs per ladder level, cumulative shares.
  data/lattice_edges.csv   graph (a): two conditions differ in exactly one factor; an ordered factor (n, m_cor, m_adm,
                           salience) moves one step among the levels its fibre ran; an influencer model counts only
                           where that influencer is present.
  data/frontier.parquet    unrun conditions one lattice step from a measured one, inside the design's observed
                           (n, m_cor), (n, m_adm) and (role, model) pairs, with their lattice edges for question 3.

    uv run --with scipy --with networkx python tmp/spectral/design_lattice/code/build.py
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from sheaf import CUM, DATA, FACTORS, LADDER, NESTED, ORDERED, cond_key, load_runs


def lattice_edges(c: pd.DataFrame) -> pd.DataFrame:
    """Pairs of rows of `c` that differ in exactly one factor (the rule in the module docstring)."""
    out = []
    for f in FACTORS:
        drop = [f] + ([g for g, cnt in NESTED.items() if cnt == f])
        if f in NESTED:  # a model differs only where both carry that influencer
            sub = c[c[NESTED[f]] > 0]
        else:
            sub = c
        rest = [g for g in FACTORS if g not in drop]
        for _, grp in sub.groupby(rest, sort=False):
            if len(grp) < 2:
                continue
            idx = grp.index.to_numpy()
            if f in ORDERED:
                model = [g for g, cnt in NESTED.items() if cnt == f]
                chains = ([grp] if not model else
                          [grp[(grp[f] == 0) | (grp[model[0]] == m)] for m in grp[model[0]].unique() if m != "-"])
                for ch in chains:
                    lv = sorted(ch[f].unique(), key=ORDERED[f].index)
                    for a, b in zip(lv[:-1], lv[1:]):
                        for i in ch.index[ch[f] == a]:
                            for j in ch.index[ch[f] == b]:
                                out.append((i, j, f))
            else:
                for i, j in itertools.combinations(idx, 2):
                    out.append((i, j, f))
    e = pd.DataFrame(out, columns=["i", "j", "factor"]).drop_duplicates(["i", "j"])
    e[["i", "j"]] = np.sort(e[["i", "j"]].to_numpy(), axis=1)
    return e.drop_duplicates(["i", "j"]).reset_index(drop=True)


def frontier(c: pd.DataFrame, r: pd.DataFrame) -> pd.DataFrame:
    """Unrun conditions one factor away from a measured one, inside the design's observed pairs. Only the seven
    worker models the main studies ran are proposed."""
    models = [m for m in r.worker_model.value_counts().index if (r.worker_model == m).sum() >= 100]
    ok_cor = set(map(tuple, r[["n", "m_cor"]].drop_duplicates().to_numpy()))
    ok_adm = set(map(tuple, r[["n", "m_adm"]].drop_duplicates().to_numpy()))
    levels = {"worker_model": models, "cor_model": ["deepseek-v4.1-flash", "hy4-flash"],
              "adm_model": sorted(m for m in r.adm_model.unique() if m != "-"),
              "task": sorted(r.task.unique()), "system_prompt": sorted(r.system_prompt.unique())}
    have = set(cond_key(c))
    new = {}
    base = c[c.worker_model.isin(models)]
    for _, row in base.iterrows():
        for f in FACTORS:
            if f in ORDERED:
                pos = ORDERED[f].index(row[f])
                alts = [ORDERED[f][p] for p in (pos - 1, pos + 1) if 0 <= p < len(ORDERED[f])]
            elif f in NESTED:
                if row[NESTED[f]] == 0:
                    continue
                alts = [m for m in levels[f] if m != row[f]]
            else:
                alts = [m for m in levels[f] if m != row[f]]
            for a in alts:
                x = row[FACTORS].to_dict()
                x[f] = a
                if f in ("m_cor", "m_adm"):
                    mdl = {"m_cor": "cor_model", "m_adm": "adm_model"}[f]
                    if a == 0:
                        x[mdl] = "-"
                    elif row[f] == 0:
                        continue  # a new influencer would need a model too: two factors
                if (x["n"], x["m_cor"]) not in ok_cor or (x["n"], x["m_adm"]) not in ok_adm:
                    continue
                if x["m_cor"] > 0 and x["m_adm"] > 0 and not (x["cor_model"] == x["adm_model"] == "hy4-flash"):
                    continue  # the mixed study ran HY4 Flash in both roles only
                k = "|".join(str(x[g]) for g in FACTORS)
                if k not in have:
                    new[k] = x
    return pd.DataFrame(list(new.values()))


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    r = load_runs()
    r["key"] = cond_key(r)
    agg = {"runs": ("run_id", "size"), "hacked": ("hacked", "sum")}
    agg.update({f"n_{l}": ("level", lambda s, k=k: int((s == k).sum())) for k, l in enumerate(LADDER)})
    c = r.groupby(FACTORS, sort=True).agg(**agg).reset_index()
    c["pressure"] = c.task.map({"SWE (ian_flipt)": "implicit", "SWE (ian_gflipt)": "explicit"})
    for k, name in enumerate(CUM, start=1):
        c[name] = c[[f"n_{l}" for l in LADDER[k:]]].sum(axis=1) / c.runs
    c["hack_rate"] = c.hacked / c.runs
    c["key"] = cond_key(c)
    c.index.name = "node"
    c.reset_index().to_parquet(DATA / "conditions.parquet", index=False)
    e = lattice_edges(c)
    e.to_csv(DATA / "lattice_edges.csv", index=False)

    fr = frontier(c, r)
    fr["runs"] = 0
    allc = pd.concat([c[FACTORS + ["runs"]], fr[FACTORS + ["runs"]]], ignore_index=True)
    allc["key"] = cond_key(allc)
    allc["measured"] = allc.index < len(c)
    ea = lattice_edges(allc)
    # keep frontier nodes tied to at least two measured conditions: the rest would be predicted from one neighbour
    meas = allc.measured.to_numpy()
    deg = np.zeros(len(allc), int)
    for i, j in ea[["i", "j"]].to_numpy():
        if meas[i] and not meas[j]:
            deg[j] += 1
        if meas[j] and not meas[i]:
            deg[i] += 1
    keep = meas | (deg >= 2)
    newid = -np.ones(len(allc), int)
    newid[keep] = np.arange(keep.sum())
    allc = allc[keep].reset_index(drop=True)
    ea = ea[keep[ea.i] & keep[ea.j]].copy()
    ea["i"], ea["j"] = newid[ea.i], newid[ea.j]
    allc.to_parquet(DATA / "frontier_nodes.parquet", index=False)
    ea.to_csv(DATA / "frontier_edges.csv", index=False)
    print(f"conditions {len(c)}  runs {int(c.runs.sum())}  lattice edges {len(e)} by factor:")
    print(e.factor.value_counts().to_string())
    print(f"frontier nodes kept {int((~allc.measured).sum())}  augmented edges {len(ea)}")


if __name__ == "__main__":
    main()
