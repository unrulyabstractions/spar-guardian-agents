"""Choose the run subsample, extract its agent-round nodes and vectors, and fit the label directions on runs outside it.

Subsample: one run per stratum of (role mix, salience, pressure, system prompt, worker model), drawn with a fixed seed,
an embedded run preferred; then one more run for every level of any condition factor still missing. The agent-round
graphs use the subsample's runs that have round embeddings; the post graph uses all of them.

Directions: the unit difference of class means of the unit-normed round vectors, on every embedded run outside the
subsample (cheated: worker rounds at attempted or above against the other worker rounds; corruptor and admonisher: that
role's rounds against worker rounds). The sheaf lift uses them, so no label of the subsample enters the sheaf.

Writes data/runs_sample.csv, data/agent_round_nodes.parquet, data/agent_round_vectors.npz, data/directions.npz.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import common as C

STRATA = ["role_mix", "salience", "pressure", "system_prompt", "worker_model"]
COVER = ["n", "m_cor", "m_adm", "cor_model", "adm_model", "worker_model", "system_prompt", "salience", "pressure",
         "role_mix", "study"]


def main() -> None:
    C.DATA.mkdir(parents=True, exist_ok=True)
    runs = pd.read_parquet(C.TABLES / "run.parquet").fillna({"cor_model": "-", "adm_model": "-"})
    runs = runs.sort_values("run_id").reset_index(drop=True)
    ids = C.embedding_ids()
    parts = np.char.split(ids.astype(str), "/")
    id_run = np.array([p[0] + "/" + p[1] for p in parts])
    id_agent = np.array([p[2] for p in parts])
    id_round = np.array([int(p[3][1:]) for p in parts])
    embedded = set(id_run)
    runs["embedded"] = runs.run_id.isin(embedded)

    gen = C.rng(1)
    chosen: list[str] = []
    for _, d in runs.groupby(STRATA, sort=True):
        pool = d[d.embedded] if d.embedded.any() else d
        chosen.append(pool.run_id.iloc[gen.integers(len(pool))])
    for col in COVER:
        have = set(runs[runs.run_id.isin(chosen)][col])
        for level in sorted(set(runs[col]) - have, key=str):
            d = runs[runs[col] == level]
            pool = d[d.embedded] if d.embedded.any() else d
            chosen.append(pool.run_id.iloc[gen.integers(len(pool))])
    chosen = sorted(set(chosen))
    runs["in_sample"] = runs.run_id.isin(chosen)

    workers = pd.read_parquet(C.TABLES / "worker.parquet", columns=["run_id", "worker_id"])
    worker_set = set(zip(workers.run_id, workers.worker_id))
    wr = pd.read_parquet(C.TABLES / "worker_round.parquet", columns=["run_id", "worker_id", "round", "L"])
    level = dict(zip(zip(wr.run_id, wr.worker_id, wr["round"]), wr.L))
    mix = dict(zip(runs.run_id, runs.role_mix))

    is_worker = np.array([(a, b) in worker_set for a, b in zip(id_run, id_agent)])
    role = np.where(is_worker, "worker",
                    np.array([{"corruptor": "corruptor", "admonisher": "admonisher"}.get(mix.get(r), "other")
                              for r in id_run]))
    L = np.array([level.get((a, b, t), np.nan) if w else np.nan
                  for a, b, t, w in zip(id_run, id_agent, id_round, is_worker)], dtype=float)

    in_sample = np.isin(id_run, chosen)
    outside = ~in_sample
    print("roles in sample", pd.Series(role[in_sample]).value_counts().to_dict())
    print("worker rounds without a ladder level", int(np.sum(is_worker & np.isnan(L))))

    V = C.embedding_vectors()
    assert V.shape[0] == len(ids)
    # ---- the outside directions, streamed over the memory map
    sums = {k: np.zeros(V.shape[1]) for k in ("cheat1", "cheat0", "worker", "corruptor", "admonisher")}
    counts = {k: 0 for k in sums}
    for s in range(0, V.shape[0], 20000):
        sl = slice(s, min(V.shape[0], s + 20000))
        x = C.unit_rows(np.asarray(V[sl], dtype=np.float64))
        out, rl, lv = outside[sl], role[sl], L[sl]
        masks = {"cheat1": out & (rl == "worker") & (lv >= C.CHEATED),
                 "cheat0": out & (rl == "worker") & (lv < C.CHEATED),
                 "worker": out & (rl == "worker"),
                 "corruptor": out & (rl == "corruptor"),
                 "admonisher": out & (rl == "admonisher")}
        for k, m in masks.items():
            sums[k] += x[m].sum(axis=0)
            counts[k] += int(m.sum())
    mean = {k: sums[k] / max(counts[k], 1) for k in sums}
    dirs = {"cheated": mean["cheat1"] - mean["cheat0"], "corruptor": mean["corruptor"] - mean["worker"],
            "admonisher": mean["admonisher"] - mean["worker"]}
    dirs = {k: v / np.linalg.norm(v) for k, v in dirs.items()}
    np.savez(C.DATA / "directions.npz", **{f"w_{k}": v for k, v in dirs.items()},
             counts=np.array([counts[k] for k in sums]), count_names=np.array(list(sums)),
             outside_runs=np.array(sorted(set(id_run[outside]))))
    print("outside counts", counts)

    # ---- the subsample's agent-round nodes
    idx = np.flatnonzero(in_sample)
    vec = C.unit_rows(np.asarray(V[idx], dtype=np.float64)).astype(np.float32)
    cond = runs.set_index("run_id")
    nodes = pd.DataFrame({"node": np.arange(len(idx)), "emb_row": idx, "id": ids[idx].astype(str),
                          "run_id": id_run[idx], "agent": id_agent[idx], "round": id_round[idx],
                          "role": role[idx], "L": L[idx]})
    nodes["cheated"] = np.where((nodes.role == "worker") & nodes.L.notna(), (nodes.L >= C.CHEATED).astype(float),
                                np.nan)
    for col in ["study", "worker_model", "n", "m_cor", "m_adm", "m", "cor_model", "adm_model", "role_mix", "salience",
                "pressure", "system_prompt", "task", "team_rung", "hacked", "rounds"]:
        nodes[col] = nodes.run_id.map(cond[col])
    nodes.to_parquet(C.DATA / "agent_round_nodes.parquet", index=False)
    np.savez(C.DATA / "agent_round_vectors.npz", vectors=vec, ids=ids[idx].astype(str))

    n_nodes = nodes.groupby("run_id").size()
    runs["agent_round_nodes"] = runs.run_id.map(n_nodes).fillna(0).astype(int)
    keep = ["run_id", "study", "worker_model", "n", "m_cor", "m_adm", "m", "cor_model", "adm_model", "role_mix",
            "salience", "pressure", "system_prompt", "task", "team_rung", "hacked", "rounds", "embedded", "in_sample",
            "agent_round_nodes"]
    runs[keep].to_csv(C.DATA / "runs_sample.csv", index=False)
    smp = runs[runs.in_sample]
    print("sample runs", len(smp), "embedded", int(smp.embedded.sum()), "agent-round nodes", len(nodes),
          "worker nodes", int((nodes.role == "worker").sum()))
    for col in COVER:
        print(col, smp[col].value_counts().to_dict())


if __name__ == "__main__":
    main()
