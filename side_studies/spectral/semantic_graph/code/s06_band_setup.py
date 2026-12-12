"""The graph and the three operators that Q2 (held-out prediction) and Q3 (sampling) use, with their low spectra.

Nodes: worker agent-rounds with a ladder level, at most PER_RUN drawn per run with a fixed seed from every run of the
subsample that has round embeddings, so every run and condition stays. The full worker graph (14,064 nodes) is too large
for a dense eigendecomposition of its sheaf (56,256 dimensions) and its sparse factorisation ran past ten minutes.
Edges: each node tied to its 10 nearest nodes of other runs in this set by cosine of the round vectors, made undirected
by union, weight the cosine clipped at 0.
Operators (G0 = I):
  graph Laplacian      L = B^T W B on scalar node signals.
  connection sheaf     node stalk R^4 with frame D_i (s04_sheaf.py: local PCA of the node and its 10 nearest
                       agent-rounds of other runs), F_{i<e} = I, F_{j<e} = O_ij (Procrustes of D_i^T D_j), G_e = w_e I.
  representation sheaf the same frames, [L_J]_ij = -w_e D_i^T D_j (Prop. III.2).
A label lifts to the stalks along a_i = D_i^T w / ||D_i^T w||, w the cheated direction fit on runs outside the
subsample (s01_sample.py), and is read out by <a_i, x_i>.

Writes data/q23_nodes.parquet, data/q23_edges.parquet, data/q23_maps.npz, data/q23_spectra.npz.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
import scipy.linalg as la

import common as C
from s03_graphs import knn_across_runs

PER_RUN = 16
K_EIG = 640


def main() -> None:
    t0 = time.time()
    nodes = pd.read_parquet(C.DATA / "agent_round_nodes.parquet")
    work = nodes[(nodes.role == "worker") & nodes.cheated.notna()]
    gen = C.rng(6)
    pick = []
    for _, g in work.groupby("run_id", sort=True):
        idx = g.node.to_numpy()
        pick.extend(sorted(gen.choice(idx, size=min(PER_RUN, len(idx)), replace=False)))
    pick = np.array(pick)
    sub = nodes.set_index("node").loc[pick].reset_index()
    sub.insert(0, "local", np.arange(len(sub)))
    folds = C.run_folds(sub.run_id.to_numpy(), k=5, offset=6)
    sub["fold"] = folds
    x = np.load(C.DATA / "agent_round_vectors.npz")["vectors"][pick]
    idx, sim = knn_across_runs(x, sub.run_id.to_numpy(), C.K_NN)
    rows = np.repeat(np.arange(len(x)), C.K_NN)
    i, j = np.minimum(rows, idx.ravel()), np.maximum(rows, idx.ravel())
    e = pd.DataFrame({"i": i, "j": j, "w": np.clip(sim.ravel(), 0, None).astype(float)})
    e = e[e.i != e.j].groupby(["i", "j"], as_index=False).w.max()
    ei, ej, w = e.i.to_numpy(), e.j.to_numpy(), e.w.to_numpy()
    n, c = len(sub), C.C_STALK
    frames = np.load(C.DATA / "frames_agent_round.npz")["frames"][pick].astype(np.float64)
    a_hat = np.load(C.DATA / "lifts.npz")["agent_round_cheated"][pick]
    M, O, S = C.edge_maps(frames, ei, ej)
    print("nodes", n, "runs", sub.run_id.nunique(), "edges", len(e), "cheated share", round(sub.cheated.mean(), 3),
          "folds", np.bincount(folds).tolist())

    Lg = C.graph_laplacian(n, ei, ej, w).toarray()
    Fi, Fj = C.connection_restrictions(O)
    Lc = C.sheaf_laplacian(n, c, ei, ej, w, Fi, Fj).toarray()
    Lr = C.representation_laplacian(n, c, ei, ej, w, M).toarray()
    out = {}
    for name, L in (("graph", Lg), ("connection", Lc), ("representation", Lr)):
        assert np.allclose(L, L.T, atol=1e-10)
        k = min(K_EIG, L.shape[0])
        vals, vecs = la.eigh(L, subset_by_index=[0, k - 1], driver="evr")
        out[f"{name}_vals"], out[f"{name}_vecs"] = vals, vecs
        print(name, "dim", L.shape[0], "lowest", np.round(vals[:3], 6).tolist(), "eig", k, "=", round(vals[-1], 4),
              "kernel (< 1e-8)", int(np.sum(vals < 1e-8)), f"{time.time() - t0:.0f}s")
    sub.to_parquet(C.DATA / "q23_nodes.parquet", index=False)
    e.to_parquet(C.DATA / "q23_edges.parquet", index=False)
    np.savez(C.DATA / "q23_maps.npz", O=O, M=M, S=S, a_hat=a_hat)
    np.savez(C.DATA / "q23_spectra.npz", **out)
    print(f"done {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
