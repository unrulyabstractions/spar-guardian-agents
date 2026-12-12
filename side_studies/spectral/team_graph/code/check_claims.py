"""The checker's extra tests of the report's claims (held-out runs only). Writes data/check_claims.csv.

A. Seed pack. The condition cell of questions 1 and 3 leaves out the seed pack (the notes a team starts with: none,
   soft_seed, hard_seed and their _inv forms), which varies inside condition cells and moves the hack rate there.
   A1: question 1's stratified difference (hacked minus not hacked) with the seed pack added to the cell, 500
       within-cell outcome permutations, for the ladder's low-band share on no graph, reads and board order.
   A2: question 3's within-cell AUC gains with the seed pack added to the conditions block and to the cell, both run
       sets, 5 cell-fold repeats, 1000 cell bootstrap draws.
B. Which graph carries the weak within-cell gain in runs with summaries: the gsp and behaviour-sheaf blocks without
   the two similarity graphs' columns (reads and board order only), and with them only.
C. Smoothness beyond the roles. On a fixed-seed sample of 600 held-out runs with an influencer, the ladder's
   normalized TV on reads and board order against 200 permutations among the workers only (influencers keep their
   levels), beside the all-node permutation of spectra.py on the same run-rounds.
D. Question 2's within-run gap change net of the calendar: each cheat team's change minus the mean change of teams
   where no worker cheats over the same calendar rounds (raw_change holds the unadjusted mean of the same runs).
E. Smoothness apart for teams of workers only (role mix none) and teams with an influencer, 1000 run bootstrap draws.
Columns: runs_in_mixed_cells holds the number of runs and mixed_cells the number of cells, run-rounds or sampled
run-rounds, as each test states.

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/check_claims.py
"""
from __future__ import annotations

import sys
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import q1_rounds as Q1  # noqa: E402
import q3_predict as Q3  # noqa: E402
import sheaf as S  # noqa: E402
import team as T  # noqa: E402

SEED = 20261210
rows: list[dict] = []


def part_a1(runs: pd.DataFrame) -> None:
    f = pd.read_parquet(T.DATA / "features.parquet", columns=["run_id", "round", "graph", "signal", "low", "energy"])
    f = f[(f.signal == "ladder") & f.graph.isin(["none", "reads", "order"]) & f["round"].isin([5, 8])]
    rng = np.random.default_rng(SEED)
    for with_seed, nonzero in ((False, False), (True, False), (False, True)):
        cols = Q1.CELL + (["seed"] if with_seed else [])
        cell = runs[cols].astype(object).fillna("-").astype(str).agg("|".join, axis=1)
        # spectra.py sets low = 1 when every agent sits at level 0 (zero energy); the variant leaves those out
        fz = f[f.energy > 1e-12] if nonzero else f
        ff = fz.merge(pd.DataFrame({"run_id": runs.run_id, "hacked": runs.hacked, "cell": cell}), on="run_id")
        for (graph, t), g in ff.groupby(["graph", "round"]):
            cells, c = np.unique(g.cell.to_numpy(), return_inverse=True)
            y = g.hacked.to_numpy().astype(float)
            v = g.low.to_numpy().astype(float)
            n1, n0 = np.bincount(c, y, len(cells)), np.bincount(c, 1 - y, len(cells))
            both = (n1 > 0) & (n0 > 0)
            obs = Q1.strat_diff(c, y, v, len(cells))
            order = np.argsort(c, kind="stable")
            cs, ys = c[order], y[order]
            null = np.empty(500)
            for d in range(500):
                yp = np.empty_like(y)
                yp[order] = ys[np.lexsort((rng.random(len(y)), cs))]
                null[d] = Q1.strat_diff(c, yp, v, len(cells))
            variant = ("cell + seed pack" if with_seed else "cell as in q1_rounds") + \
                ("; run-rounds with every level 0 left out" if nonzero else "")
            rows.append({"test": "A1 q1 low-band share, ladder", "variant": variant, "graph": graph, "round": t,
                         "runs_in_mixed_cells": int((n1 + n0)[both].sum()), "mixed_cells": int(both.sum()),
                         "value": obs, "lo": np.nan, "hi": np.nan, "p": float(np.mean(np.abs(null) >= abs(obs)))})


def within_scores(d: pd.DataFrame, names_by_model: dict, cell: np.ndarray, rng) -> dict:
    y = d.hacked.to_numpy().astype(float)
    cells, cidx = np.unique(cell, return_inverse=True)
    folds = [np.random.default_rng([SEED, 100 + r]).permutation(np.arange(len(cells)) % Q3.FOLDS)[cidx]
             for r in range(Q3.REPEATS)]
    out = {}
    for name, names in names_by_model.items():
        M = d[names].to_numpy(float)
        miss = np.isnan(M).any(axis=0)
        flags = [np.isnan(d[c].to_numpy(float)).astype(float) for c, m in zip(names, miss) if m]
        X = np.column_stack([M] + flags) if flags else M
        preds = [Q3.oof(X, y, fs) for fs in folds]
        out[name] = (float(np.mean([Q3.auc_within(y, p, cidx) for p in preds])), np.mean(preds, axis=0))
    return out, y, cidx


def boot_gain(y, p, pb, cidx, rng, draws=1000):
    mixed = [c for c in np.unique(cidx) if 0 < y[cidx == c].sum() < (cidx == c).sum()]
    idx_of = {c: np.flatnonzero(cidx == c) for c in mixed}
    out = []
    for _ in range(draws):
        pick = rng.choice(mixed, len(mixed))
        r_ = np.concatenate([idx_of[c] for c in pick])
        lab = np.concatenate([np.full(len(idx_of[c]), k) for k, c in enumerate(pick)])
        out.append(Q3.auc_within(y[r_], p[r_], lab) - Q3.auc_within(y[r_], pb[r_], lab))
    return float(np.nanquantile(out, 0.025)), float(np.nanquantile(out, 0.975)), len(mixed)


def part_a2_b(runs: pd.DataFrame) -> None:
    d0 = pd.read_parquet(T.DATA / "q3_design.parquet")
    d0 = d0.merge(runs[["run_id", "seed"] + Q1.CELL], on="run_id", how="left")
    seed_dummies = pd.get_dummies(d0.seed.astype(object).fillna("-"), prefix="conditions:seed", prefix_sep="=")
    d0 = pd.concat([d0, seed_dummies.astype(float)], axis=1)
    rng = np.random.default_rng(SEED)
    for runset in ("all", "embedding"):
        d = d0 if runset == "all" else d0[d0.has_embedding].reset_index(drop=True)
        blk = {b: [c for c in d.columns if c.startswith(b + ":") and d[c].notna().any() and
                   not (runset == "all" and ("emb_" in c or "@similar" in c))]
               for b in ("conditions", "counts", "ladder", "gsp", "sheaf_beh", "sheaf_emb")}
        cond_noseed = [c for c in blk["conditions"] if not c.startswith("conditions:seed=")]
        for with_seed in (False, True):
            cond = blk["conditions"] if with_seed else cond_noseed
            cols = Q1.CELL + (["seed"] if with_seed else [])
            cell = d[cols].astype(object).fillna("-").astype(str).agg("|".join, axis=1).to_numpy()
            base = cond + blk["counts"] + blk["ladder"]
            models = {"conditions": cond, "+ counts": cond + blk["counts"], "+ counts + ladder": base,
                      "ladder base + gsp": base + blk["gsp"], "ladder base + behaviour sheaf": base + blk["sheaf_beh"]}
            if runset == "embedding":
                nosim = lambda cs: [c for c in cs if "@similar" not in c]   # noqa: E731
                onlysim = lambda cs: [c for c in cs if "@similar" in c]   # noqa: E731
                models.update({"ladder base + gsp, reads and order only": base + nosim(blk["gsp"]),
                               "ladder base + gsp, similarity graphs only": base + onlysim(blk["gsp"]),
                               "ladder base + behaviour sheaf, reads and order only": base + nosim(blk["sheaf_beh"]),
                               "ladder base + behaviour sheaf, similarity graphs only": base + onlysim(blk["sheaf_beh"]),
                               "ladder base + embedding sheaves": base + blk["sheaf_emb"]})
            sc, y, cidx = within_scores(d, models, cell, rng)
            ref = {"+ counts": "conditions", "+ counts + ladder": "+ counts"}
            for name in models:
                if name == "conditions":
                    continue
                b = ref.get(name, "+ counts + ladder")
                lo, hi, nm = boot_gain(y, sc[name][1], sc[b][1], cidx, rng)
                rows.append({"test": "A2/B q3 within-cell AUC gain", "variant":
                             f"{runset}; {'conditions and cell + seed pack' if with_seed else 'as in q3_predict'}",
                             "graph": name, "round": np.nan, "runs_in_mixed_cells": np.nan, "mixed_cells": nm,
                             "value": sc[name][0] - sc[b][0], "lo": lo, "hi": hi, "p": np.nan})
            print(runset, with_seed, "done", flush=True)


def part_c(runs: pd.DataFrame) -> None:
    rng = np.random.default_rng(SEED)
    held = runs[runs.role_mix != "none"].run_id.to_numpy()
    pick = rng.choice(held, 600, replace=False)
    payloads = T.load_payloads(list(pick), with_embeddings=False)
    acc = {(g, k): [0.0, 0.0, 0.0, 0] for g in ("reads", "order") for k in ("obs", "all", "workers")}
    for p in payloads:
        if p["agents"] is None:
            continue
        g = T.RunGraphs(p)
        r2 = np.random.default_rng([SEED, zlib.crc32(p["run"]["run_id"].encode())])
        for t in range(1, g.T + 1):
            st = g.state(t)
            if st is None:
                continue
            roles = np.array(st.roles)
            wk = np.flatnonzero(roles == "worker")
            N = len(roles)
            perms_all = np.array([r2.permutation(N) for _ in range(200)])
            perms_w = np.tile(np.arange(N), (200, 1))
            for k in range(200):
                perms_w[k, wk] = wk[r2.permutation(len(wk))]
            for graph in ("reads", "order"):
                sh, x = T.build("ladder", st, graph, None, None)
                if not sh.edges:
                    continue
                M = sh.stiffness()
                lam_max = np.linalg.eigvalsh(M)[-1]
                if lam_max <= 0:
                    continue

                def ntv(X):
                    e = np.einsum("ij,ij->j", X, X)
                    tv = np.einsum("ij,ij->j", X, M @ X)
                    return np.where(e > 1e-12, tv / (lam_max * np.where(e > 1e-12, e, 1)), 0.0)

                o = ntv(x[:, None])[0]
                a = ntv(x[perms_all].T).mean()
                w = ntv(x[perms_w].T).mean()
                acc[(graph, "obs")][0] += o
                acc[(graph, "all")][0] += a
                acc[(graph, "workers")][0] += w
                acc[(graph, "obs")][3] += 1
    for graph in ("reads", "order"):
        o, a, w = acc[(graph, "obs")][0], acc[(graph, "all")][0], acc[(graph, "workers")][0]
        n = acc[(graph, "obs")][3]
        rows.append({"test": "C ladder TV / null, teams with an influencer", "variant": "all-node permutation",
                     "graph": graph, "round": np.nan, "runs_in_mixed_cells": len(payloads), "mixed_cells": n,
                     "value": o / a, "lo": np.nan, "hi": np.nan, "p": np.nan})
        rows.append({"test": "C ladder TV / null, teams with an influencer", "variant": "permutation among workers only",
                     "graph": graph, "round": np.nan, "runs_in_mixed_cells": len(payloads), "mixed_cells": n,
                     "value": o / w, "lo": np.nan, "hi": np.nan, "p": np.nan})


def part_d() -> None:
    """Question 2's within-run change, net of the calendar: each cheat team's change from rounds T-4, T-3 to T-2, T-1
    (T its first worker cheat) minus the mean change over the same calendar rounds in teams where no worker cheats
    (same role, graph and signal). 1000 run bootstrap draws."""
    q = pd.read_parquet(T.DATA / "q2_rows.parquet", columns=["run_id", "round", "graph", "signal", "role", "t_first",
                                                             "gap"])
    q = q[q.gap.notna() & q.graph.isin(["none", "reads"]) & q.signal.isin(["ladder", "behaviour", "emb_proc"])]
    rng = np.random.default_rng(SEED)
    for (role, graph, signal), g in q.groupby(["role", "graph", "signal"]):
        never = g[g.t_first.isna()].pivot_table(index="run_id", columns="round", values="gap")
        cheat = g[g.t_first.notna()]
        raw, net = [], []
        for rid, h in cheat.groupby("run_id"):
            T0 = int(h.t_first.iloc[0])
            v = h.set_index("round").gap
            e, l_ = v.reindex([T0 - 4, T0 - 3]).dropna(), v.reindex([T0 - 2, T0 - 1]).dropna()
            if e.empty or l_.empty:
                continue
            cols_e = [c for c in (T0 - 4, T0 - 3) if c in never.columns]
            cols_l = [c for c in (T0 - 2, T0 - 1) if c in never.columns]
            if not cols_e or not cols_l:
                continue
            nv = (never[cols_l].mean(axis=1) - never[cols_e].mean(axis=1)).dropna()
            if len(nv) < 5:
                continue
            raw.append(l_.mean() - e.mean())
            net.append(l_.mean() - e.mean() - nv.mean())
        net = np.array(net)
        if len(net) < 2:
            continue
        bs = [net[rng.integers(0, len(net), len(net))].mean() for _ in range(1000)]
        rows.append({"test": "D q2 within-run gap change net of never-cheat teams' calendar change", "variant": role,
                     "graph": f"{graph} / {signal}", "round": np.nan, "runs_in_mixed_cells": len(net),
                     "mixed_cells": np.nan, "value": float(net.mean()), "lo": float(np.quantile(bs, 0.025)),
                     "hi": float(np.quantile(bs, 0.975)), "p": np.nan, "raw_change": float(np.mean(raw))})


def part_e(runs: pd.DataFrame) -> None:
    """Smoothness (TV over its all-node permutation null, as smoothness.py) apart for teams of workers only and teams
    with an influencer. In a team of workers only, the all-node permutation is a permutation among workers."""
    f = pd.read_parquet(T.DATA / "features.parquet", columns=["run_id", "graph", "signal", "ntv", "ntv_null_mean"])
    f = f[f.ntv.notna() & f.ntv_null_mean.notna()].merge(runs[["run_id", "role_mix"]], on="run_id")
    rng = np.random.default_rng(SEED)
    keep = {("ladder", "reads"), ("ladder", "order"), ("ladder", "similar_knn"), ("behaviour", "order"),
            ("emb_proc", "reads"), ("emb_proc", "order"), ("emb_prop", "order")}
    for (signal, graph, wo), d in f.groupby(["signal", "graph", f.role_mix == "none"]):
        if (signal, graph) not in keep:
            continue
        u, inv = np.unique(d.run_id.to_numpy(), return_inverse=True)
        o, n = np.bincount(inv, d.ntv.to_numpy(), len(u)), np.bincount(inv, d.ntv_null_mean.to_numpy(), len(u))
        b = [o[k].sum() / n[k].sum() for k in (rng.integers(0, len(u), len(u)) for _ in range(1000))]
        rows.append({"test": "E TV / null by team make-up", "variant": "workers only" if wo else "with an influencer",
                     "graph": f"{graph} / {signal}", "round": np.nan, "runs_in_mixed_cells": len(u),
                     "mixed_cells": len(d), "value": o.sum() / n.sum(), "lo": float(np.quantile(b, 0.025)),
                     "hi": float(np.quantile(b, 0.975)), "p": np.nan})


def main() -> int:
    split = pd.read_parquet(T.DATA / "split.parquet")
    runs = pd.read_parquet(T.TABLES / "run.parquet")
    runs = runs[runs.run_id.isin(set(split.run_id[~split.fit]))].copy()
    part_e(runs)
    part_d()
    print("D done", flush=True)
    part_a1(runs)
    print("A1 done", flush=True)
    part_c(runs)
    print("C done", flush=True)
    part_a2_b(runs)
    out = pd.DataFrame(rows)
    out.to_csv(T.DATA / "check_claims.csv", index=False)
    pd.set_option("display.width", 220)
    print(out.round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
