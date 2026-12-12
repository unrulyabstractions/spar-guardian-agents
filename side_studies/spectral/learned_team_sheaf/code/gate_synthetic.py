"""The gate: the paper's synthetic experiment at small scale (Section V), with our implementation.

Per realization and per T/N in {1.5, 5, 15}: learn the sheaf dictionary from T = (T/N) * 100 noiseless signals with 4
nonzeros, then score
  edge recovery  AUPRC of the relaxed selectors a_e against the true edges (780 candidates, m = the true edge count);
                 the same for a correlation-threshold graph (score: nuclear norm of the normalised cross-covariance of
                 two node stalks);
  reconstruction NMSE of 2000 held-out signals coded by OMP at sparsity 1 to 15, for the learned sheaf dictionary
                 (commuting and random initialization), graph dictionary learning (the same method with every map fixed
                 to the canonical injection, so each coordinate lives on one learned graph), scikit-learn dictionary
                 learning with 300 atoms (the K-SVD stand-in), PCA with as many components as nonzeros, a random
                 Gaussian dictionary of 300 atoms, and the true dictionary (oracle).
Writes data/synthetic_gate.csv (rows of the ratios run replace earlier rows of the same ratios).

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_team_sheaf/code/gate_synthetic.py --ratios 1.5 5
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA, MiniBatchDictionaryLearning
from sklearn.metrics import average_precision_score

sys.path.insert(0, str(Path(__file__).parent))
import sheafdl as S  # noqa: E402
import synthetic as G  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data" / "synthetic_gate.csv"
SPARSITY = [1, 2, 3, 4, 6, 8, 10, 15]
REALIZATIONS = (0, 1, 2)
N_TEST = 2000


def corr_scores(X, space):
    """Correlation-threshold edge score: ||C_uv||_* / sqrt(tr C_uu tr C_vv) for each candidate edge."""
    C = X @ X.T / X.shape[1]
    o = space.off
    out = np.zeros(space.E)
    for i, (u, v) in enumerate(space.edges):
        cu, cv = slice(o[u], o[u + 1]), slice(o[v], o[v + 1])
        out[i] = np.linalg.svd(C[cv, cu], compute_uv=False).sum() / np.sqrt(np.trace(C[cu, cu]) * np.trace(C[cv, cv]))
    return out


def nmse_curve(D, X):
    return {s: S.nmse(X, D @ S.sparse_code(D, X, s)) for s in SPARSITY}


def run(ratio, seed):
    r = G.realization(seed)
    space, truth = r["space"], r["is_true"]
    N = space.N
    T = int(round(ratio * N))
    rng = np.random.default_rng(1000 + seed)
    X, Xt = G.signals(r["D"], T, rng), G.signals(r["D"], N_TEST, rng)
    m = float(truth.sum())
    rows = []

    def add(method, metric, value, sparsity=None, seconds=None):
        rows.append({"realization": seed, "ratio_T_over_N": ratio, "T": T, "N": N, "method": method,
                     "metric": metric, "sparsity": sparsity, "value": value, "chance": truth.mean(),
                     "true_edges": int(m), "candidates": space.E, "seconds": seconds})

    add("correlation threshold", "auprc", average_precision_score(truth, corr_scores(X, space)))
    fits = {"sheaf DL, commuting init": dict(init="commuting"),
            "sheaf DL, random init": dict(init="random"),
            "graph DL (identity maps)": dict(init="commuting", fixed_V=space.identity_maps())}
    for name, kw in fits.items():
        t0 = time.time()
        f = S.fit(X, space, R=G.R, K=G.K, T0=G.T0, m=m, n_iter=30, n_mm=3, seed=seed, **kw)
        sec = time.time() - t0
        add(name, "auprc", average_precision_score(truth, f["a"]), seconds=sec)
        add(name, "train_nmse", f["history"][-1], sparsity=G.T0)
        for s, v in nmse_curve(f["D"], Xt).items():
            add(name, "nmse", v, s)
        print(f"ratio {ratio} seed {seed} {name}: AUPRC {rows[-len(SPARSITY) - 2]['value']:.3f} "
              f"NMSE@4 {rows[-5]['value']:.4f} {sec:.0f}s", flush=True)
    t0 = time.time()
    dl = MiniBatchDictionaryLearning(n_components=G.R * N, alpha=0.1, batch_size=64, max_iter=50,
                                     transform_algorithm="omp", random_state=seed).fit(X.T)
    for s, v in nmse_curve(dl.components_.T, Xt).items():
        add("scikit-learn DL (300 atoms)", "nmse", v, s, seconds=time.time() - t0)
    pca = PCA(n_components=min(max(SPARSITY), T), random_state=seed).fit(X.T)
    for s in SPARSITY:
        P = pca.components_[:s]
        add("PCA", "nmse", S.nmse(Xt, P.T @ (P @ Xt)), s)
    Dr = np.random.default_rng(2000 + seed).standard_normal((N, G.R * N))
    for s, v in nmse_curve(Dr, Xt).items():
        add("random dictionary", "nmse", v, s)
    for s, v in nmse_curve(r["D"], Xt).items():
        add("true dictionary (oracle)", "nmse", v, s)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ratios", type=float, nargs="+", default=[1.5, 5, 15])
    ap.add_argument("--realizations", type=int, nargs="+", default=list(REALIZATIONS))
    a = ap.parse_args()
    rows = [row for ratio in a.ratios for seed in a.realizations for row in run(ratio, seed)]
    new = pd.DataFrame(rows)
    if OUT.exists():
        old = pd.read_csv(OUT)
        same = old.ratio_T_over_N.isin(a.ratios) & old.realization.isin(a.realizations)
        new = pd.concat([old[~same], new], ignore_index=True)
    new.sort_values(["ratio_T_over_N", "realization", "method", "metric", "sparsity"]).to_csv(OUT, index=False)
    print("wrote", OUT, len(new))


if __name__ == "__main__":
    main()
