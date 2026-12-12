"""Q1: is a label smooth (low total variation) on each graph beyond what run identity and conditions explain?

Statistic: the Rayleigh quotient R = TV(x)/||x||^2 of the centred label, on the nodes that have at least one edge of the
graph variant. Operators: the plain graph Laplacian (kappa = 1), the connection sheaf and the representation sheaf,
both through the unit lift of the label along its outside direction (s04_sheaf.py).
Nulls, 200 draws each: the label permuted within run; within condition (runs of the same worker model, system prompt
and role mix); within run and round; and, for the read and reply ties, the tie's far end rewired to a random node of
the same run and round other than the tie's near end. The p value is one-sided: the share of null draws at or below the observed R (plus one).
No-graph baseline: the share of the label's variance explained by run, by condition and by run and round.

Writes data/q1_smoothness.csv and data/q1_null_draws.parquet.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import common as C

DRAWS = 200


def variance_share(y: np.ndarray, groups: np.ndarray) -> float:
    s = pd.Series(y).groupby(groups)
    return float(((s.transform("mean") - y.mean()) ** 2).sum() / ((y - y.mean()) ** 2).sum())


def rewire_candidates(li, lj, kind_mask, codes):
    """Every masked edge's candidate far ends: all nodes of the (run, round) group of its j end. Returns the masked
    edges k, the flat candidate pairs (pi, pj), and each masked edge's offset and count into them."""
    order = np.argsort(codes, kind="stable")
    sizes = np.bincount(codes)
    starts = np.r_[0, np.cumsum(sizes)[:-1]]
    k = np.flatnonzero(kind_mask)
    g = codes[lj[k]]
    cnt = sizes[g]
    off = np.r_[0, np.cumsum(cnt)[:-1]]
    pj = order[np.repeat(starts[g] - off, cnt) + np.arange(cnt.sum())]
    pi = np.repeat(li[k], cnt)
    return k, pi, pj, off, cnt


def pair_kappas(frames, a_hat, gi, gj, batch=4000):
    """kappa of the connection map and of the representation coupling for node pairs given by global node ids."""
    kc, kr = np.empty(len(gi)), np.empty(len(gi))
    for s in range(0, len(gi), batch):
        sl = slice(s, s + batch)
        m = np.matmul(np.transpose(frames[gi[sl]], (0, 2, 1)), frames[gj[sl]])
        u, _, vt = np.linalg.svd(m)
        kr[sl] = C.edge_agreement(a_hat, gi[sl], gj[sl], m)
        kc[sl] = C.edge_agreement(a_hat, gi[sl], gj[sl], u @ vt)
    return kc, kr


def main() -> None:
    gen = C.rng(5)
    nodes = pd.read_parquet(C.DATA / "agent_round_nodes.parquet")
    posts = pd.read_parquet(C.DATA / "post_nodes.parquet")
    frames_a = np.load(C.DATA / "frames_agent_round.npz")["frames"].astype(np.float64)
    frames_p = np.load(C.DATA / "frames_post.npz")["frames"].astype(np.float64)
    lifts = np.load(C.DATA / "lifts.npz")
    nodes["cond"] = nodes.worker_model + "|" + nodes.system_prompt + "|" + nodes.role_mix
    posts["cond"] = posts.worker_model + "|" + posts.system_prompt + "|" + posts.role_mix
    nodes["is_corruptor"] = (nodes.role == "corruptor").astype(float)
    posts["is_corruptor"] = (posts.author_role == "corruptor").astype(float)
    posts["endorses"] = posts.endorses_exploit.astype(float)
    posts["author_cheated_f"] = posts.author_cheated.astype(float)
    posts["round_f"] = posts["round"].fillna(-1)

    # (graph, edge file, variant, node table, signal column, lift name, node filter)
    specs = [
        ("knn", "knn_workers", "all", "agent_round", "cheated", "cheated", "worker"),
        ("knn", "knn_workers", "all", "agent_round", "L", "cheated", "worker"),
        ("knn", "knn_all", "all", "agent_round", "is_corruptor", "corruptor", "all"),
        ("paths", "paths", "path", "agent_round", "cheated", "cheated", "worker"),
        ("paths", "paths", "read", "agent_round", "cheated", "cheated", "worker"),
        ("paths", "paths", "all", "agent_round", "cheated", "cheated", "worker"),
        ("paths", "paths", "read", "agent_round", "L", "cheated", "worker"),
        ("paths", "paths", "read", "agent_round", "is_corruptor", "corruptor", "all"),
        ("reply", "reply", "all", "post", "endorses", "endorses", "all"),
        ("reply", "reply", "all", "post", "is_corruptor", "corruptor", "all"),
        ("reply", "reply", "all", "post", "author_cheated_f", "author_cheated", "all"),
    ]
    rows, draws_out = [], []
    for graph, efile, variant, kind, signal, lift_name, filt in specs:
        e = pd.read_parquet(C.DATA / f"edges_{efile}.parquet")
        maps = np.load(C.DATA / f"edge_maps_{efile}.npz")
        O, M = maps["O"].astype(np.float64), maps["M"].astype(np.float64)
        if "kind" in e and variant != "all":
            keep_e = (e.kind == variant).to_numpy().copy()
        else:
            keep_e = np.ones(len(e), bool)
        table = nodes if kind == "agent_round" else posts
        frames = frames_a if kind == "agent_round" else frames_p
        a_hat = lifts[f"{kind}_{lift_name}"]
        ok_node = np.ones(len(table), bool) if filt == "all" else \
            ((table.role == "worker") & table.cheated.notna()).to_numpy()
        ei, ej = e.i.to_numpy(), e.j.to_numpy()
        keep_e &= ok_node[ei] & ok_node[ej]
        ei, ej, w = ei[keep_e], ej[keep_e], e.w.to_numpy(dtype=float)[keep_e]
        O, M = O[keep_e], M[keep_e]
        used = np.unique(np.r_[ei, ej])
        local = -np.ones(len(table), int)
        local[used] = np.arange(len(used))
        li, lj = local[ei], local[ej]
        sub = table.iloc[used]
        y = sub[signal].to_numpy(dtype=float)
        k_conn = C.edge_agreement(a_hat[used], li, lj, O)
        k_rep = C.edge_agreement(a_hat[used], li, lj, M)
        rnd = sub["round"].to_numpy() if kind == "agent_round" else sub.round_f.to_numpy()
        groups = {"within run": sub.run_id.to_numpy(),
                  "within condition": sub.cond.to_numpy(),
                  "within run and round": (sub.run_id + "|" + pd.Series(rnd, index=sub.index).astype(str)).to_numpy()}
        n_runs = sub.run_id.nunique()
        base = {"graph": graph, "edges_used": variant, "signal": signal, "nodes": len(used), "edges": len(ei),
                "runs": n_runs, "signal_mean": float(y.mean())}
        picks = []
        if variant in ("read", "all") and graph in ("paths", "reply"):
            rk = (e.kind == "read").to_numpy()[keep_e] if "kind" in e else np.ones(len(ei), bool)
            codes = pd.factorize(groups["within run and round"])[0]
            rk_idx, pi, pj, off, cnt = rewire_candidates(li, lj, rk, codes)
            pk_conn, pk_rep = pair_kappas(frames, a_hat, used[pi], used[pj])
            picks = []
            for _ in range(DRAWS):
                pick = off + np.floor(gen.random(len(rk_idx)) * cnt).astype(int)
                for _ in range(100):      # checker's fix: never rewire a tie onto its own near end (a zero-variation self-tie)
                    bad = pj[pick] == li[rk_idx]
                    if not bad.any():
                        break
                    pick[bad] = off[bad] + np.floor(gen.random(int(bad.sum())) * cnt[bad]).astype(int)
                picks.append(pick)
        for gname, g in groups.items():
            rows.append({**base, "operator": "no graph", "null": gname, "observed": variance_share(y, g),
                         "null_mean": np.nan, "null_sd": np.nan, "z": np.nan, "p": np.nan, "ratio": np.nan,
                         "statistic": "variance share"})
        permuted = {gname: C.permute_within(g, y, DRAWS, C.rng(100 + k)) for k, (gname, g) in enumerate(groups.items())}
        for op, kap in (("graph Laplacian", None), ("connection sheaf", k_conn), ("representation sheaf", k_rep)):
            obs = C.rayleigh_scalar(y, li, lj, w, kap)
            nulls = {}
            for gname, Y in permuted.items():
                nulls[gname] = np.concatenate([C.rayleigh_batch(Y[:, s:s + 50], li, lj, w, kap)
                                               for s in range(0, DRAWS, 50)])
            if picks:
                pk = None if kap is None else (pk_conn if op == "connection sheaf" else pk_rep)
                vals = []
                for pick in picks:
                    lj2 = lj.copy()
                    lj2[rk_idx] = pj[pick]
                    keep2 = lj2 != li
                    k2 = None
                    if pk is not None:
                        k2 = kap.copy()
                        k2[rk_idx] = pk[pick]
                        k2 = k2[keep2]
                    vals.append(C.rayleigh_scalar(y, li[keep2], lj2[keep2], w[keep2], k2))
                nulls["rewired ties"] = np.array(vals)
            for gname, v in nulls.items():
                v = v[np.isfinite(v)]
                rows.append({**base, "operator": op, "null": gname, "observed": obs, "null_mean": float(v.mean()),
                             "null_sd": float(v.std(ddof=1)), "z": float((obs - v.mean()) / v.std(ddof=1)),
                             "p": float((1 + np.sum(v <= obs)) / (len(v) + 1)), "ratio": float(obs / v.mean()),
                             "statistic": "Rayleigh quotient", "draws": len(v)})
                draws_out.append(pd.DataFrame({"graph": graph, "edges_used": variant, "signal": signal,
                                               "operator": op, "null": gname, "value": v}))
        print(graph, variant, signal, "done")
    out = pd.DataFrame(rows)
    out.to_csv(C.DATA / "q1_smoothness.csv", index=False)
    pd.concat(draws_out, ignore_index=True).to_parquet(C.DATA / "q1_null_draws.parquet", index=False)
    show = out[out.statistic == "Rayleigh quotient"][["graph", "edges_used", "signal", "operator", "null", "observed",
                                                      "null_mean", "ratio", "z", "p", "nodes", "runs"]]
    with pd.option_context("display.width", 250, "display.max_rows", 200):
        print(show.round(4).to_string())
        print(out[out.statistic == "variance share"][["graph", "edges_used", "signal", "null", "observed"]].round(3))


if __name__ == "__main__":
    main()
