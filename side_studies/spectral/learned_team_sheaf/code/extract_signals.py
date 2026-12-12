"""Reduce the round-summary embeddings to small node stalks, once.

Input: semantic_mapping/out/trajectories_2/embeddings/deepseek-flash-openrouter.npz (ids "<study>/<run>/<agent>/r<round>",
768-d vectors of a short summary of what that agent did in that round). It covers the studies regulator_0 and
disregulator_0, so every run here is a software-task run of those two studies (no team mixes both influencer roles).
The vectors member is stored uncompressed, so we memory-map it and read only the rows we keep.

Roles: a run's workers are its rows of worker.parquet; every other agent of the run is its influencer, a corruptor when
the run's role_mix is corruptor and an admonisher when it is admonisher.

Split: every run gets a fixed half, dev or test, from a seeded draw over sorted run ids. We fit one PCA per role (worker,
corruptor, admonisher) on the dev runs' rows only (up to 40,000 rows each, drawn with a fixed seed), then project every
row onto its role's first 8 components. Writes data/signals.parquet and data/pca_variance.csv.
"""
from __future__ import annotations

import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parents[1] / "data"
NPZ = ROOT / "semantic_mapping/out/trajectories_2/embeddings/deepseek-flash-openrouter.npz"
N_PC = 8
FIT_ROWS = 40_000


def member_memmap(path: Path, name: str) -> np.ndarray:
    """A read-only memmap of an uncompressed .npy member of an .npz file."""
    with zipfile.ZipFile(path) as z:
        info = z.getinfo(name)
        assert info.compress_type == 0, "member is compressed"
    with open(path, "rb") as f:
        f.seek(info.header_offset)
        head = f.read(30)
        n_name, n_extra = int.from_bytes(head[26:28], "little"), int.from_bytes(head[28:30], "little")
        start = info.header_offset + 30 + n_name + n_extra
        f.seek(start)
        version = np.lib.format.read_magic(f)
        reader = np.lib.format.read_array_header_1_0 if version == (1, 0) else np.lib.format.read_array_header_2_0
        shape, fortran, dtype = reader(f)
        data_start = f.tell()
    return np.memmap(path, dtype=dtype, mode="r", offset=data_start, shape=shape, order="F" if fortran else "C")


def split_of(run_ids) -> dict:
    ids = sorted(set(run_ids))
    draw = np.random.default_rng(20261210).random(len(ids))
    return {r: ("dev" if d < 0.5 else "test") for r, d in zip(ids, draw)}


def main():
    runs = pd.read_parquet(ROOT / "tmp/analysis/data/run.parquet")
    workers = pd.read_parquet(ROOT / "tmp/analysis/data/worker.parquet", columns=["run_id", "worker_id"])
    with np.load(NPZ) as f:
        ids = f["ids"]
    parts = pd.Series(ids).str.rsplit("/", n=2, expand=True)
    rows = pd.DataFrame({"row": np.arange(len(ids)), "run_id": parts[0], "agent": parts[1],
                         "round": parts[2].str[1:].astype(int)})
    del ids, parts
    rows = rows[rows.run_id.isin(set(runs.run_id))]
    is_worker = set(zip(workers.run_id, workers.worker_id))
    mix = dict(zip(runs.run_id, runs.role_mix))
    rows["role"] = [("worker" if (r, a) in is_worker else {"corruptor": "corruptor", "admonisher": "admonisher"}
                     .get(mix[r], "other")) for r, a in zip(rows.run_id, rows.agent)]
    rows = rows[rows.role != "other"].reset_index(drop=True)
    split = split_of(runs.run_id)
    rows["split"] = rows.run_id.map(split)
    vec = member_memmap(NPZ, "vectors.npy")
    print("rows kept", len(rows), "of", vec.shape[0], flush=True)
    rng = np.random.default_rng(7)
    pcs = np.zeros((len(rows), N_PC), dtype=np.float32)
    var = []
    for role in ("worker", "corruptor", "admonisher"):
        idx = np.flatnonzero(rows.role.values == role)
        dev = idx[rows.split.values[idx] == "dev"]
        pick = np.sort(rng.choice(dev, min(FIT_ROWS, len(dev)), replace=False))
        pca = PCA(n_components=N_PC, random_state=0).fit(np.asarray(vec[rows.row.values[pick]], dtype=np.float64))
        for c in range(N_PC):
            var.append({"role": role, "component": c + 1, "explained_variance_ratio": pca.explained_variance_ratio_[c],
                        "fit_rows": len(pick), "rows": len(idx)})
        for lo in range(0, len(idx), 20_000):
            chunk = idx[lo:lo + 20_000]
            order = np.argsort(rows.row.values[chunk])
            got = np.asarray(vec[rows.row.values[chunk][order]], dtype=np.float64)
            out = np.empty((len(chunk), N_PC))
            out[order] = pca.transform(got)
            pcs[chunk] = out
        print(role, len(idx), "rows; explained", pca.explained_variance_ratio_.round(3), flush=True)
    for c in range(N_PC):
        rows[f"pc{c + 1}"] = pcs[:, c]
    rows.drop(columns="row").to_parquet(OUT / "signals.parquet", index=False)
    pd.DataFrame(var).to_csv(OUT / "pca_variance.csv", index=False)
    print("wrote", OUT / "signals.parquet", len(rows))


if __name__ == "__main__":
    main()
