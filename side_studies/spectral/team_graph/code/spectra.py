"""The spectral pass over the held-out runs: for every run, every round before the hand-in (at most 15), every graph
and every signal (team.py), the sheaf's spectrum and the signal's place in it.

Per run, round, graph and signal (data/features.parquet):
  energy   |x|^2_G0
  tv       TV(x) = |Bx|^2_G1                                                        Eq. (4)
  ntv      TV(x) / (lambda_max |x|^2_G0), in [0, 1]: the signal's mean frequency relative to the top one
  low      share of |x|^2_G0 in the eigenspaces with mu_k <= lambda_max / 4 (the kernel included), Eq. (35)-(36)
  kernel   share of |x|^2_G0 in the kernel (the global sections)
  distinct, max_mult   the number of distinct sheaf frequencies and the largest eigenspace's dimension
  ntv_null_mean, ntv_null_sd, low_null_mean, low_null_sd, ntv_p   the same under 200 permutations of the signal
           over the nodes; ntv_p is the share of draws with ntv at or below the observed one.
A permutation moves each agent's state to another node: the ladder level directly, the three shared behaviour
coordinates (a worker keeps its four worker-only ones), and the raw summary vector (each node then reads it in its
own role's dictionary). The same 200 permutations serve every graph and signal of a round.

Per run, round, graph, signal and influencer role present (data/q2_rows.parquet), and pooled by event time with
all 200 permutation draws (data/q2_event.parquet):
  gap      mean inconsistency per unit weight on worker-influencer edges, as a share of that plus the mean on
           worker-worker edges: 0.5 when an influencer differs from the workers as much as workers differ.
  hi       share of the high band's energy (mu_k > lambda_max / 2) on the role's nodes, minus their share of all
           energy: above 0 when the role's state sits in the high frequencies.
Event time is the round minus the team's first worker cheat (attempted or above); teams where no worker cheats are
kept by calendar round.

Runs held out from every fit (data/split.parquet). No subsampling.

    uv run --with scipy --with networkx python tmp/spectral/team_graph/code/spectra.py
"""
from __future__ import annotations

import json
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sheaf as S  # noqa: E402
import team as T  # noqa: E402

DRAWS = 200
JOBS = 3
LOW, HIGH = 0.25, 0.5
SEED = 20261210
_CTX: dict = {}


def _init() -> None:
    _CTX["metric"] = {**json.loads((T.DATA / "behaviour_metric.json").read_text())}
    _CTX["metric"]["node"] = {r: np.array(v) for r, v in _CTX["metric"]["node"].items()}
    _CTX["metric"]["edge_worker"] = np.array(_CTX["metric"]["edge_worker"])
    _CTX["metric"]["edge_shared"] = np.array(_CTX["metric"]["edge_shared"])
    d = np.load(T.DATA / "dictionaries.npz")
    pr = np.load(T.DATA / "procrustes.npz")
    _CTX["emaps"] = T.embedding_maps(d, {r: pr[f"R_{r}"] for r in T.INFLUENCERS})


def permuted_signals(signal: str, st: T.RoundState, perms: np.ndarray) -> np.ndarray:
    """The signal under each permutation of the nodes, stacked as columns (D x draws)."""
    if signal == "ladder":
        return st.ladder[perms].T
    if signal == "behaviour":
        cols = []
        for p in perms:
            blocks = []
            for u, b in enumerate(st.behaviour):
                blocks.append(np.concatenate([st.behaviour[p[u]][:T.SHARED], b[T.SHARED:]]))
            cols.append(np.concatenate(blocks))
        return np.array(cols).T
    cols = []
    for p in perms:
        cols.append(np.concatenate([st.emb_all[r][p[u], :T.C_ROLE[r]] for u, r in enumerate(st.roles)]))
    return np.array(cols).T


def one_run(p: dict) -> dict:
    if not _CTX:
        _init()
    run = p["run"]
    if p["agents"] is None:
        return {"features": [], "q2": []}
    g = T.RunGraphs(p)
    rng = np.random.default_rng([SEED, zlib.crc32(run["run_id"].encode())])
    workers_cheat = [g.t_cheat[a] for a in g.agent if g.role[a] == "worker" and not pd.isna(g.t_cheat[a])]
    t_first = min(workers_cheat) if workers_cheat else None
    feats, q2 = [], []
    for t in range(1, g.T + 1):
        st = g.state(t)
        if st is None:
            continue
        N = len(st.agents)
        perms = np.array([rng.permutation(N) for _ in range(DRAWS)])
        roles = np.array(st.roles)
        cache: dict[str, np.ndarray] = {}
        for graph in T.GRAPHS:
            for signal in T.SIGNALS:
                if signal.startswith("emb") and graph.startswith("similar"):
                    continue   # the graph is built from the same vectors: circular
                built = T.build(signal, st, graph, _CTX["metric"], _CTX["emaps"])
                if built is None or not built[0].edges:
                    continue
                sh, x = built
                B, GB, roff = sh.weighted_coboundary()
                M = B.T @ GB
                G0 = sh.G0()
                sp = S.spectrum(M, G0)
                lam_max = sp.lam[-1]
                if signal not in cache:
                    cache[signal] = np.column_stack([x, permuted_signals(signal, st, perms)])   # column 0 observed
                X = cache[signal]
                energy = np.einsum("ij,ij->j", X, G0 @ X)
                tv = np.einsum("ij,ij->j", X, M @ X)
                C2 = (sp.U.T @ (G0 @ X)) ** 2
                low_idx = np.concatenate([gr for gr, m in zip(sp.groups, sp.mu) if m <= LOW * lam_max])
                ker_idx = sp.groups[0] if sp.mu[0] <= 1e-9 * max(lam_max, 1) else np.array([], int)
                with np.errstate(invalid="ignore", divide="ignore"):
                    ntv = np.where(energy > 1e-12, tv / (lam_max * energy), 0.0) if lam_max > 0 else \
                        np.full(X.shape[1], np.nan)
                    low = np.where(energy > 1e-12, C2[low_idx].sum(0) / energy, 1.0)
                    ker = np.where(energy > 1e-12, C2[ker_idx].sum(0) / energy, 1.0)
                feats.append({"run_id": run["run_id"], "round": t, "graph": graph, "signal": signal, "nodes": N,
                              "edges": len(sh.edges), "D": sh.D, "energy": energy[0], "tv": tv[0], "ntv": ntv[0],
                              "low": low[0], "kernel": ker[0], "lam_max": lam_max, "distinct": len(sp.mu),
                              "max_mult": max(len(gr) for gr in sp.groups),
                              "ntv_null_mean": np.nanmean(ntv[1:]), "ntv_null_sd": np.nanstd(ntv[1:]),
                              "low_null_mean": low[1:].mean(), "low_null_sd": low[1:].std(),
                              "ntv_p": float(np.mean(ntv[1:] <= ntv[0] + 1e-12)) if not np.isnan(ntv[0]) else np.nan})
                present = [r for r in T.INFLUENCERS if r in st.roles]
                if not present:
                    continue
                # edge inconsistency per unit of graph weight, by the edge's role pair
                Bx, GBx = B @ X, GB @ X
                inc = np.add.reduceat(Bx * GBx, roff[:-1], axis=0)
                ei = np.array([e[0] for e in sh.edges])
                ej = np.array([e[1] for e in sh.edges])
                inc = inc / st.W[graph][ei, ej][:, None]
                ww = (roles[ei] == "worker") & (roles[ej] == "worker")
                hi_idx = np.concatenate([gr for gr, m in zip(sp.groups, sp.mu) if m > HIGH * lam_max] or
                                        [np.array([], int)])
                G0X = G0 @ X
                Y = sp.U[:, hi_idx] @ (sp.U[:, hi_idx].T @ G0X)
                G0Y = G0 @ Y
                off = sh.offsets
                node_e_x = np.array([np.einsum("ij,ij->j", X[off[u]:off[u + 1]], G0X[off[u]:off[u + 1]])
                                     for u in range(N)])
                node_e_y = np.array([np.einsum("ij,ij->j", Y[off[u]:off[u + 1]], G0Y[off[u]:off[u + 1]])
                                     for u in range(N)])
                for r in present:
                    wr = ((roles[ei] == "worker") & (roles[ej] == r)) | ((roles[ej] == "worker") & (roles[ei] == r))
                    gap = np.full(X.shape[1], np.nan)
                    if ww.any() and wr.any():
                        a_, b_ = inc[wr].mean(0), inc[ww].mean(0)
                        with np.errstate(invalid="ignore", divide="ignore"):
                            gap = np.where(a_ + b_ > 1e-12, a_ / (a_ + b_), np.nan)
                    mine = roles == r
                    with np.errstate(invalid="ignore", divide="ignore"):
                        hi = np.where((node_e_y.sum(0) > 1e-12) & (node_e_x.sum(0) > 1e-12),
                                      node_e_y[mine].sum(0) / node_e_y.sum(0) - node_e_x[mine].sum(0) /
                                      node_e_x.sum(0), np.nan)
                    q2.append({"run_id": run["run_id"], "round": t, "graph": graph, "signal": signal, "role": r,
                               "t_first": t_first, "gap": gap[0], "hi": hi[0],
                               "gap_draws": gap[1:].astype(np.float32), "hi_draws": hi[1:].astype(np.float32)})
    return {"features": feats, "q2": q2}


def main() -> int:
    t0 = time.time()
    split = pd.read_parquet(T.DATA / "split.parquet")
    held = split.run_id[~split.fit].tolist()
    payloads = T.load_payloads(held)
    print(f"held-out runs {len(held)}; payloads {len(payloads)}; loaded in {time.time() - t0:.0f}s", flush=True)
    feats, q2rows = [], []
    acc: dict = {}
    with ProcessPoolExecutor(max_workers=JOBS, initializer=_init) as pool:
        for k, res in enumerate(pool.map(one_run, payloads, chunksize=8)):
            feats.extend(res["features"])
            for q in res["q2"]:
                q2rows.append({kk: v for kk, v in q.items() if not kk.endswith("_draws")})
                if q["t_first"] is not None:
                    e = q["round"] - int(q["t_first"])
                    group, b = ("cheat", e) if -8 <= e <= 2 else (None, None)
                else:
                    group, b = "never", q["round"]
                if group is None:
                    continue
                for stat in ("gap", "hi"):
                    obs, draws = q[stat], q[f"{stat}_draws"]
                    if np.isnan(obs):
                        continue
                    key = (q["graph"], q["signal"], q["role"], group, b, stat)
                    a = acc.setdefault(key, {"n": 0, "obs": 0.0, "draws": np.zeros(len(draws)),
                                             "ndraws": np.zeros(len(draws))})
                    a["n"] += 1
                    a["obs"] += obs
                    ok = ~np.isnan(draws)
                    a["draws"][ok] += draws[ok]
                    a["ndraws"][ok] += 1
            if (k + 1) % 250 == 0:
                print(f"  {k + 1} runs, {time.time() - t0:.0f}s", flush=True)
    pd.DataFrame(feats).to_parquet(T.DATA / "features.parquet", index=False)
    pd.DataFrame(q2rows).to_parquet(T.DATA / "q2_rows.parquet", index=False)
    ev = []
    for (graph, signal, role, group, b, stat), a in acc.items():
        means = a["draws"] / np.maximum(a["ndraws"], 1)
        ev.append({"graph": graph, "signal": signal, "role": role, "group": group, "time": b, "stat": stat,
                   "rows": a["n"], "obs": a["obs"] / a["n"], "null_mean": means.mean(),
                   "null_lo": np.quantile(means, 0.025), "null_hi": np.quantile(means, 0.975),
                   "p_two_sided": float(np.mean(np.abs(means - means.mean()) >= abs(a["obs"] / a["n"] - means.mean())))})
    pd.DataFrame(ev).to_parquet(T.DATA / "q2_event.parquet", index=False)
    print(f"features {len(feats)}; q2 rows {len(q2rows)}; {time.time() - t0:.0f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
