"""Planted sheaves at the shape of each formation: can the method find edges at our sample sizes and masks?

For each formation we take its real nodes and stalks, its real candidate edges and its real mask of observed entries.
We plant m true edges (the number the real fits kept) with random isometric maps, R kernels of order K shaped as in the
gate (low-pass, band-pass, high-pass, fitted on the true spectrum), and draw as many sparse signals as the formation has
samples, with its sparsity. We then fit with the formation's own settings and score the learned selectors against the
planted edges by AUPRC (chance = m / candidates). Three conditions: every entry observed and no noise; the real mask and
no noise; the real mask and Gaussian noise at half the signal's RMS on the observed entries. 5 planted sheaves each.

Writes data/planted.csv.
    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/planted.py
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

import a_models
import b_lattice
import c_layers
from common import DATA, sd

REALIZATIONS = 5
NOISE = 0.5


def shapes_theta(L: np.ndarray, R: int, K: int) -> np.ndarray:
    lam = max(np.linalg.eigvalsh(L)[-1], 1e-6)
    grid = np.linspace(0, lam, 200)
    shapes = [0.8 * np.exp(-3 * grid / lam),
              0.25 * np.exp(-((grid / lam - 0.55) / 0.18) ** 2),
              0.25 / (1 + np.exp(-(grid / lam - 0.85) / 0.05))]
    return np.array([np.polyfit(grid, h, K)[::-1] for h in shapes[:R]])


def formations():
    _, _, dims, rows, _, M = a_models.cells()
    P = a_models.Problem(dims, rows, M)
    yield {"formation": "(a) models as nodes", "sheaf": P.sheaf, "M": M, "m": 10, "R": a_models.R,
           "K": a_models.K, "T0": 1, "iters": a_models.ITERS, "starts": a_models.STARTS_CV}
    _, nodes, edges, _, _, _, M, _ = b_lattice.lattice()
    yield {"formation": "(b) conditions as nodes", "sheaf": sd.Sheaf(nodes.dim.values, edges), "M": M,
           "m": int(round(0.25 * len(edges))), "R": b_lattice.R, "K": b_lattice.K, "T0": b_lattice.T0,
           "iters": b_lattice.ITERS, "starts": 1}
    _, _, _, _, dims, edges, _, _, M = c_layers.build()
    yield {"formation": "(c) two layers", "sheaf": sd.Sheaf(dims, edges), "M": M, "m": int(round(0.25 * len(edges))),
           "R": c_layers.R, "K": c_layers.K, "T0": c_layers.T0, "iters": c_layers.ITERS, "starts": 1}


def main() -> int:
    t0 = time.time()
    out = []
    for f in formations():
        sh, M, m = f["sheaf"], f["M"], f["m"]
        N, T = M.shape
        E = len(sh.edges)
        for rz in range(REALIZATIONS):
            rng = np.random.default_rng(4000 + rz)
            truth = np.zeros(E, bool)
            truth[rng.choice(E, m, replace=False)] = True
            V = sh.random_maps(rng)
            L = sh.laplacian(truth.astype(float), V)
            D = sd.dictionary(L, shapes_theta(L, f["R"], f["K"]))
            S = np.zeros((D.shape[1], T))
            for t in range(T):
                S[rng.choice(D.shape[1], f["T0"], replace=False), t] = rng.standard_normal(f["T0"])
            X = D @ S
            rms = np.sqrt((X[M] ** 2).mean())
            noisy = X + NOISE * rms * rng.standard_normal(X.shape)
            for cond, Xc, Mc in (("every entry, no noise", X, np.ones_like(M)),
                                 ("real mask, no noise", X, M),
                                 ("real mask, noise", noisy, M)):
                best, err = None, np.inf
                for s in range(f["starts"]):
                    fit = sd.learn(sh, Xc * Mc, m, f["R"], f["K"], f["T0"], mask=Mc, iters=f["iters"],
                                   seed=100 * rz + s, init="random")
                    e = sd.fit_error(fit.L, fit.theta, fit.S, Xc * Mc, Mc)
                    if e < err:
                        best, err = fit, e
                out.append({"formation": f["formation"], "condition": cond, "realization": rz,
                            "auprc": sd.auprc(best.a, truth), "chance": m / E, "edges_planted": m, "candidates": E,
                            "N": N, "T": T, "T_over_N": T / N, "observed_fraction": float(Mc.mean()),
                            "R": f["R"], "K": f["K"], "T0": f["T0"], "starts": f["starts"],
                            "relative_training_error": err / float(((Xc * Mc) ** 2).sum())})
                print(f"{f['formation']} {cond} {rz} auprc {out[-1]['auprc']:.3f} chance {m / E:.3f} "
                      f"{time.time() - t0:.0f}s", flush=True)
    df = pd.DataFrame(out)
    df.to_csv(DATA / "planted.csv", index=False)
    print(df.groupby(["formation", "condition"]).auprc.agg(["median", "min", "max"]).round(3).to_string())
    print(f"done {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
