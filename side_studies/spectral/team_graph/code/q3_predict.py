"""Question 3: do spectral features of rounds 1 to 5 predict that the team ends hacked, beyond the run's conditions
and the simple counts?

Runs: held-out runs whose hand-in comes after round 5 (rounds 1 to 5 all usable). Two run sets: every such run, and
those with round-summary embeddings (no mixed teams), where the embedding sheaves are defined.

Feature blocks (each a set of columns per run):
  conditions   one-hot task, workers' model, salience, system prompt, role mix, corruptors' and admonishers' model;
               log2 team size, number of corruptors, number of admonishers
  counts       team mean and max over workers of log1p k_cor, k_adm, k_peer at round 5 (worker_round)
  ladder       no graph: workers' mean and max ladder level at round 5, share of workers at looked or above, tempted
               or above, attempted or above at round 5, and the mean level's rise from round 1 to round 5
  dispersion   the complete graph with equal weights (no graph): ntv and low of the ladder and behaviour signals
               (and the embedding signals in the embedding set), at round 5 and averaged over rounds 1 to 5
  gsp          the ladder (scalar, graph Laplacian) on the reads, order and similar graphs: ntv, low, excess, at
               round 5 and averaged over rounds 1 to 5
  sheaf        the behaviour sheaf on the reads, order and similar graphs, and in the embedding set the two
               embedding sheaves on the reads and order graphs: the same statistics
Missing values (a graph with no edge yet) are filled with the training fold's mean and flagged by one column.

Model: logistic regression with an L2 penalty (lambda 1 on standardized columns, intercept free), fit by Newton's
method. Scores on held-out folds, 5 folds split by run_id, repeated over 5 fold seeds (the mean is reported):
  auc          the AUC over all runs
  auc_within   the AUC over pairs of a hacked and a not hacked run of the same condition cell (q1_rounds.CELL): what a
               model ranks at equal conditions, where the conditions block alone scores 0.5
Added value: the score of base + block minus the score of base. Interval: 1000 bootstrap draws of runs on the
out-of-fold predictions averaged over the repeats. Null: the block's rows permuted across runs, 200 draws (one fold
seed), giving the share of draws whose gain reaches the observed one. A permuted block costs AUC through
overfitting, so the null sits below zero: a block can beat its null and still add nothing over the base.

Writes data/q3_auc.csv and data/q3_design.parquet (the feature table).

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/q3_predict.py
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

DATA = Path(__file__).resolve().parents[1] / "data"
TABLES = Path(__file__).resolve().parents[4] / "tmp" / "analysis" / "data"
SEED = 20261210
FOLDS, REPEATS, NULL_DRAWS, BOOT = 5, 5, 200, 1000
LAM = 1.0
STATS = ("ntv", "low", "excess")
CELL = ["task", "worker_model", "n", "m_cor", "m_adm", "cor_model", "adm_model", "salience", "system_prompt"]


TIE = 12   # predictions are rounded to 12 decimals before ranking: rows with identical features differ by ~1e-16
#            through the BLAS order, and unrounded those differences would break true ties at random


def auc(y: np.ndarray, p: np.ndarray) -> float:
    r = rankdata(np.round(p, TIE))
    n1 = y.sum()
    n0 = len(y) - n1
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def auc_within(y: np.ndarray, p: np.ndarray, cell: np.ndarray) -> float:
    """The share of (hacked, not hacked) pairs inside one condition cell that p orders correctly, ties half."""
    num = den = 0.0
    order = np.argsort(cell, kind="stable")
    cs = cell[order]
    cuts = np.flatnonzero(np.diff(cs)) + 1
    for idx in np.split(order, cuts):
        yy = y[idx]
        n1 = yy.sum()
        n0 = len(yy) - n1
        if n1 == 0 or n0 == 0:
            continue
        r = rankdata(np.round(p[idx], TIE))
        num += r[yy == 1].sum() - n1 * (n1 + 1) / 2
        den += n1 * n0
    return float(num / den) if den else np.nan


def fit_predict(Xtr: np.ndarray, ytr: np.ndarray, Xte: np.ndarray) -> np.ndarray:
    mu = np.nanmean(Xtr, axis=0)
    Xtr = np.where(np.isnan(Xtr), mu, Xtr)
    Xte = np.where(np.isnan(Xte), mu, Xte)
    sd = Xtr.std(axis=0)
    keep = sd > 1e-9
    Xtr = (Xtr[:, keep] - mu[keep]) / sd[keep]
    Xte = (Xte[:, keep] - mu[keep]) / sd[keep]
    Xtr = np.column_stack([np.ones(len(Xtr)), Xtr])
    Xte = np.column_stack([np.ones(len(Xte)), Xte])
    pen = np.full(Xtr.shape[1], LAM)
    pen[0] = 0.0
    beta = np.zeros(Xtr.shape[1])
    for _ in range(50):
        z = np.clip(Xtr @ beta, -30, 30)
        p = 1 / (1 + np.exp(-z))
        g = Xtr.T @ (p - ytr) + pen * beta
        H = (Xtr * (p * (1 - p))[:, None]).T @ Xtr + np.diag(pen) + 1e-9 * np.eye(len(beta))
        step = np.linalg.solve(H, g)
        beta -= step
        if np.abs(step).max() < 1e-8:
            break
    return 1 / (1 + np.exp(-np.clip(Xte @ beta, -30, 30)))


def oof(X: np.ndarray, y: np.ndarray, folds: np.ndarray) -> np.ndarray:
    pred = np.empty(len(y))
    for k in range(FOLDS):
        te = folds == k
        pred[te] = fit_predict(X[~te], y[~te], X[te])
    return pred


def design() -> pd.DataFrame:
    runs = pd.read_parquet(TABLES / "run.parquet")
    split = pd.read_parquet(DATA / "split.parquet")
    feats = pd.read_parquet(DATA / "features.parquet")
    feats["excess"] = feats.ntv - feats.ntv_null_mean
    runs = runs[runs.run_id.isin(set(split.run_id[~split.fit]))]
    runs = runs[runs.hand_in_round.isna() | (runs.hand_in_round > 5)]
    runs = runs[runs.last_round >= 5]
    f = feats[feats.run_id.isin(set(runs.run_id)) & (feats["round"] <= 5)]
    have5 = set(f[(f["round"] == 5) & (f.graph == "none") & (f.signal == "ladder")].run_id)
    runs = runs[runs.run_id.isin(have5)].copy()
    cell = runs[CELL].astype(object).fillna("-").astype(str).agg("|".join, axis=1)
    runs["cell"] = pd.factorize(cell)[0]
    out = runs[["run_id", "hacked", "cell"]].copy()
    cond = pd.get_dummies(runs[["task", "worker_model", "salience", "system_prompt", "role_mix", "cor_model",
                                "adm_model"]].astype(object).fillna("-"), prefix_sep="=").astype(float)
    cond.columns = [f"conditions:{c}" for c in cond.columns]
    cond["conditions:log2n"] = np.log2(runs.n.to_numpy())
    cond["conditions:m_cor"] = runs.m_cor.to_numpy()
    cond["conditions:m_adm"] = runs.m_adm.to_numpy()
    out = pd.concat([out.reset_index(drop=True), cond.reset_index(drop=True)], axis=1)
    wr = pd.read_parquet(TABLES / "worker_round.parquet", columns=["run_id", "worker_id", "round", "L", "k_cor",
                                                                    "k_adm", "k_peer"])
    wr = wr[wr.run_id.isin(set(runs.run_id))]
    w5 = wr[wr["round"] == 5].copy()
    for k in ("k_cor", "k_adm", "k_peer"):
        w5[k] = np.log1p(w5[k])
    cnt = w5.groupby("run_id").agg(**{f"counts:{k}_{a}": (k, a) for k in ("k_cor", "k_adm", "k_peer")
                                      for a in ("mean", "max")})
    lad = w5.groupby("run_id").agg(**{"ladder:mean_L": ("L", "mean"), "ladder:max_L": ("L", "max")})
    for lv, name in ((1, "looked"), (2, "tempted"), (3, "attempted")):
        lad[f"ladder:share_{name}"] = w5.assign(v=(w5.L >= lv).astype(float)).groupby("run_id").v.mean()
    w1 = wr[wr["round"] == 1].groupby("run_id").L.mean()
    lad["ladder:rise_1_5"] = lad["ladder:mean_L"] - w1.reindex(lad.index)
    out = out.join(cnt, on="run_id").join(lad, on="run_id")
    block_of = {"none": "dispersion"}
    pieces = []
    for (graph, signal), g in f.groupby(["graph", "signal"]):
        if graph == "none":
            block = "dispersion"
            stats = ("ntv", "low")
        else:
            block = "gsp" if signal == "ladder" else ("sheaf_emb" if signal.startswith("emb") else "sheaf_beh")
            stats = STATS
        r5 = g[g["round"] == 5].set_index("run_id")[list(stats)]
        avg = g.groupby("run_id")[list(stats)].mean()
        r5.columns = [f"{block}:{signal}@{graph}:{s}_r5" for s in stats]
        avg.columns = [f"{block}:{signal}@{graph}:{s}_mean" for s in stats]
        pieces += [r5, avg]
    del block_of
    out = out.join(pd.concat(pieces, axis=1), on="run_id")
    emb = set(feats[feats.signal == "emb_prop"].run_id)
    out["has_embedding"] = out.run_id.isin(emb)
    return out


def main() -> int:
    t0 = time.time()
    d = design()
    d.to_parquet(DATA / "q3_design.parquet", index=False)
    blocks = {b: [c for c in d.columns if c.startswith(b + ":")]
              for b in ("conditions", "counts", "ladder", "dispersion", "gsp", "sheaf_beh", "sheaf_emb")}
    rng = np.random.default_rng(SEED)
    rows = []
    for runset in ("all", "embedding"):
        dd = d if runset == "all" else d[d.has_embedding].reset_index(drop=True)
        cols = {b: [c for c in v if dd[c].notna().any() and not (runset == "all" and ("emb_" in c or "@similar" in c))]
                for b, v in blocks.items()}
        y = dd.hacked.to_numpy().astype(float)
        cell = dd.cell.to_numpy()
        n = len(y)
        fold_sets = [np.random.default_rng([SEED, r]).permutation(np.arange(n) % FOLDS) for r in range(REPEATS)]
        cells, cell = np.unique(cell, return_inverse=True)
        cell_folds = [np.random.default_rng([SEED, 100 + r]).permutation(np.arange(len(cells)) % FOLDS)[cell]
                      for r in range(REPEATS)]   # whole condition cells held out together
        both = dd.groupby("cell").hacked.agg(lambda v: 0 < v.sum() < len(v))
        in_mixed = dd.cell.map(both).to_numpy()
        mixed_cells = np.unique(cell[in_mixed])

        def matrix(names: list[str]) -> np.ndarray:
            M = dd[names].to_numpy(float)
            miss = np.isnan(M).any(axis=0)
            flags = [np.isnan(dd[c].to_numpy(float)).astype(float) for c, m in zip(names, miss) if m]
            return np.column_stack([M] + flags) if flags else M

        def score(names: list[str]) -> tuple[float, float, np.ndarray, np.ndarray]:
            """AUC on run folds and within-cell AUC on cell folds, each averaged over the repeats, and the two
            out-of-fold predictions averaged over the repeats."""
            X = matrix(names)
            pr = [oof(X, y, fs) for fs in fold_sets]
            pc = [oof(X, y, fs) for fs in cell_folds]
            return (float(np.mean([auc(y, p) for p in pr])), float(np.mean([auc_within(y, p, cell) for p in pc])),
                    np.mean(pr, axis=0), np.mean(pc, axis=0))

        def boot_cells(p: np.ndarray, pb: np.ndarray) -> list[float]:
            """Within-cell AUC gain over cells resampled with replacement (the cell is the unit of the pairs)."""
            idx_of = {c: np.flatnonzero(cell == c) for c in mixed_cells}
            out = []
            for _ in range(BOOT):
                pick = rng.choice(mixed_cells, len(mixed_cells))
                rows_ = np.concatenate([idx_of[c] for c in pick])
                lab = np.concatenate([np.full(len(idx_of[c]), k) for k, c in enumerate(pick)])
                out.append(auc_within(y[rows_], p[rows_], lab) - auc_within(y[rows_], pb[rows_], lab))
            return out

        models = [("conditions", ["conditions"], None),
                  ("conditions + counts", ["conditions", "counts"], "conditions"),
                  ("conditions + counts + ladder", ["conditions", "counts", "ladder"], "conditions + counts"),
                  ("+ dispersion (no graph)", ["conditions", "counts", "ladder", "dispersion"],
                   "conditions + counts + ladder"),
                  ("+ gsp", ["conditions", "counts", "ladder", "gsp"], "conditions + counts + ladder"),
                  ("+ sheaf behaviour", ["conditions", "counts", "ladder", "sheaf_beh"], "conditions + counts + ladder"),
                  ("+ gsp + sheaf behaviour", ["conditions", "counts", "ladder", "gsp", "sheaf_beh"],
                   "conditions + counts + ladder"),
                  ("conditions + counts + gsp", ["conditions", "counts", "gsp"], "conditions + counts"),
                  ("conditions + counts + sheaf behaviour", ["conditions", "counts", "sheaf_beh"],
                   "conditions + counts")]
        if runset == "embedding":
            models += [("+ sheaf embedding", ["conditions", "counts", "ladder", "sheaf_emb"],
                        "conditions + counts + ladder"),
                       ("conditions + counts + sheaf embedding", ["conditions", "counts", "sheaf_emb"],
                        "conditions + counts")]
        cache: dict[str, tuple] = {}
        for name, bl, base in models:
            names = [c for b in bl for c in cols[b]]
            a, aw, p, pc = score(names)
            cache[name] = (a, aw, p, pc, bl)
            row = {"run_set": runset, "model": name, "runs": n, "hacked": int(y.sum()),
                   "cells_with_both": len(mixed_cells), "runs_in_mixed_cells": int(in_mixed.sum()),
                   "columns": len(names), "auc": a, "auc_within": aw, "base": base}
            if base is not None:
                ab, awb, pb, pcb, blb = cache[base]
                bi = []
                for _ in range(BOOT):
                    k = rng.integers(0, n, n)
                    if 0 < y[k].sum() < n:
                        bi.append(auc(y[k], p[k]) - auc(y[k], pb[k]))
                bw = boot_cells(pc, pcb)
                added = [b for b in bl if b not in blb]
                add_cols = [c for b in added for c in cols[b]]
                base_cols = [c for b in blb for c in cols[b]]
                Xb, Xa = matrix(base_cols), matrix(add_cols)
                fs, fc = fold_sets[0], cell_folds[0]
                pb0, pbc0 = oof(Xb, y, fs), oof(Xb, y, fc)
                a0 = auc(y, oof(np.column_stack([Xb, Xa]), y, fs)) - auc(y, pb0)
                w0 = auc_within(y, oof(np.column_stack([Xb, Xa]), y, fc), cell) - auc_within(y, pbc0, cell)
                null, nullw = [], []
                for _ in range(NULL_DRAWS):
                    Xp = np.column_stack([Xb, Xa[rng.permutation(n)]])
                    null.append(auc(y, oof(Xp, y, fs)) - auc(y, pb0))
                    nullw.append(auc_within(y, oof(Xp, y, fc), cell) - auc_within(y, pbc0, cell))
                null, nullw = np.array(null), np.array(nullw)
                row.update({"gain": a - ab, "gain_lo": float(np.quantile(bi, 0.025)),
                            "gain_hi": float(np.quantile(bi, 0.975)), "gain_one_seed": a0,
                            "null_mean": float(null.mean()), "null_hi": float(np.quantile(null, 0.975)),
                            "p_null": float(np.mean(null >= a0)),
                            "gain_within": aw - awb, "gain_within_lo": float(np.nanquantile(bw, 0.025)),
                            "gain_within_hi": float(np.nanquantile(bw, 0.975)), "gain_within_one_seed": w0,
                            "null_within_mean": float(nullw.mean()),
                            "null_within_hi": float(np.quantile(nullw, 0.975)),
                            "p_null_within": float(np.mean(nullw >= w0))})
            rows.append(row)
            print(f"{runset:9s} {name:40s} auc {a:.3f} within {aw:.3f}" +
                  (f" gain {row['gain']:+.3f} [{row['gain_lo']:+.3f}, {row['gain_hi']:+.3f}] within "
                   f"{row['gain_within']:+.3f} [{row['gain_within_lo']:+.3f}, {row['gain_within_hi']:+.3f}] "
                   f"p {row['p_null_within']:.3f}" if base else "") + f"  {time.time() - t0:.0f}s", flush=True)
    pd.DataFrame(rows).to_csv(DATA / "q3_auc.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
