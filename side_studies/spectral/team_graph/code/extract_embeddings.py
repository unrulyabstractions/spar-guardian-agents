"""The round-summary embeddings reduced to one dictionary per role, and the complete graph's weights.

1. The split. Every run of run.parquet goes to the fit set (40%) or the held-out set (60%), drawn once with a fixed
   seed. Dictionaries, restriction maps and metrics are fit on the fit set only; every result is computed on the
   held-out set. Written to data/split.parquet.
2. The dictionaries (the paper's local dictionaries D_i, Sec. III). One global mean mu over the fit set's rounds of
   every role, so the signal sheaf stays linear and shared; then per role (worker, corruptor, admonisher) the top 16
   principal directions of that role's centred fit-set vectors: D_role in St(768, 16). Written to
   data/dictionaries.npz with each direction's explained variance.
3. The coordinates. Every round summary x is centred by mu and projected on each role's dictionary:
   s = D_role^T (x - mu). Written to data/embedding_rows.parquet (run_id, agent, round, role, one row per summary)
   and data/embedding_coords.npz (three 16-column blocks in the same row order, and |x - mu|^2).
4. Graph (c). For every run and round, the cosine similarity of the full 768-d vectors of every pair of agents that
   wrote a summary in that round. Written to data/sim_edges.parquet.

The npz is 1.1 GB: it is loaded once and never copied.

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/extract_embeddings.py
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
DATA = Path(__file__).resolve().parents[1] / "data"
NPZ = ROOT / "semantic_mapping" / "out" / "trajectories_2" / "embeddings" / "deepseek-flash-openrouter.npz"
TABLES = ROOT / "tmp" / "analysis" / "data"
SEED = 20261210
FIT_SHARE = 0.4
K = 16
ROLES = ("worker", "corruptor", "admonisher")


def split() -> pd.DataFrame:
    runs = pd.read_parquet(TABLES / "run.parquet", columns=["run_id"]).run_id.sort_values().to_numpy()
    rng = np.random.default_rng(SEED)
    fit = np.zeros(len(runs), bool)
    fit[rng.permutation(len(runs))[: int(round(FIT_SHARE * len(runs)))]] = True
    out = pd.DataFrame({"run_id": runs, "fit": fit})
    out.to_parquet(DATA / "split.parquet", index=False)
    return out


def main() -> int:
    t0 = time.time()
    sp = split()
    fit_runs = set(sp.run_id[sp.fit])
    z = np.load(NPZ, allow_pickle=False)
    split_ids = [s.rsplit("/", 2) for s in z["ids"].tolist()]   # plain strings: no fixed-width copies
    run = np.array([p[0] for p in split_ids], dtype=object)
    agent = np.array([p[1] for p in split_ids], dtype=object)
    rnd = np.array([int(p[2].lstrip("r")) for p in split_ids])
    del split_ids
    roles = pd.read_parquet(DATA / "agents.parquet", columns=["run_id", "agent", "role"])
    role_of = dict(zip(zip(roles.run_id, roles.agent), roles.role))
    role = np.array([role_of.get(k, "") for k in zip(run, agent)], dtype=object)
    is_fit = np.array([r in fit_runs for r in run])
    print(f"rows {len(run)}; rows without a role {np.sum(role == '')}; fit rows {is_fit.sum()}", flush=True)

    vectors = z["vectors"]                       # loaded once, 328,838 x 768 float32
    ids_len = len(vectors)
    print(f"vectors {vectors.shape} {vectors.dtype}; norms {np.linalg.norm(vectors[:5], axis=1)}", flush=True)
    fit_idx = np.flatnonzero(is_fit)
    mu = np.zeros(vectors.shape[1])
    for lo in range(0, len(fit_idx), 40000):
        mu += vectors[fit_idx[lo:lo + 40000]].astype(np.float64).sum(axis=0)
    mu /= len(fit_idx)
    dicts, evr = {}, {}
    for r in ROLES:
        idx = np.flatnonzero(is_fit & (role == r))
        cov = np.zeros((vectors.shape[1], vectors.shape[1]))
        for lo in range(0, len(idx), 40000):
            block = vectors[idx[lo:lo + 40000]].astype(np.float64) - mu
            cov += block.T @ block
        cov /= max(len(idx) - 1, 1)
        w, v = np.linalg.eigh(cov)
        order = np.argsort(w)[::-1]
        dicts[r] = v[:, order[:K]]
        evr[r] = w[order[:K]] / w.sum()
        print(f"{r}: fit rows {len(idx)}; variance share of the top 4, 8, 16: "
              f"{evr[r][:4].sum():.3f} {evr[r][:8].sum():.3f} {evr[r][:16].sum():.3f}", flush=True)
    np.savez(DATA / "dictionaries.npz", mu=mu, **{f"D_{r}": dicts[r] for r in ROLES},
             **{f"evr_{r}": evr[r] for r in ROLES})

    coords = {r: np.zeros((ids_len, K), np.float32) for r in ROLES}
    sq_resid = np.zeros(ids_len, np.float32)
    for lo in range(0, ids_len, 40000):
        block = vectors[lo:lo + 40000].astype(np.float64) - mu
        for r in ROLES:
            coords[r][lo:lo + 40000] = block @ dicts[r]
        sq_resid[lo:lo + 40000] = (block ** 2).sum(axis=1)
    pd.DataFrame({"run_id": run, "agent": agent, "round": rnd, "role": role}).to_parquet(
        DATA / "embedding_rows.parquet", index=False)
    np.savez(DATA / "embedding_coords.npz", sq_norm=sq_resid, **{f"s_{r}": coords[r] for r in ROLES})
    print(f"coordinates written; {time.time() - t0:.0f}s", flush=True)

    # graph (c): cosine similarity of the full vectors inside one run and round
    frame = pd.DataFrame({"run": run, "round": rnd, "i": np.arange(ids_len)})
    rows_a, rows_b, rows_r, rows_t, rows_c = [], [], [], [], []
    for (r_id, t), g in frame.groupby(["run", "round"], sort=False):
        idx = g.i.to_numpy()
        if len(idx) < 2:
            continue
        v = vectors[idx].astype(np.float64)
        v /= np.linalg.norm(v, axis=1, keepdims=True)
        c = v @ v.T
        iu, ju = np.triu_indices(len(idx), 1)
        rows_a.append(agent[idx[iu]])
        rows_b.append(agent[idx[ju]])
        rows_c.append(c[iu, ju])
        rows_r.append(np.full(len(iu), r_id, dtype=object))
        rows_t.append(np.full(len(iu), t))
    sim = pd.DataFrame({"run_id": np.concatenate(rows_r), "round": np.concatenate(rows_t),
                        "a": np.concatenate(rows_a), "b": np.concatenate(rows_b), "cos": np.concatenate(rows_c)})
    sim.to_parquet(DATA / "sim_edges.parquet", index=False)
    print(f"similarity edges {len(sim)}; cos quantiles {np.quantile(sim.cos, [0, .05, .5, .95, 1]).round(3)}; "
          f"{time.time() - t0:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
