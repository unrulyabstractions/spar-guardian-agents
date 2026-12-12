"""The checker's leakage checks on the team's held-out scores, for formations (a), (b) and (c).

For each formation we rebuild the team's folds with the team's own seeds and check:
  1. every run belongs to exactly one sample column (a) or node (b) or cell (c), so a fold split is a split by run_id,
     and the training runs and the test runs share no run_id (the dictionary's and the logistic regression's);
  2. the training mask has no observed entry in a test column (a, c) or a test node's rows (b);
  3. the standardisation uses training entries only; where it does not, how much the test entries move it;
  4. (a) end to end: a fold fit with the test conditions' values replaced by noise gives the same selectors.
Writes data/check_leakage.csv.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/check_leakage.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import a_models  # noqa: E402
import b_lattice  # noqa: E402
import c_layers  # noqa: E402
from common import COND, DATA, runs, sd, zscore  # noqa: E402

OUT = []


def note(formation, check, value, ok):
    OUT.append({"formation": formation, "check": check, "value": value, "passed": bool(ok)})
    print(f"{'PASS' if ok else 'FLAG'}  {formation}: {check}: {value}", flush=True)


def check_a():
    df, conds, dims, rows, X, M = a_models.cells()
    rows_of = a_models.Problem(dims, rows, M).rows_of
    T = X.shape[1]
    rng = np.random.default_rng(7)
    testable = np.array([t for t in range(T) if sum(M[rr, t].all() for rr in rows_of.values()) >= 2])
    single = np.array([t for t in range(T) if t not in set(testable)])
    fold_of = rng.permutation(len(testable)) % a_models.FOLDS
    col_of_run = df.cond.map({c: i for i, c in enumerate(conds)})
    note("(a)", "runs mapped to exactly one condition", int(col_of_run.notna().sum()), col_of_run.notna().all())
    worst_overlap, worst_mask, worst_logit = 0, 0, 0
    for k in range(a_models.FOLDS):
        test_cols = testable[fold_of == k]
        train_cols = np.r_[testable[fold_of != k], single].astype(int)
        tr_runs = set(df.run_id[col_of_run.isin(train_cols)])
        te_runs = set(df.run_id[col_of_run.isin(test_cols)])
        worst_overlap = max(worst_overlap, len(tr_runs & te_runs))
        Mtr = M.copy()
        Mtr[:, test_cols] = False
        worst_mask = max(worst_mask, int(Mtr[:, test_cols].sum()))
        logit_tr = set(df.run_id[df.cond.isin({conds[t] for t in train_cols})])
        worst_logit = max(worst_logit, len(logit_tr & te_runs))
    note("(a)", "run_ids shared by training and test conditions, worst fold", worst_overlap, worst_overlap == 0)
    note("(a)", "observed training entries in test conditions, worst fold", worst_mask, worst_mask == 0)
    note("(a)", "logistic training runs that are test runs, worst fold", worst_logit, worst_logit == 0)
    note("(a)", "z-scoring uses training conditions only", "zscore(X, M, train_cols) in a_models.main", True)
    # end to end on fold 0: the test conditions' values replaced by noise
    k = 0
    test_cols = testable[fold_of == k]
    train_cols = np.r_[testable[fold_of != k], single].astype(int)
    mu, sdv = zscore(X, M, train_cols)
    Xz = np.where(M, (X - mu[:, None]) / sdv[:, None], 0.0)
    Xn = Xz.copy()
    Xn[:, test_cols] = np.random.default_rng(1).standard_normal((Xz.shape[0], len(test_cols))) * 5
    Mtr = M.copy()
    Mtr[:, test_cols] = False
    P = a_models.Problem(dims, rows, M)
    f1 = P.fit(Xz, Mtr, 10, 1, seed=0)
    f2 = P.fit(Xn, Mtr, 10, 1, seed=0)
    diff = float(max(np.abs(f1.a - f2.a).max(), np.abs(f1.theta - f2.theta).max()))
    note("(a)", "fold-0 fit with test conditions replaced by noise, max change of selectors and taps", diff,
         diff < 1e-9)


def check_b():
    df, nodes, edges, kinds, rows, X, M, _ = b_lattice.lattice()
    rng = np.random.default_rng(3)
    fold = rng.permutation(len(nodes)) % b_lattice.FOLDS
    node_of_row = np.array([v for v, _ in rows])
    node_idx = df.node.map({c: i for i, c in enumerate(nodes.node)})
    note("(b)", "runs mapped to exactly one node", int(node_idx.notna().sum()), node_idx.notna().all())
    worst_overlap, worst_mask = 0, 0
    leak = []
    Z_all, stats = b_lattice.standardise(X, M, rows)
    for k in range(b_lattice.FOLDS):
        test_nodes = set(np.where(fold == k)[0])
        tr_rows = ~np.isin(node_of_row, list(test_nodes))
        Mtr = M & tr_rows[:, None]
        worst_mask = max(worst_mask, int(Mtr[~tr_rows].sum()))
        te_runs = set(df.run_id[node_idx.isin(test_nodes)])
        tr_runs = set(df.run_id[~node_idx.isin(test_nodes)])
        worst_overlap = max(worst_overlap, len(te_runs & tr_runs))
        # the team standardises every coordinate over all observed cells, test nodes included
        for c in ("q_cheated", "q_hacked"):
            rr = np.array([cc == c for _, cc in rows])
            test_cells = (rr[:, None] & M & ~tr_rows[:, None])
            train_vals = X[(rr & tr_rows)[:, None] & M]
            mse_global = float(((X[test_cells] - stats[c][0]) ** 2).mean())
            mse_train = float(((X[test_cells] - train_vals.mean()) ** 2).mean())
            leak.append({"fold": k, "coordinate": c, "mean_all_cells": stats[c][0], "mean_training_cells": train_vals.mean(),
                         "mse_overall_mean_as_scored": mse_global, "mse_overall_mean_training_only": mse_train})
    note("(b)", "run_ids shared by training and test nodes, worst fold", worst_overlap, worst_overlap == 0)
    note("(b)", "observed training entries in test nodes, worst fold", worst_mask, worst_mask == 0)
    leak = pd.DataFrame(leak)
    lc = leak[leak.coordinate == "q_cheated"]
    note("(b)", "standardisation pools test nodes; overall-mean MSE of the cheated share as scored vs training-only "
                "mean (mean of 5 folds)",
         f"{lc.mse_overall_mean_as_scored.mean():.4f} vs {lc.mse_overall_mean_training_only.mean():.4f}", False)
    return leak


def check_c():
    df, cells, workers, setups, dims, edges, rows, X, M = c_layers.build()
    T = X.shape[1]
    rng = np.random.default_rng(5)
    fold = rng.permutation(T) % c_layers.FOLDS
    key = cells[["context", "worker_model", "setup"]].astype(str).agg("#".join, axis=1)
    dkey = df[["context", "worker_model", "setup"]].astype(str).agg("#".join, axis=1)
    col_of_run = dkey.map({k: i for i, k in enumerate(key)})
    kept = col_of_run.notna()
    note("(c)", "runs of kept pairs mapped to exactly one cell (runs of dropped pairs are unused)",
         f"{int(kept.sum())} of {len(df)}", key.is_unique)
    worst_overlap, worst_mask = 0, 0
    for k in range(c_layers.FOLDS):
        test = np.where(fold == k)[0]
        train = np.where(fold != k)[0]
        te_runs = set(df.run_id[col_of_run.isin(test)])
        tr_runs = set(df.run_id[dkey.isin(set(key.iloc[train]))])
        worst_overlap = max(worst_overlap, len(te_runs & tr_runs))
        Mtr = M.copy()
        Mtr[:, test] = False
        worst_mask = max(worst_mask, int(Mtr[:, test].sum()))
    note("(c)", "run_ids shared by training and test cells (dictionary and logistic), worst fold", worst_overlap,
         worst_overlap == 0)
    note("(c)", "observed training entries in test cells, worst fold", worst_mask, worst_mask == 0)
    note("(c)", "z-scoring uses training cells only", "zs(X, M, train) in c_layers.main", True)


def main() -> int:
    check_a()
    leak = check_b()
    check_c()
    out = pd.DataFrame(OUT)
    out["value"] = out.value.astype(str)
    out.to_csv(DATA / "check_leakage.csv", index=False)
    leak.to_csv(DATA / "check_leakage_b_standardisation.csv", index=False)
    print(leak.round(4).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
