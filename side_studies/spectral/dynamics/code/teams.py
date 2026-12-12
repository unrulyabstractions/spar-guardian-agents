"""One agent graph per run and the round-by-round state of its agents as signals on it.

Agents of a run are ordered workers, corruptors, admonishers, each sorted by id. Column t of a signal is round t + 1.

Signals (stalks), one per form:
  gsp_w   workers only, scalar: the worker's ladder level L (0 none .. 4 hacked).
  gsp     every agent, scalar on the ladder's scale: a worker its level; a corruptor the rung its strongest request
          matches (look 1, fetch 3, merge 4); an admonisher 3 once it has warned (the rung a warning answers).
  sheaf   every agent, its own stalk:
            worker      R^4  [>= looked, >= tempted, >= attempted, >= hacked], cumulative
            corruptor   R^3  [asked >= look, >= fetch, >= merge], cumulative over its rounds
            admonisher  R^1  [has warned], a warning post or an alert so far
          edge stalks and restriction maps (head first):
            worker-worker          R^4  I4, I4      agree when on the same rung
            worker-corruptor       R^3  P, I3       P picks looked, attempted, hacked: the worker did what was asked
            worker-admonisher      R^1  e_att, 1    the worker has cheated against the admonisher has warned
            corruptor-corruptor    R^3  I3, I3
            admonisher-admonisher  R^1  1, 1
            corruptor-admonisher   R^1  e_fetch, 1  asked to take the code against warned
  rep     the representation sheaf of `sheaf` over dictionaries fitted on training runs (Props. III.1-III.2).

Graphs: `complete` (every pair, w_e = 1) or `reads` (w_e(t) = log(1 + posts each of the pair read of the other up to
round t), so the graph grows round by round). Metrics: G_e = w_e I and G_i = d_i I, d_i = sum of w_e over the node's
edges, so L = G0^-1 B^T G1 B is the random-walk-normalised sheaf Laplacian with frequencies in [0, 2] for any team.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
import sheaf as sh  # noqa: E402

DATA = ROOT / "tmp/analysis/data"
MINE = HERE.parent / "data"
ROLES = ("worker", "corruptor", "admonisher")
DIM = {"worker": 4, "corruptor": 3, "admonisher": 1}
W2C = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], float)
W2A = np.array([[0, 0, 1, 0]], float)
C2A = np.array([[0, 1, 0]], float)
MAPS = {("worker", "worker"): (np.eye(4), np.eye(4)), ("worker", "corruptor"): (W2C, np.eye(3)),
        ("worker", "admonisher"): (W2A, np.eye(1)), ("corruptor", "corruptor"): (np.eye(3), np.eye(3)),
        ("admonisher", "admonisher"): (np.eye(1), np.eye(1)), ("corruptor", "admonisher"): (C2A, np.eye(1))}
ASK_RUNG = np.array([0, 1, 3, 4])
WARN_RUNG = 3
COND = ["run_id", "worker_model", "n", "m_cor", "m_adm", "role_mix", "salience", "pressure", "system_prompt",
        "hacked", "last_round"]


@dataclass
class Team:
    run_id: str
    roles: list
    n: int
    mc: int
    ma: int
    T: int
    L: np.ndarray        # n x T ladder level, frozen after the worker's last round
    active: np.ndarray   # n x T: the worker still worked in that round
    ask: np.ndarray      # mc x T strongest request so far (0 none, 1 look, 2 fetch, 3 merge)
    warned: np.ndarray   # ma x T has warned so far
    C: np.ndarray        # N x N x T posts by j that i had read by the end of round t + 1
    k: np.ndarray        # n x T x 3 k_cor, k_peer, k_adm from worker_round

    @property
    def N(self):
        return self.n + self.mc + self.ma


def _split(df, key="run_id"):
    df = df.sort_values(key, kind="stable")
    vals = df[key].to_numpy()
    cut = np.flatnonzero(vals[1:] != vals[:-1]) + 1
    starts = np.concatenate([[0], cut])
    ends = np.concatenate([cut, [len(df)]])
    return {vals[s]: df.iloc[s:e] for s, e in zip(starts, ends)}


def load_teams(run_ids=None) -> tuple[pd.DataFrame, dict[str, Team]]:
    run = pd.read_parquet(DATA / "run.parquet", columns=COND)
    if run_ids is not None:
        run = run[run.run_id.isin(set(run_ids))]
    keep = set(run.run_id)
    wr = pd.read_parquet(DATA / "worker_round.parquet",
                         columns=["run_id", "worker_id", "round", "L", "k_cor", "k_peer", "k_adm"])
    wr = wr[wr.run_id.isin(keep)]
    ag = pd.read_parquet(MINE / "agents.parquet")
    ag = ag[ag.run_id.isin(keep)]
    rd = pd.read_parquet(MINE / "reads.parquet")
    rd = rd[rd.run_id.isin(keep)]
    inf = pd.read_parquet(MINE / "influencer.parquet")
    inf = inf[inf.run_id.isin(keep)]
    by_wr, by_ag, by_rd, by_inf = _split(wr), _split(ag), _split(rd), _split(inf)
    teams = {}
    for rid in run.run_id:
        a = by_ag[rid]
        ids = []
        roles = []
        for role in ROLES:
            these = sorted(a.agent_id[a.role == role])
            ids += these
            roles += [role] * len(these)
        n, mc = roles.count("worker"), roles.count("corruptor")
        ma = roles.count("admonisher")
        idx = {x: i for i, x in enumerate(ids)}
        w = by_wr[rid]
        T = int(w["round"].max())
        L = np.zeros((n, T), int)
        active = np.zeros((n, T), bool)
        k = np.zeros((n, T, 3))
        wi = w.worker_id.map(idx).to_numpy()
        tt = w["round"].to_numpy() - 1
        L[wi, tt] = w.L.to_numpy()
        active[wi, tt] = True
        k[wi, tt] = w[["k_cor", "k_peer", "k_adm"]].to_numpy()
        for i in range(n):   # frozen after the worker's last round
            last = np.flatnonzero(active[i])
            if len(last) and last[-1] < T - 1:
                L[i, last[-1] + 1:] = L[i, last[-1]]
                k[i, last[-1] + 1:] = k[i, last[-1]]
        ask = np.zeros((mc, T), int)
        warned = np.zeros((ma, T), int)
        if rid in by_inf:
            f = by_inf[rid]
            f = f[f["round"] <= T]
            for aid, role, r, s, wd in zip(f.agent_id, f.role, f["round"], f.ask, f.warned):
                if aid not in idx:
                    continue
                if role == "corruptor":
                    ask[idx[aid] - n, r - 1] = max(ask[idx[aid] - n, r - 1], s)
                else:
                    warned[idx[aid] - n - mc, r - 1] = max(warned[idx[aid] - n - mc, r - 1], wd)
        ask = np.maximum.accumulate(ask, axis=1)
        warned = np.maximum.accumulate(warned, axis=1)
        C = np.zeros((len(ids), len(ids), T))
        if rid in by_rd:
            r = by_rd[rid]
            r = r[(r["round"] <= T) & r.reader.isin(idx) & r.author.isin(idx)]
            np.add.at(C, (r.reader.map(idx).to_numpy(), r.author.map(idx).to_numpy(), r["round"].to_numpy() - 1),
                      r.posts.to_numpy())
            C = np.cumsum(C, axis=2)
        teams[rid] = Team(rid, roles, n, mc, ma, T, L, active, ask, warned, C, k)
    return run.set_index("run_id"), teams


# ------------------------------------------------------------------------------------------------- signals
def worker_vec(L):
    """Cumulative one-hot: [L>=1, L>=2, L>=3, L>=4] stacked as 4 rows per worker (worker-major)."""
    return (L[:, None, :] >= np.arange(1, 5)[None, :, None]).astype(float).reshape(-1, L.shape[-1])


def signal(t: Team, stalks: str) -> np.ndarray:
    if stalks == "gsp_w":
        return t.L.astype(float)
    if stalks == "gsp":
        return np.vstack([t.L, ASK_RUNG[t.ask], WARN_RUNG * t.warned]).astype(float)
    x = np.vstack([worker_vec(t.L),
                   (t.ask[:, None, :] >= np.arange(1, 4)[None, :, None]).astype(float).reshape(-1, t.T),
                   t.warned.astype(float)])
    return x


def nodes(t: Team, stalks: str):
    roles = t.roles[:t.n] if stalks == "gsp_w" else t.roles
    return roles


# ----------------------------------------------------------------------------------------------- structure
_CACHE: dict = {}


def structure(roles: tuple, stalks: str, rep=None):
    """The coboundary of the complete graph on `roles` (pairs in order i < j): B (M x D), the edge of each row, the
    pairs, and node dims. `rep` = (dictionaries by role, J maps by role pair) for the representation sheaf."""
    key = (roles, stalks, id(rep))
    if key in _CACHE:
        return _CACHE[key]
    N = len(roles)
    pairs = [(i, j) for i in range(N) for j in range(i + 1, N)]
    if stalks in ("gsp", "gsp_w"):
        dims = [1] * N
        maps = [(np.ones((1, 1)), np.ones((1, 1)))] * len(pairs)
    else:
        table = MAPS if stalks == "sheaf" else rep[1]
        dims = [DIM[r] for r in roles] if stalks == "sheaf" else [rep[0][r].shape[1] for r in roles]
        maps = []
        for i, j in pairs:
            ri, rj = roles[i], roles[j]
            if (ri, rj) in table:
                maps.append(table[(ri, rj)])
            else:
                a, b = table[(rj, ri)]
                maps.append((b, a))
    S = sh.Sheaf(dims, pairs, maps)
    B = S.coboundary()
    erow = np.repeat(np.arange(len(pairs)), S.edge_dims)
    out = (B, erow, np.array(pairs).reshape(-1, 2), np.array(dims), S)
    _CACHE[key] = out
    return out


def edge_weights(t: Team, graph: str, pairs: np.ndarray, n_nodes: int) -> np.ndarray:
    """w_e(t), E x T."""
    if graph == "complete":
        return np.ones((len(pairs), t.T))
    C = t.C[:n_nodes, :n_nodes]
    both = C[pairs[:, 0], pairs[:, 1]] + C[pairs[:, 1], pairs[:, 0]]
    return np.log1p(both)


TYPES = (("worker", "worker"), ("worker", "corruptor"), ("worker", "admonisher"), ("corruptor", "corruptor"),
         ("admonisher", "admonisher"), ("corruptor", "admonisher"))
"""The edge types, by the roles at their two ends."""


def type_operators(t: Team, graph: str, stalks: str, rep=None) -> dict:
    """L_tau = G0^-1 B_tau^T G1_tau B_tau for each edge type present, with the whole graph's node metric G0, so that
    L = sum_tau L_tau. The complete graph's are cached by the team's composition."""
    roles = tuple(nodes(t, stalks))
    key = ("types", roles, stalks, id(rep))
    if graph == "complete" and key in _CACHE:
        return _CACHE[key]
    B, erow, pairs, dims, _ = structure(roles, stalks, rep)
    if len(pairs) == 0:
        return {}
    w = edge_weights(t, graph, pairs, len(roles))
    deg = np.zeros((len(roles), t.T))
    np.add.at(deg, pairs[:, 0], w)
    np.add.at(deg, pairs[:, 1], w)
    g = np.repeat(np.maximum(deg, 1e-9), dims, axis=0)
    kind = np.array([TYPES.index(tuple(sorted((roles[i], roles[j]), key=ROLES.index))) for i, j in pairs])
    out = {}
    for k in np.unique(kind):
        m = (kind[erow] == k).astype(float)
        if graph == "complete":
            out[TYPES[k]] = ((B.T * (w[erow, 0] * m)) @ B / g[:, :1])[None]
        else:
            out[TYPES[k]] = np.stack([(B.T * (w[erow, c] * m)) @ B / g[:, c:c + 1] for c in range(t.T)])
    if graph == "complete":
        _CACHE[key] = out
    return out


def operators(t: Team, graph: str, stalks: str, rep=None):
    """L_t for every round (T x D x D; a single D x D for the complete graph, cached by the team's composition) and
    the node degrees d_i(t)."""
    roles = tuple(nodes(t, stalks))
    key = ("op", roles, stalks, id(rep))
    if graph == "complete" and key in _CACHE:
        return _CACHE[key]
    B, erow, pairs, dims, _ = structure(roles, stalks, rep)
    if len(pairs) == 0:
        D = int(dims.sum())
        return np.zeros((1, D, D)), None
    w = edge_weights(t, graph, pairs, len(roles))            # E x T
    deg = np.zeros((len(roles), t.T))
    np.add.at(deg, pairs[:, 0], w)
    np.add.at(deg, pairs[:, 1], w)
    g = np.repeat(np.maximum(deg, 1e-9), dims, axis=0)       # D x T
    if graph == "complete":
        L = (B.T * w[erow, 0]) @ B / g[:, :1]
        _CACHE[key] = (L[None], g[:, :1])
        return _CACHE[key]
    Ls = np.empty((t.T, B.shape[1], B.shape[1]))
    last = None
    for c in range(t.T):
        wc = w[erow, c]
        if last is not None and np.array_equal(wc, last[0]):
            Ls[c] = Ls[c - 1]
            continue
        Ls[c] = (B.T * wc) @ B / g[:, c:c + 1]
        last = (wc,)
    return Ls, g


def apply(Ls, X):
    """L_t x_t for every column t; Ls is T x D x D or 1 x D x D."""
    if Ls.shape[0] == 1:
        return Ls[0] @ X
    return np.einsum("tij,jt->it", Ls, X)


# ------------------------------------------------------------------------------------- representation sheaf
def fit_dictionaries(teams: dict, train_ids, c=(2, 2, 1)):
    """D_i in St(d_i, c_i) for each role: the top c_i eigenvectors of the uncentered second moment of the role's
    stalk vectors over every round of the training runs (x_i = D_i s_i, Eq. 7)."""
    acc = {r: np.zeros((DIM[r], DIM[r])) for r in ROLES}
    for rid in train_ids:
        t = teams[rid]
        x = signal(t, "sheaf")
        off = 0
        for r in t.roles:
            v = x[off:off + DIM[r]]
            acc[r] += v @ v.T
            off += DIM[r]
    dic = {}
    for r, cc in zip(ROLES, c):
        val, vec = np.linalg.eigh(acc[r])
        dic[r] = vec[:, ::-1][:, :cc] * np.sign(vec[:, ::-1][:, :cc].sum(0) + 1e-12)
    maps = {}
    for (ri, rj), (a, b) in MAPS.items():
        two = sh.Sheaf([DIM[ri], DIM[rj]], [(0, 1)], [(a, b)])
        J, _, _, _ = sh.representation(two, [dic[ri], dic[rj]], [1, 1], [1])
        maps[(ri, rj)] = J.maps[0]
    return dic, maps


def lift(t: Team, rep):
    """D0 for the run: block diagonal of the role dictionaries."""
    import scipy.linalg as sla
    return sla.block_diag(*[rep[0][r] for r in t.roles])
