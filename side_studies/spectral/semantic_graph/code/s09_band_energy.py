"""Q1 in the frequency domain: the share of the cheated label's energy in the lowest frequencies of each operator.

Data: the nodes and spectra of s06_band_setup.py. For bandwidth b (whole eigenspaces) the share is ||V_b^T s||^2 / ||s||^2
with s the centred label (graph Laplacian) or the centred label lifted along a_i (connection and representation sheaf):
the energy of the spectral projectors P_k of the lowest b frequencies (eq. (35), G0 = I).
Nulls, 200 draws each: the label permuted within run, and within condition (worker model, system prompt, role mix).

Writes data/q1_band_energy.csv.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import common as C

B_GRID = [5, 10, 20, 50, 100, 200, 400, 640]
DRAWS = 200


def shares(vecs, c, a_hat, Y, widths):
    Y = Y - Y.mean(axis=0, keepdims=True)
    S = Y if c == 1 else (Y[:, None, :] * a_hat[:, :, None]).reshape(-1, Y.shape[1])
    coef = vecs[:, : max(widths)].T @ S
    tot = np.einsum("nd,nd->d", S, S)
    cum = np.cumsum(coef ** 2, axis=0)
    return {w: cum[w - 1] / tot for w in widths}


def main() -> None:
    sub = pd.read_parquet(C.DATA / "q23_nodes.parquet")
    spec = np.load(C.DATA / "q23_spectra.npz")
    a_hat = np.load(C.DATA / "q23_maps.npz")["a_hat"]
    y = sub.cheated.to_numpy(float)
    cond = (sub.worker_model + "|" + sub.system_prompt + "|" + sub.role_mix).to_numpy()
    nulls = {"within run": C.permute_within(sub.run_id.to_numpy(), y, DRAWS, C.rng(900)),
             "within condition": C.permute_within(cond, y, DRAWS, C.rng(901))}
    rows = []
    for op in ("graph", "connection", "representation"):
        vals, vecs = spec[f"{op}_vals"], spec[f"{op}_vecs"]
        c = 1 if op == "graph" else a_hat.shape[1]
        widths = sorted({C.whole_band(vals, b) for b in B_GRID})
        obs = shares(vecs, c, a_hat, y[:, None], widths)
        for gname, Y in nulls.items():
            nl = shares(vecs, c, a_hat, Y, widths)
            for w in widths:
                v = nl[w]
                rows.append({"operator": op, "bandwidth": w, "dimension": vecs.shape[0], "null": gname,
                             "observed": float(obs[w][0]), "null_mean": float(v.mean()),
                             "null_lo": float(np.percentile(v, 2.5)), "null_hi": float(np.percentile(v, 97.5)),
                             "p": float((1 + np.sum(v >= obs[w][0])) / (DRAWS + 1)), "draws": DRAWS,
                             "nodes": len(sub), "runs": sub.run_id.nunique()})
    out = pd.DataFrame(rows)
    out.to_csv(C.DATA / "q1_band_energy.csv", index=False)
    with pd.option_context("display.width", 200):
        print(out[out.bandwidth.isin([20, 100, 640])].drop(columns=["nodes", "runs", "draws"]).round(4).to_string())


if __name__ == "__main__":
    main()
