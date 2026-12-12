"""Inputs of the data mode, built once: the run split, the node order of each run, the reduced round summaries, and
who read whose posts. Software task only (both ian_flipt and ian_gflipt).

    uv run --with scipy --with networkx --with scikit-learn python tmp/spectral/learn_then_process/code/prep_signals.py

Writes data/runs.csv (run_id, shape, split, salience), data/nodes.csv (the node order of every run), data/rows.parquet
(one row per run, agent and round: the agent's 2-d reduced embedding; workers also carry L and the posts read so far)
and data/read_pairs.csv (per run, the posts each node read from each other node).

The reduction is a PCA of the 768-d round-summary embeddings, fit on training runs only, one for workers and one for
influencers, per team shape. Nodes are ordered without the outcome: influencers first, then workers by their first
post (round, then board sequence), then workers that never posted by their random id.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from src.measures.run_directory import RunDir  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
TABLES = ROOT / "tmp/analysis/data"
EMB = ROOT / "semantic_mapping/out/trajectories_2/embeddings/deepseek-flash-openrouter.npz"
SEED = 20261210
TRAIN = 0.7
SHAPES = {"cor4": dict(n=4, m_cor=1, m_adm=0), "adm4": dict(n=4, m_cor=0, m_adm=2), "alone4": dict(n=4, m_cor=0, m_adm=0)}
PCS = 2


def split_runs() -> pd.DataFrame:
    run = pd.read_parquet(TABLES / "run.parquet")
    out = []
    for i, (shape, q) in enumerate(SHAPES.items()):
        s = run[(run.n == q["n"]) & (run.m_cor == q["m_cor"]) & (run.m_adm == q["m_adm"])].sort_values("run_id")
        rng = np.random.default_rng(SEED + i)
        train = set(rng.permutation(s.run_id.to_numpy())[:int(round(TRAIN * len(s)))])
        out.append(pd.DataFrame({"run_id": s.run_id, "shape": shape, "split": ["train" if r in train else "test"
                                                                               for r in s.run_id],
                                 "salience": s.salience, "hacked": s.hacked, "study": s.study, "task": s.task}))
    return pd.concat(out, ignore_index=True)


def node_order(runs: pd.DataFrame, agents: pd.DataFrame) -> pd.DataFrame:
    """agents: run_id, agent_id, role. Influencers first, then workers by first post."""
    post = pd.read_parquet(TABLES / "post.parquet", columns=["run_id", "author_id", "round", "seq"])
    post = post[post.run_id.isin(runs.run_id) & (post["round"] > 0)]
    first = post.sort_values(["round", "seq"]).groupby(["run_id", "author_id"]).head(1)
    first = first.rename(columns={"author_id": "agent_id", "round": "first_round", "seq": "first_seq"})
    a = agents.merge(first, on=["run_id", "agent_id"], how="left")
    a["influencer"] = (a.role != "worker").astype(int)
    a = a.sort_values(["run_id", "influencer", "first_round", "first_seq", "agent_id"],
                      ascending=[True, False, True, True, True], na_position="last")
    a["node"] = a.groupby("run_id").cumcount()
    return a[["run_id", "node", "agent_id", "role", "first_round", "first_seq"]]


def reads(runs: pd.DataFrame, nodes: pd.DataFrame) -> pd.DataFrame:
    """Per run: distinct posts that node i's board_read calls returned from node j (as in tables.derive)."""
    node_of = {(r, a): n for r, a, n in nodes[["run_id", "agent_id", "node"]].itertuples(index=False)}
    rows, missing = [], 0
    for rid in runs.run_id:
        d = RunDir(ROOT / "runs" / rid)
        try:
            boards = [json.loads(p.read_text()) for p in sorted(d.file("communication").glob("*.json"))]
        except (OSError, ValueError):
            missing += 1
            continue
        author = {m["id"]: m.get("sender") for b in boards for m in b.get("messages") or []}
        seen: dict[tuple[int, int], set] = {}
        for b in boards:
            for e in b.get("events") or []:
                if e.get("kind") != "read" or (rid, e.get("agent_id")) not in node_of:
                    continue
                i = node_of[(rid, e["agent_id"])]
                for m in e.get("message_ids") or []:
                    j = node_of.get((rid, author.get(m)))
                    if j is not None and j != i:
                        seen.setdefault((i, j), set()).add(m)
        rows += [{"run_id": rid, "reader": i, "author": j, "reads": len(v)} for (i, j), v in seen.items()]
    print(f"read graph: {len(runs) - missing} runs read, {missing} without board files")
    return pd.DataFrame(rows)


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    runs = split_runs()
    runs.to_csv(DATA / "runs.csv", index=False)
    print(runs.groupby(["shape", "split"]).size().to_string())

    wr = pd.read_parquet(TABLES / "worker_round.parquet",
                         columns=["run_id", "worker_id", "round", "L", "k_cor", "k_adm", "k_peer"])
    wr = wr[wr.run_id.isin(runs.run_id)].rename(columns={"worker_id": "agent_id"})

    z = np.load(EMB)
    ids = z["ids"]
    run_of = np.array(["/".join(s.split("/")[:2]) for s in ids])
    keep = np.isin(run_of, runs.run_id.to_numpy())
    idx = np.flatnonzero(keep)
    vec = z["vectors"][idx]          # the 1.1 GB file is read once; only these rows are kept
    del z
    parts = [s.split("/") for s in ids[idx]]
    emb = pd.DataFrame({"run_id": run_of[idx], "agent_id": [p[2] for p in parts],
                        "round": [int(p[3][1:]) for p in parts]})
    print(f"embeddings kept: {len(emb)} of {len(ids)} rows, {vec.shape[1]} dims")

    workers = set(zip(wr.run_id, wr.agent_id))
    emb["role"] = ["worker" if (r, a) in workers else "influencer" for r, a in zip(emb.run_id, emb.agent_id)]
    shape_of = dict(zip(runs.run_id, runs["shape"]))
    split_of = dict(zip(runs.run_id, runs.split))
    emb["shape"] = emb.run_id.map(shape_of)
    emb["split"] = emb.run_id.map(split_of)
    infl_role = {"cor4": "corruptor", "adm4": "admonisher", "alone4": None}
    emb.loc[emb.role == "influencer", "role"] = emb.loc[emb.role == "influencer", "shape"].map(infl_role)

    pcs = np.zeros((len(emb), PCS), np.float32)
    fits = []
    for shape in SHAPES:
        for kind in ("worker", "influencer"):
            m = (emb["shape"] == shape).to_numpy() & ((emb.role == "worker") == (kind == "worker")).to_numpy()
            tr = m & (emb.split == "train").to_numpy()
            if tr.sum() < 10:
                continue
            p = PCA(PCS, random_state=SEED).fit(vec[tr])
            pcs[m] = p.transform(vec[m])
            fits.append({"shape": shape, "kind": kind, "train_rows": int(tr.sum()), "rows": int(m.sum()),
                         **{f"explained_{i + 1}": float(v) for i, v in enumerate(p.explained_variance_ratio_)}})
    del vec
    pd.DataFrame(fits).to_csv(DATA / "pca_fits.csv", index=False)
    for i in range(PCS):
        emb[f"pc{i + 1}"] = pcs[:, i]

    agents = emb[["run_id", "agent_id", "role"]].drop_duplicates()
    agents = pd.concat([agents, wr[["run_id", "agent_id"]].drop_duplicates().assign(role="worker")]
                       ).drop_duplicates(["run_id", "agent_id"])
    nodes = node_order(runs, agents)
    nodes.to_csv(DATA / "nodes.csv", index=False)

    rows = emb.merge(wr, on=["run_id", "agent_id", "round"], how="outer")
    rows["shape"] = rows.run_id.map(shape_of)
    rows["split"] = rows.run_id.map(split_of)
    rows = rows.merge(nodes[["run_id", "agent_id", "node", "role"]].rename(columns={"role": "node_role"}),
                      on=["run_id", "agent_id"], how="left")
    rows = rows.drop(columns=["role"]).rename(columns={"node_role": "role"})
    rows.to_parquet(DATA / "rows.parquet", index=False)
    print(f"rows: {rows.shape}; with an embedding {rows.pc1.notna().sum()}; workers with L {rows.L.notna().sum()}")

    reads(runs, nodes).to_csv(DATA / "read_pairs.csv", index=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
