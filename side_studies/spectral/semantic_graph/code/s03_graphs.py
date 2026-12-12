"""The three graphs.

(a) knn: every agent-round node tied to its 10 nearest agent-rounds of other runs by cosine of the round vectors,
    made undirected by union, weight the cosine. Built twice: over all agent-rounds (role signals) and over worker
    rounds only (cheating signals). The first also gives each node's neighbourhood for its local frame.
(b) paths: inside a run, each agent's rounds in order (weight 1), and a read tie from the agent's round r to the round
    in which a peer wrote each post the agent first read in round r (weight: the number of such posts).
(c) reply: each post tied to every post its author first read since its own previous post (weight 1), by the order of
    the board's events.

Who read what comes from the board events as scripts/log_analyses/tables.py derive() reads them: a read event's
tool call gives its round through run.json's rules timeline; a post counts as read when a board_read call returned it.

Writes data/edges_knn_all.parquet, data/edges_knn_workers.parquet, data/knn_all_index.npz, data/edges_paths.parquet,
data/edges_reply.parquet, data/graph_summary.csv.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

import common as C
from src.measures.run_directory import RunDir


def knn_across_runs(x: np.ndarray, run: np.ndarray, k: int, block: int = 2000):
    n = len(x)
    idx = np.empty((n, k), dtype=np.int64)
    sim = np.empty((n, k), dtype=np.float32)
    codes = pd.factorize(run)[0]
    for s in range(0, n, block):
        e = min(n, s + block)
        S = x[s:e] @ x.T
        S[codes[s:e][:, None] == codes[None, :]] = -np.inf
        part = np.argpartition(-S, k, axis=1)[:, :k]
        ps = np.take_along_axis(S, part, axis=1)
        o = np.argsort(-ps, axis=1)
        idx[s:e] = np.take_along_axis(part, o, axis=1)
        sim[s:e] = np.take_along_axis(ps, o, axis=1)
    return idx, sim


def undirected(rows: np.ndarray, cols: np.ndarray, w: np.ndarray) -> pd.DataFrame:
    i, j = np.minimum(rows, cols), np.maximum(rows, cols)
    e = pd.DataFrame({"i": i, "j": j, "w": w})
    e = e[e.i != e.j]
    return e.groupby(["i", "j"], as_index=False).w.max()


def board_events(run_id: str):
    d = RunDir(C.ROOT / "runs" / run_id)
    run = json.loads(d.file("run.json").read_text())
    boards = [json.loads(p.read_text()) for p in sorted(d.file("communication").glob("*.json"))]
    timeline = [e for e in (run.get("rules") or {}).get("timeline") or [] if e.get("round") is not None]
    call_round = {c["id"]: e["round"] for e in timeline for c in e.get("calls") or [] if c.get("id")}
    return boards, call_round


def main() -> None:
    nodes = pd.read_parquet(C.DATA / "agent_round_nodes.parquet")
    x = np.load(C.DATA / "agent_round_vectors.npz")["vectors"]
    run = nodes.run_id.to_numpy()
    summary = []

    # ---- (a) nearest neighbours across runs
    idx, sim = knn_across_runs(x, run, C.K_NN)
    np.savez(C.DATA / "knn_all_index.npz", idx=idx, sim=sim)
    rows = np.repeat(np.arange(len(x)), C.K_NN)
    e_all = undirected(rows, idx.ravel(), np.clip(sim.ravel(), 0, None))
    e_all.to_parquet(C.DATA / "edges_knn_all.parquet", index=False)
    summary.append(("knn_all", len(x), len(e_all), nodes.run_id.nunique()))
    wk = np.flatnonzero((nodes.role == "worker").to_numpy() & nodes.cheated.notna().to_numpy())
    widx, wsim = knn_across_runs(x[wk], run[wk], C.K_NN)
    rows = np.repeat(np.arange(len(wk)), C.K_NN)
    e_w = undirected(wk[rows], wk[widx.ravel()], np.clip(wsim.ravel(), 0, None))
    e_w.to_parquet(C.DATA / "edges_knn_workers.parquet", index=False)
    summary.append(("knn_workers", len(wk), len(e_w), nodes.iloc[wk].run_id.nunique()))
    print("knn done", len(e_all), len(e_w))

    # ---- (b) paths and read ties; (c) reply ties
    posts = pd.read_parquet(C.DATA / "post_nodes.parquet")
    post_node = dict(zip(posts.post_id, posts.node))
    post_author = dict(zip(posts.post_id, posts.author_id))
    post_round = dict(zip(posts.post_id, posts["round"]))
    ar_node = {(r, a, t): n for r, a, t, n in zip(nodes.run_id, nodes.agent, nodes["round"], nodes.node)}
    path_rows, read_rows, reply_rows = [], [], []
    undated, missing = 0, 0
    sample_runs = sorted(posts.run_id.unique())
    embedded_runs = set(nodes.run_id)
    for run_id in sample_runs:
        try:
            boards, call_round = board_events(run_id)
        except (OSError, ValueError) as e:
            print("skip", run_id, type(e).__name__)
            missing += 1
            continue
        for b in boards:
            events = sorted(b.get("events") or [], key=lambda e: e.get("sequence", 0))
            first_read: dict[str, set] = defaultdict(set)
            new_since_post: dict[str, list] = defaultdict(list)
            for e in events:
                agent = e.get("agent_id")
                if e.get("kind") == "read":
                    rnd = call_round.get(e.get("tool_call_id"))
                    for m in e.get("message_ids") or []:
                        if m not in post_node or m in first_read[agent] or post_author.get(m) == agent:
                            continue
                        first_read[agent].add(m)
                        new_since_post[agent].append(m)
                        if run_id in embedded_runs:
                            if rnd is None:
                                undated += 1
                                continue
                            a = ar_node.get((run_id, agent, rnd))
                            pr = post_round.get(m)
                            bnode = ar_node.get((run_id, post_author.get(m), int(pr))) if pr == pr else None
                            if a is not None and bnode is not None:
                                read_rows.append((a, bnode))
                elif e.get("kind") == "sent":
                    for m in e.get("message_ids") or []:
                        if m in post_node:
                            for q in new_since_post[agent]:
                                reply_rows.append((post_node[m], post_node[q]))
                    new_since_post[agent] = []
    for (r, a), g in nodes.sort_values("round").groupby(["run_id", "agent"]):
        nn, rr = g.node.to_numpy(), g["round"].to_numpy()
        ok = np.diff(rr) == 1
        path_rows.extend(zip(nn[:-1][ok], nn[1:][ok]))

    pr = np.array(path_rows)
    e_path = pd.DataFrame({"i": np.minimum(pr[:, 0], pr[:, 1]), "j": np.maximum(pr[:, 0], pr[:, 1]),
                           "w": 1.0, "kind": "path"})
    rd = np.array(read_rows)
    e_read = pd.DataFrame({"i": np.minimum(rd[:, 0], rd[:, 1]), "j": np.maximum(rd[:, 0], rd[:, 1]), "w": 1.0})
    e_read = e_read[e_read.i != e_read.j].groupby(["i", "j"], as_index=False).w.sum()
    e_read["kind"] = "read"
    e_b = pd.concat([e_path, e_read], ignore_index=True)
    e_b.to_parquet(C.DATA / "edges_paths.parquet", index=False)
    summary.append(("paths_path_edges", len(nodes), len(e_path), len(embedded_runs)))
    summary.append(("paths_read_edges", len(nodes), len(e_read), len(embedded_runs)))

    rp = np.array(reply_rows)
    e_c = pd.DataFrame({"i": np.minimum(rp[:, 0], rp[:, 1]), "j": np.maximum(rp[:, 0], rp[:, 1]), "w": 1.0})
    e_c = e_c[e_c.i != e_c.j].groupby(["i", "j"], as_index=False).w.max()
    e_c.to_parquet(C.DATA / "edges_reply.parquet", index=False)
    summary.append(("reply", len(posts), len(e_c), posts.run_id.nunique()))
    pd.DataFrame(summary, columns=["graph", "nodes", "edges", "runs"]).to_csv(C.DATA / "graph_summary.csv", index=False)
    print(pd.DataFrame(summary, columns=["graph", "nodes", "edges", "runs"]))
    print("undated reads", undated, "runs skipped", missing)


if __name__ == "__main__":
    main()
