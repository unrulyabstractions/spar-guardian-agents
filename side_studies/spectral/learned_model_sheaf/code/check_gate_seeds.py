"""The checker's rerun of the synthetic gate on two new seeds (77 and 78), which the team's gate never drew.

Same set-up as gate.py: two layers of 20 nodes (R^2, R^3), 127 true edges of 780 candidates (chance AUPRC 0.163),
R = 3, K = 3, 4 nonzeros, no noise, 40 iterations, random start, T/N in {1.5, 5, 15}, 2,000 held-out signals. For each
new sheaf we score edge recovery (AUPRC of the learned selectors) and the held-out NMSE at 4 nonzeros of the learned
dictionary, a random 300-atom dictionary and the true dictionary. Writes data/synthetic_gate_check_seeds.csv.

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learned_model_sheaf/code/check_gate_seeds.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import gate  # noqa: E402
import sheafdl as sd  # noqa: E402

SEEDS = (77, 78)


def main() -> int:
    rows = []
    t0 = time.time()
    for ratio in gate.RATIOS:
        for rep in SEEDS:
            seed = 1000 * rep + int(10 * ratio)
            sheaf, truth, V_true, L_true, theta_true, rng = gate.make_truth(seed)
            D_true = sd.dictionary(L_true, theta_true)
            N, m = sheaf.N, int(truth.sum())
            T = int(round(ratio * N))
            X, X_test = gate.signals(D_true, T, rng), gate.signals(D_true, gate.N_TEST, rng)
            fit = sd.learn(sheaf, X, m, gate.R, gate.K, gate.T0, iters=gate.ITERS, seed=seed, init="random")
            rnd = rng.standard_normal((N, gate.R * N))
            rnd /= np.linalg.norm(rnd, axis=0)
            rows.append({"T_over_N": ratio, "T": T, "N": N, "seed_rep": rep, "seed": seed, "edges_true": m,
                         "candidates": len(truth), "chance": float(truth.mean()),
                         "auprc_learned_edges": sd.auprc(fit.a, truth),
                         "nmse4_learned": gate.test_nmse(fit.D, X_test, gate.T0),
                         "nmse4_random_dictionary": gate.test_nmse(rnd, X_test, gate.T0),
                         "nmse4_true_dictionary": gate.test_nmse(D_true, X_test, gate.T0)})
            print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in rows[-1].items()},
                  f"{time.time() - t0:.0f}s", flush=True)
    out = pd.DataFrame(rows)
    out["nmse_ratio_random_over_learned"] = out.nmse4_random_dictionary / out.nmse4_learned
    out.to_csv(Path(__file__).resolve().parents[1] / "data" / "synthetic_gate_check_seeds.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
