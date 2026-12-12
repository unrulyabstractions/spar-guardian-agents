"""The sheaves on each graph.

Node stalk R^c (c = 4) with frame D_i in St(d, c): the top c principal directions of node i and its 10 nearest
neighbours of other runs (agent-rounds: the 768-d round vectors; posts: the 100-d text vectors). G0 = I.
Edge e = (i, j) with weight w_e, edge metric G_e = w_e I_c.
  connection sheaf: F_{i<e} = I_c, F_{j<e} = O_ij = U V^T, where D_i^T D_j = U S V^T (Procrustes alignment of the two
                    frames; the homogeneous connection graph of the paper's Supp. S3, Example 2).
  representation sheaf: the trivial signal sheaf on R^d (identity maps, G_e = w_e I) seen through the dictionaries D_i
                    (Prop. III.1 holds with c_e = rank[D_i D_j] <= 2c; Prop. III.2 gives J_{i<e} = D_e^T D_i), whose
                    Laplacian couples i and j by -w_e D_i^T D_j.
A scalar label y lifts to the stalks along a_i = D_i^T w / ||D_i^T w||, w the label's direction fit on outside runs:
s_i = y_i a_i. Then TV(s) = sum_e w_e (y_i^2 + y_j^2 - 2 kappa_e y_i y_j) with kappa_e = <a_i, O_ij a_j> (connection)
or <a_i, D_i^T D_j a_j> (representation); kappa_e = 1 on every edge is the plain graph Laplacian.

Checks: (1) Theorem IV.1 on the metric-compatible lift F_{i<e} = D_e J_{i<e} D_i^T = D_i D_i^T of the representation
sheaf: L_F D_0 v = D_0 L_J v for random v on 20 ego graphs; (2) TV_J(s) = sum_e w_e ||D_i s_i - D_j s_j||^2.

Writes data/frames_agent_round.npz, data/frames_post.npz, data/edge_maps_<graph>.npz, data/lifts.npz,
data/sheaf_checks.csv.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import common as C
from s03_graphs import knn_across_runs

GRAPHS = {"knn_all": "agent_round", "knn_workers": "agent_round", "paths": "agent_round", "reply": "post"}


def theorem_check(frames, ei, ej, w, gen, egos=20) -> tuple[float, float]:
    """Max relative error of L_F D_0 v = D_0 L_J v and of TV_J(s) = sum w ||D_i s_i - D_j s_j||^2 on ego graphs."""
    n, d, c = frames.shape
    worst_int, worst_tv = 0.0, 0.0
    for center in gen.choice(n, size=egos, replace=False):
        sel = (ei == center) | (ej == center)
        loc = np.unique(np.r_[center, ei[sel], ej[sel]])
        keep = np.isin(ei, loc) & np.isin(ej, loc)
        a, b, ww = ei[keep], ej[keep], w[keep]
        pos = {v: k for k, v in enumerate(loc)}
        D = frames[loc].astype(np.float64)
        v = gen.standard_normal((len(loc), c))
        x = np.einsum("ndc,nc->nd", D, v)
        lf = np.zeros_like(x)
        lj = np.zeros_like(v)
        tv_direct = 0.0
        for i, j, we in zip(a, b, ww):
            pi, pj = pos[i], pos[j]
            diff = D[pi] @ (D[pi].T @ x[pi]) - D[pj] @ (D[pj].T @ x[pj])      # F_i x_i - F_j x_j, F = D D^T
            lf[pi] += we * D[pi] @ (D[pi].T @ diff)
            lf[pj] -= we * D[pj] @ (D[pj].T @ diff)
            M = D[pi].T @ D[pj]
            lj[pi] += we * (v[pi] - M @ v[pj])
            lj[pj] += we * (v[pj] - M.T @ v[pi])
            tv_direct += we * np.sum((D[pi] @ v[pi] - D[pj] @ v[pj]) ** 2)
        rhs = np.einsum("ndc,nc->nd", D, lj)
        worst_int = max(worst_int, float(np.abs(lf - rhs).max() / max(np.abs(rhs).max(), 1e-12)))
        tv_j = float(np.sum(v * lj))
        worst_tv = max(worst_tv, abs(tv_j - tv_direct) / max(abs(tv_direct), 1e-12))
    return worst_int, worst_tv


def main() -> None:
    gen = C.rng(4)
    nodes = pd.read_parquet(C.DATA / "agent_round_nodes.parquet")
    xa = np.load(C.DATA / "agent_round_vectors.npz")["vectors"].astype(np.float64)
    knn = np.load(C.DATA / "knn_all_index.npz")["idx"]
    fa = C.local_frames(xa, knn, C.C_STALK)
    np.savez(C.DATA / "frames_agent_round.npz", frames=fa.astype(np.float32))
    posts = pd.read_parquet(C.DATA / "post_nodes.parquet")
    xp = np.load(C.DATA / "post_vectors.npz")["vectors"].astype(np.float64)
    pidx, _ = knn_across_runs(xp.astype(np.float32), posts.run_id.to_numpy(), C.K_NN)
    fp = C.local_frames(xp, pidx, C.C_STALK)
    np.savez(C.DATA / "frames_post.npz", frames=fp.astype(np.float32), knn=pidx)
    print("frames done")

    dirs = np.load(C.DATA / "directions.npz")
    pdirs = np.load(C.DATA / "post_directions.npz")
    lifts = {}
    for name in ("cheated", "corruptor", "admonisher"):
        a, vis = C.lift_directions(fa, dirs[f"w_{name}"])
        lifts[f"agent_round_{name}"], lifts[f"agent_round_{name}_visibility"] = a, vis
    for name in ("endorses", "corruptor", "author_cheated"):
        a, vis = C.lift_directions(fp, pdirs[f"w_{name}"])
        lifts[f"post_{name}"], lifts[f"post_{name}_visibility"] = a, vis
    np.savez(C.DATA / "lifts.npz", **lifts)

    checks = []
    for graph, kind in GRAPHS.items():
        e = pd.read_parquet(C.DATA / f"edges_{graph}.parquet")
        ei, ej, w = e.i.to_numpy(), e.j.to_numpy(), e.w.to_numpy(dtype=float)
        frames = fa if kind == "agent_round" else fp
        M, O, S = C.edge_maps(frames, ei, ej)
        names = ("cheated", "corruptor", "admonisher") if kind == "agent_round" else \
            ("endorses", "corruptor", "author_cheated")
        kap = {}
        for name in names:
            a = lifts[f"{kind}_{name}"]
            kap[f"kappa_conn_{name}"] = C.edge_agreement(a, ei, ej, O)
            kap[f"kappa_rep_{name}"] = C.edge_agreement(a, ei, ej, M)
        np.savez(C.DATA / f"edge_maps_{graph}.npz", O=O.astype(np.float32), M=M.astype(np.float32),
                 S=S.astype(np.float32), **kap)
        err_int, err_tv = theorem_check(frames, ei, ej, w, gen)
        checks.append({"graph": graph, "nodes": len(frames), "edges": len(e), "check": "Theorem IV.1 intertwining",
                       "max_relative_error": err_int})
        checks.append({"graph": graph, "nodes": len(frames), "edges": len(e), "check": "TV of the representation sheaf",
                       "max_relative_error": err_tv})
        checks.append({"graph": graph, "nodes": len(frames), "edges": len(e), "check": "median cosine of frames (mean S)",
                       "max_relative_error": float(np.median(S.mean(axis=1)))})
        for name in names:
            checks.append({"graph": graph, "nodes": len(frames), "edges": len(e),
                           "check": f"median kappa connection {name}",
                           "max_relative_error": float(np.median(kap[f'kappa_conn_{name}']))})
        print(graph, "maps done")
    for key, v in lifts.items():
        if key.endswith("visibility"):
            checks.append({"graph": key.rsplit("_", 1)[0], "nodes": len(v), "edges": 0,
                           "check": "median ||D_i^T w||", "max_relative_error": float(np.median(v))})
    out = pd.DataFrame(checks).rename(columns={"max_relative_error": "value"})
    out.to_csv(C.DATA / "sheaf_checks.csv", index=False)
    print(out.to_string())


if __name__ == "__main__":
    main()
