"""Node signals of our teams for the three formations, from data/signals.parquet (extract_signals.py).

Stalks. A worker's stalk is R^DW: its round summary's first DW worker principal components. An influencer's stalk is
R^DC with DC < DW: the first DC components of its own role's PCA. The worker and influencer stalks thus have their own
coordinates, as the paper's two layers do, and a restriction map V in St(DW, DC) embeds an influencer's state into a
worker's.

Signal of a node in a round. Each agent's vectors are centred on its own mean over the run's rounds, then we subtract its
role's mean centred vector at that round index over the dev runs (round 40 and later share one mean). What is left is
how the agent's round departs from its own run and from the usual course of a round of that number. A round in which an
agent wrote no summary is zero (its mean).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
DATA = Path(__file__).resolve().parents[1] / "data"
DW, DC = 3, 2
MAX_ROUND = 40
ROLE_CODE = {"worker": "worker", "corruptor": "disregulator", "admonisher": "regulator"}


def load_runs() -> pd.DataFrame:
    return pd.read_parquet(ROOT / "tmp/analysis/data/run.parquet")


def load_signals(dw: int = DW, dc: int = DC) -> pd.DataFrame:
    """Every agent-round with its stalk vector `x` (length dw for workers, dc for influencers), centred and detrended."""
    s = pd.read_parquet(DATA / "signals.parquet")
    k = s.role.map(lambda r: dw if r == "worker" else dc).values
    pcs = s[[f"pc{i + 1}" for i in range(max(dw, dc))]].to_numpy(np.float64, copy=True)
    pcs[k == dc, dc:] = 0.0
    if dc > dw:
        raise ValueError("influencer stalk must not be larger")
    cen = pcs - s.assign(**{f"p{i}": pcs[:, i] for i in range(pcs.shape[1])}).groupby(
        ["run_id", "agent"])[[f"p{i}" for i in range(pcs.shape[1])]].transform("mean").to_numpy()
    rcap = np.minimum(s["round"].values, MAX_ROUND)
    trend_df = pd.DataFrame(cen, columns=[f"p{i}" for i in range(cen.shape[1])])
    trend_df["role"], trend_df["r"], trend_df["dev"] = s.role.values, rcap, (s.split.values == "dev")
    trend = trend_df[trend_df.dev].groupby(["role", "r"])[[f"p{i}" for i in range(cen.shape[1])]].mean()
    idx = pd.MultiIndex.from_arrays([s.role.values, rcap])
    sub = trend.reindex(idx).fillna(0.0).to_numpy()
    x = cen - sub
    s = s[["run_id", "agent", "round", "role", "split"]].copy()
    s["x"] = [row[:kk] for row, kk in zip(x, k)]
    return s


def first_post_order(run_id: str, workers: list[str], posts: pd.DataFrame) -> list[str]:
    """Workers by the board sequence number of their first post (round 1 on); silent workers last, by id."""
    p = posts[(posts.run_id == run_id) & posts.author_id.isin(workers)]
    first = p.groupby("author_id").seq.min().to_dict()
    return sorted(workers, key=lambda w: (first.get(w, np.inf), w))


def run_matrix(sig_run: pd.DataFrame, nodes: list[str], dims: list[int], rounds: int | None = None):
    """X (N x T) of one run, the nodes in the given order, rounds 1..T; a missing agent-round is zero. Also the
    presence mask (n_nodes x T)."""
    T = int(rounds or sig_run["round"].max())
    off = np.concatenate([[0], np.cumsum(dims)])
    X = np.zeros((off[-1], T))
    present = np.zeros((len(nodes), T), dtype=bool)
    pos = {a: i for i, a in enumerate(nodes)}
    for a, r, x in zip(sig_run.agent, sig_run["round"], sig_run.x):
        if a in pos and 1 <= r <= T:
            i = pos[a]
            X[off[i]:off[i + 1], r - 1] = x
            present[i, r - 1] = True
    return X, present


def read_share(pairs_run: pd.DataFrame, nodes: list[str]) -> np.ndarray:
    """Symmetric read share between nodes: the mean over the two directions of the share of b's posts that a read
    (a direction where b sent no post is left out)."""
    n = len(nodes)
    pos = {a: i for i, a in enumerate(nodes)}
    share = np.full((n, n), np.nan)
    for a, b, k, tot in zip(pairs_run.reader, pairs_run.author, pairs_run.posts_read, pairs_run.author_posts):
        if a in pos and b in pos and tot > 0:
            share[pos[a], pos[b]] = k / tot
    out = np.nanmean(np.stack([share, share.T]), axis=0)
    return np.nan_to_num(out, nan=0.0)
