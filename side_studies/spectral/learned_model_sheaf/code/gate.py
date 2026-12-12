"""The synthetic gate: the paper's two-layer experiment (section V) at small scale, with our own code.

Two layers of 20 nodes, stalks R^2 and R^3 (N = 100). Each layer is a random connected graph with 50 edges; 20 vertical
edges join node i of the first layer to node i of the second and 7 more join random pairs across: 127 true edges of the
780 candidate pairs (chance AUPRC 0.163, the paper's). Maps: SO(2) and SO(3) within the layers, St(3, 2) across.
R = 3 kernels of order K = 3 (a low-pass, a band-pass and a high-pass shape fitted by cubics on the true spectrum),
codes with 4 standard Gaussian nonzeros at random positions, no noise. T/N in {1.5, 5, 15}, three realizations each,
2,000 test signals. Each call writes the parts of the ratios it is given; --combine writes data/synthetic_gate.csv
(one row per realization and method and sparsity) and data/synthetic_gate_auprc.csv and removes the parts.

    P="uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/gate.py"
    $P 1.5 15 & $P 5; wait; $P --combine
"""
from __future__ import annotations

import sys
import time
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import sheafdl as sd  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data"
R, K, T0, N_LAYER = 3, 3, 4, 20
RATIOS = (1.5, 5, 15)
REALIZATIONS = 5
N_TEST = 2000
SPARSITY = (1, 2, 3, 4, 6, 8)
ITERS = 40


def layer_edges(rng, n: int, n_edges: int, base: int) -> set:
    """A random connected graph on n nodes with n_edges edges: a random spanning tree plus random extra edges."""
    order = rng.permutation(n)
    E = {tuple(sorted((base + order[i], base + order[rng.integers(i)]))) for i in range(1, n)}
    pairs = [(base + i, base + j) for i, j in combinations(range(n), 2)]
    while len(E) < n_edges:
        E.add(pairs[rng.integers(len(pairs))])
    return E


def make_truth(seed: int):
    rng = np.random.default_rng(seed)
    dims = np.array([2] * N_LAYER + [3] * N_LAYER)
    true = layer_edges(rng, N_LAYER, 50, 0) | layer_edges(rng, N_LAYER, 50, N_LAYER)
    true |= {(i, N_LAYER + i) for i in range(N_LAYER)}
    while len(true) < 127:
        true.add((int(rng.integers(N_LAYER)), N_LAYER + int(rng.integers(N_LAYER))))
    cand = list(combinations(range(2 * N_LAYER), 2))
    sheaf = sd.Sheaf(dims, cand)
    truth = np.array([tuple(sorted(e)) in true for e in sheaf.edges])
    V = []
    for (u, v) in sheaf.edges:
        if dims[u] == dims[v]:
            V.append(sd.rotation(dims[u], rng))
        else:
            V.append(sd.stiefel(dims[v], dims[u], rng))
    L = sheaf.laplacian(truth.astype(float), V)
    lam = np.linalg.eigvalsh(L)
    grid = np.linspace(0, lam[-1], 200)
    shapes = [0.8 * np.exp(-3 * grid / lam[-1]),
              0.25 * np.exp(-((grid / lam[-1] - 0.55) / 0.18) ** 2),
              0.25 / (1 + np.exp(-(grid / lam[-1] - 0.85) / 0.05))]
    theta = np.array([np.polyfit(grid, h, K)[::-1] for h in shapes])
    return sheaf, truth, V, L, theta, rng


def signals(D: np.ndarray, T: int, rng) -> np.ndarray:
    S = np.zeros((D.shape[1], T))
    for t in range(T):
        S[rng.choice(D.shape[1], T0, replace=False), t] = rng.standard_normal(T0)
    return D @ S


def test_nmse(D: np.ndarray, X: np.ndarray, k: int) -> float:
    return sd.nmse(X, D @ sd.omp(D, X, k))


def main(argv: list[str]) -> int:
    if argv and argv[0] == "--combine":
        parts = sorted(OUT.glob("synthetic_gate_part_*.csv"))
        auc = sorted(OUT.glob("synthetic_gate_auprc_part_*.csv"))
        pd.concat([pd.read_csv(p) for p in parts]).to_csv(OUT / "synthetic_gate.csv", index=False)
        pd.concat([pd.read_csv(p) for p in auc]).to_csv(OUT / "synthetic_gate_auprc.csv", index=False)
        for p in [*parts, *auc]:
            p.unlink()
        return 0
    ratios = [float(x) for x in argv] or list(RATIOS)
    rows, auc_rows = [], []
    for ratio in ratios:
        for rep in range(REALIZATIONS):
            seed = 1000 * rep + int(10 * ratio)
            sheaf, truth, V_true, L_true, theta_true, rng = make_truth(seed)
            D_true = sd.dictionary(L_true, theta_true)
            N, m = sheaf.N, int(truth.sum())
            T = int(round(ratio * N))
            X, X_test = signals(D_true, T, rng), signals(D_true, N_TEST, rng)
            t0 = time.time()
            fits = {
                "sheaf DL, learned edges, random init": sd.learn(sheaf, X, m, R, K, T0, iters=ITERS, seed=seed,
                                                                 init="random", track=(10, ITERS)),
                "sheaf DL, learned edges, commuting init": sd.learn(sheaf, X, m, R, K, T0, iters=ITERS, seed=seed,
                                                                    init="commuting", track=(10, ITERS)),
                "sheaf DL, known edges": sd.learn(sheaf, X, m, R, K, T0, iters=ITERS, seed=seed,
                                                  a0=truth.astype(float), fixed_edges=True),
            }
            dicts = {name: f.D for name, f in fits.items()}
            dicts["true dictionary (oracle)"] = D_true
            dicts["unstructured dictionary (MOD, 300 atoms)"] = sd.mod_learn(X, R * N, T0, iters=ITERS, seed=seed)
            rnd = rng.standard_normal((N, R * N))
            dicts["random dictionary (300 atoms)"] = rnd / np.linalg.norm(rnd, axis=0)
            pca = np.linalg.svd(X - 0, full_matrices=False)[0]
            for name, D in dicts.items():
                for k in SPARSITY:
                    rows.append({"T_over_N": ratio, "T": T, "N": N, "realization": rep, "method": name, "sparsity": k,
                                 "test_nmse": test_nmse(D, X_test, k)})
            for k in SPARSITY:
                P = pca[:, :k]
                rows.append({"T_over_N": ratio, "T": T, "N": N, "realization": rep, "method": f"PCA (rank = sparsity)",
                             "sparsity": k, "test_nmse": sd.nmse(X_test, P @ (P.T @ X_test))})
            for name, f in fits.items():
                if "learned" not in name:
                    continue
                for it, a in zip((10, ITERS), f.a_history):
                    auc_rows.append({"T_over_N": ratio, "T": T, "N": N, "realization": rep, "method": name,
                                     "iteration": it, "auprc": sd.auprc(a, truth),
                                     "chance": float(truth.mean()), "edges_true": m, "candidates": len(truth)})
            print(f"T/N={ratio} rep={rep} {time.time() - t0:.0f}s "
                  + " ".join(f"{r['method'][:28]}:{r['auprc']:.3f}" for r in auc_rows[-4:] if r['iteration'] == ITERS)
                  + " | nmse@4 " + " ".join(f"{r['method'][:20]}={r['test_nmse']:.2e}" for r in rows
                                            if r["sparsity"] == 4 and r["realization"] == rep
                                            and r["T_over_N"] == ratio), flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    tag = "_".join(str(r) for r in ratios)
    pd.DataFrame(rows).to_csv(OUT / f"synthetic_gate_part_{tag}.csv", index=False)
    pd.DataFrame(auc_rows).to_csv(OUT / f"synthetic_gate_auprc_part_{tag}.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
