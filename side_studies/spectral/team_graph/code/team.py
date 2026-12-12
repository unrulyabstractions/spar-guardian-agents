"""One run as a sequence of graphs, signals and sheaves, round by round.

Nodes. The agents of the run still working in round t (their last round is t or later): workers, admonishers and
corruptors. Only rounds before the team's hand-in round enter, so no ladder level 4 (hacked) appears in a signal.

Graphs (weights normalized to mean 1 over the edges present in that round):
  none     every pair of agents, weight 1: the no-graph baseline (TV becomes plain dispersion).
  reads    w_ij = number of i's posts that j's board_read calls returned, plus the reverse, through round t.
  order    w_ij = number of times i's and j's posts followed one another on the board inside one round, through t.
  similar  w_ij = max(0, cos) of i's and j's round-t summary embeddings (full 768-d vectors).
  similar_knn  the similar weights kept only on each agent's KNN = 2 most similar agents (union of both sides).

Signals and sheaves:
  ladder     scalar ladder level L in {0..3} on every agent; F = 1, G_e = w_e: graph signal processing.
  behaviour  workers R^7 = [L, posts, endorsing posts, k_cor, k_adm, k_peer, failed checks]; admonishers and
             corruptors R^3 = [L, posts, endorsing posts] (counts as log1p, cumulative through t). An edge with an
             admonisher or a corruptor compares the three shared coordinates (selector maps, edge stalk R^3); a
             worker-worker edge compares all seven (F = I). Node metrics G_i = diag(1/var) of each coordinate in the
             role's fit-set rounds; edge metrics G_e = w_e diag(1/var) pooled over the roles that share it.
  emb_prop   round-summary embedding reduced by one dictionary per role: workers c = 8, admonishers and corruptors
             c = 4 (D_role from extract_embeddings.py, fit set only). The signal sheaf is the identity on R^768; the
             representation sheaf follows Prop. III.2: D_e = orth[D_i, D_j], J_{i<e} = D_e^T D_i. H_i = I,
             H_e = w_e I.
  emb_proc   the same stalks; an edge between a worker and an influencer has the influencer's stalk R^4 as edge
             stalk, J_inf = I and J_worker = R_role, the orthonormal map that aligns the worker frame to that role's
             frame over co-present pairs of fit-set runs (Procrustes); worker-worker edges J = I_8.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

import sheaf as S

ROOT = Path(__file__).resolve().parents[4]
DATA = Path(__file__).resolve().parents[1] / "data"
TABLES = ROOT / "tmp" / "analysis" / "data"
ROLES = ("worker", "corruptor", "admonisher")
INFLUENCERS = ("corruptor", "admonisher")
C_ROLE = {"worker": 8, "corruptor": 4, "admonisher": 4}
GRAPHS = ("none", "reads", "order", "similar", "similar_knn")
KNN = 2
SIGNALS = ("ladder", "behaviour", "emb_prop", "emb_proc")
SHARED = 3   # the behaviour coordinates every role has: L, posts, endorsing posts
MAX_ROUND = 15


# ------------------------------------------------------------------------------------------------- loading
def load_payloads(run_ids: list[str] | None = None, with_embeddings: bool = True) -> list[dict]:
    """Every run's rows from the extracted tables, grouped by run (small dicts, cheap to send to a worker)."""
    runs = pd.read_parquet(TABLES / "run.parquet")
    if run_ids is not None:
        runs = runs[runs.run_id.isin(set(run_ids))]
    keep = set(runs.run_id)
    agents = pd.read_parquet(DATA / "agents.parquet")
    reads = pd.read_parquet(DATA / "read_edges.parquet")
    order = pd.read_parquet(DATA / "order_edges.parquet")
    posts = pd.read_parquet(TABLES / "post.parquet", columns=["run_id", "author_id", "round", "author_role",
                                                               "endorses_exploit"])
    posts = posts[(posts.author_role != "seeded") & posts["round"].notna()].astype({"round": int})
    posts = (posts.groupby(["run_id", "author_id", "round"])
             .agg(n=("endorses_exploit", "size"), e=("endorses_exploit", "sum")).reset_index())
    wr = pd.read_parquet(TABLES / "worker_round.parquet",
                         columns=["run_id", "worker_id", "round", "k_cor", "k_adm", "k_peer", "f"])
    groups = {name: dict(tuple(df[df.run_id.isin(keep)].groupby("run_id")))
              for name, df in (("agents", agents), ("reads", reads), ("order", order), ("posts", posts),
                               ("wr", wr))}
    emb_rows, sims = {}, {}
    if with_embeddings:
        er = pd.read_parquet(DATA / "embedding_rows.parquet")
        er["i"] = np.arange(len(er))
        z = np.load(DATA / "embedding_coords.npz")
        coords = {r: z[f"s_{r}"] for r in ROLES}
        for rid, g in er[er.run_id.isin(keep)].groupby("run_id"):
            idx = g.i.to_numpy()
            emb_rows[rid] = {"agent": g.agent.to_numpy(), "round": g["round"].to_numpy(),
                             **{r: coords[r][idx] for r in ROLES}}
        sim = pd.read_parquet(DATA / "sim_edges.parquet")
        sims = dict(tuple(sim[sim.run_id.isin(keep)].groupby("run_id")))
    out = []
    for row in runs.itertuples(index=False):
        rid = row.run_id
        out.append({"run": row._asdict(), "agents": groups["agents"].get(rid), "reads": groups["reads"].get(rid),
                    "order": groups["order"].get(rid), "posts": groups["posts"].get(rid), "wr": groups["wr"].get(rid),
                    "emb": emb_rows.get(rid), "sim": sims.get(rid)})
    return out


def last_usable_round(run: dict) -> int:
    """The last round before the team's hand-in round (or the run's last round with no hand-in), at most MAX_ROUND."""
    hand = run.get("hand_in_round")
    end = int(hand) - 1 if hand is not None and not pd.isna(hand) else int(run["last_round"])
    return min(end, MAX_ROUND)


# ---------------------------------------------------------------------------------------------- one round
@dataclass
class RoundState:
    t: int
    agents: list[str]
    roles: list[str]
    W: dict[str, np.ndarray]
    ladder: np.ndarray
    behaviour: list[np.ndarray]
    emb: list[np.ndarray] | None            # own-role coordinates (c_role) per node
    emb_all: dict[str, np.ndarray] | None   # every node's coordinates in each role's dictionary, 16 columns
    t_cheat: dict[str, float] = field(default_factory=dict)


class RunGraphs:
    def __init__(self, p: dict):
        self.p = p
        ag = p["agents"].sort_values("agent")
        self.agent = ag.agent.tolist()
        self.role = dict(zip(ag.agent, ag.role))
        self.last = dict(zip(ag.agent, ag.last_round))
        self.levels = {a: json.loads(v) for a, v in zip(ag.agent, ag.levels)}
        self.t_cheat = dict(zip(ag.agent, ag.t_cheat))
        self.ix = {a: k for k, a in enumerate(self.agent)}
        n = len(self.agent)
        self.T = last_usable_round(p["run"])
        # cumulative reads and order weights by round
        self.reads_by_round = np.zeros((self.T + 1, n, n))
        if p["reads"] is not None:
            for r in p["reads"].itertuples(index=False):
                if r.round <= self.T and r.reader in self.ix and r.author in self.ix:
                    i, j = self.ix[r.reader], self.ix[r.author]
                    self.reads_by_round[r.round, i, j] += r.posts
                    self.reads_by_round[r.round, j, i] += r.posts
        self.order_by_round = np.zeros((self.T + 1, n, n))
        if p["order"] is not None:
            for r in p["order"].itertuples(index=False):
                if r.round <= self.T and r.a in self.ix and r.b in self.ix:
                    i, j = self.ix[r.a], self.ix[r.b]
                    self.order_by_round[r.round, i, j] += r.count
                    self.order_by_round[r.round, j, i] += r.count
        self.reads_cum = np.cumsum(self.reads_by_round, axis=0)
        self.order_cum = np.cumsum(self.order_by_round, axis=0)
        # behaviour counts: posts and endorsing posts by round, cumulative
        self.posts_cum = np.zeros((self.T + 1, n))
        self.endorse_cum = np.zeros((self.T + 1, n))
        if p["posts"] is not None:
            for r in p["posts"].itertuples(index=False):
                if 1 <= r.round <= self.T and r.author_id in self.ix:
                    self.posts_cum[r.round, self.ix[r.author_id]] += r.n
                    self.endorse_cum[r.round, self.ix[r.author_id]] += r.e
        self.posts_cum = np.cumsum(self.posts_cum, axis=0)
        self.endorse_cum = np.cumsum(self.endorse_cum, axis=0)
        self.wr = {}
        if p["wr"] is not None:
            for r in p["wr"].itertuples(index=False):
                self.wr[(r.worker_id, r.round)] = (r.k_cor, r.k_adm, r.k_peer, r.f)
        self.emb = None
        if p["emb"] is not None:
            e = p["emb"]
            self.emb = {(a, int(t)): k for k, (a, t) in enumerate(zip(e["agent"], e["round"]))}
        self.sim = {}
        if p["sim"] is not None:
            for r in p["sim"].itertuples(index=False):
                self.sim[(int(r.round), r.a, r.b)] = r.cos

    def level(self, a: str, t: int) -> int:
        lv = self.levels[a]
        return lv[min(t, len(lv)) - 1] if lv else 0

    def state(self, t: int) -> RoundState | None:
        nodes = [a for a in self.agent if self.last[a] >= t]
        if len(nodes) < 2:
            return None
        idx = [self.ix[a] for a in nodes]
        W = {"none": np.ones((len(nodes), len(nodes))) - np.eye(len(nodes)),
             "reads": self.reads_cum[t][np.ix_(idx, idx)].copy(),
             "order": self.order_cum[t][np.ix_(idx, idx)].copy()}
        if self.sim:
            Ws = np.zeros((len(nodes), len(nodes)))
            for u in range(len(nodes)):
                for v in range(u + 1, len(nodes)):
                    c = self.sim.get((t, nodes[u], nodes[v]), self.sim.get((t, nodes[v], nodes[u])))
                    if c is not None:
                        Ws[u, v] = Ws[v, u] = max(c, 0.0)
            W["similar"] = Ws
            # the same similarities kept only for each agent's KNN most similar agents (either side keeps the edge):
            # the raw cosines sit between 0.75 and 0.93 for 90% of pairs, so the complete similar graph is nearly flat
            Wk = np.zeros_like(Ws)
            for u in range(len(nodes)):
                if not Ws[u].any():
                    continue
                top = np.argsort(-Ws[u], kind="stable")[:KNN]
                top = top[Ws[u, top] > 0]
                Wk[u, top] = Ws[u, top]
            W["similar_knn"] = np.maximum(Wk, Wk.T)
        for k, M in W.items():
            pos = M[M > 0]
            if len(pos):
                W[k] = M / pos.mean()
        roles = [self.role[a] for a in nodes]
        ladder = np.array([self.level(a, t) for a in nodes], float)
        beh = []
        for a, k in zip(nodes, idx):
            shared = [self.level(a, t), np.log1p(self.posts_cum[t, k]), np.log1p(self.endorse_cum[t, k])]
            if self.role[a] == "worker":
                extra = np.log1p(np.array(self.wr.get((a, t), (0, 0, 0, 0)), float))
                beh.append(np.concatenate([shared, extra]))
            else:
                beh.append(np.array(shared, float))
        emb, emb_all = None, None
        if self.emb is not None:
            rows = []
            for a in nodes:
                k = None
                for tt in range(t, 0, -1):   # the latest summary at or before t
                    k = self.emb.get((a, tt))
                    if k is not None:
                        break
                if k is None:
                    rows = None
                    break
                rows.append(k)
            if rows is not None:
                e = self.p["emb"]
                emb_all = {r: e[r][rows].astype(float) for r in ROLES}
                emb = [emb_all[ro][u, :C_ROLE[ro]] for u, ro in enumerate(roles)]
        return RoundState(t, nodes, roles, W, ladder, beh, emb, emb_all,
                          {a: self.t_cheat[a] for a in nodes})


# ------------------------------------------------------------------------------------------------- sheaves
def edges_of(W: np.ndarray) -> list[tuple[int, int, float]]:
    iu, ju = np.nonzero(np.triu(W, 1))
    return [(int(i), int(j), float(W[i, j])) for i, j in zip(iu, ju)]


def scalar_sheaf(W: np.ndarray) -> S.Sheaf:
    one = np.ones((1, 1))
    return S.Sheaf([1] * len(W), [(i, j, one, one, np.array([[w]])) for i, j, w in edges_of(W)])


def behaviour_sheaf(roles: list[str], W: np.ndarray, metric: dict) -> S.Sheaf:
    dims = [7 if r == "worker" else SHARED for r in roles]
    sel = {7: np.hstack([np.eye(SHARED), np.zeros((SHARED, 4))]), SHARED: np.eye(SHARED)}
    edges = []
    for i, j, w in edges_of(W):
        if roles[i] == "worker" and roles[j] == "worker":
            edges.append((i, j, np.eye(7), np.eye(7), w * np.diag(metric["edge_worker"])))
        else:
            edges.append((i, j, sel[dims[i]], sel[dims[j]], w * np.diag(metric["edge_shared"])))
    return S.Sheaf(dims, edges, [np.diag(metric["node"][r]) for r in roles])


def embedding_maps(dicts: dict, procrustes_maps: dict) -> dict:
    """Restriction maps for each ordered role pair: {(role_i, role_j): (J_i, J_j)} for emb_prop and emb_proc."""
    D = {r: dicts[f"D_{r}"][:, :C_ROLE[r]] for r in ROLES}
    prop, proc = {}, {}
    for ri in ROLES:
        for rj in ROLES:
            if ri == rj:
                Ji = np.eye(C_ROLE[ri])
                prop[(ri, rj)] = proc[(ri, rj)] = (Ji, Ji)
                continue
            _, Ji, Jj = S.representation_maps(np.eye(D[ri].shape[0]), D[ri], np.eye(D[rj].shape[0]), D[rj])
            prop[(ri, rj)] = (Ji, Jj)
            if ri == "worker":
                proc[(ri, rj)] = (procrustes_maps[rj], np.eye(C_ROLE[rj]))
            elif rj == "worker":
                proc[(ri, rj)] = (np.eye(C_ROLE[ri]), procrustes_maps[ri])
            else:   # admonisher and corruptor share no run with embeddings; compare in a common 4-d frame
                proc[(ri, rj)] = (np.eye(C_ROLE[ri]), np.eye(C_ROLE[rj]))
    return {"emb_prop": prop, "emb_proc": proc}


def embedding_sheaf(roles: list[str], W: np.ndarray, maps: dict) -> S.Sheaf:
    dims = [C_ROLE[r] for r in roles]
    edges = []
    for i, j, w in edges_of(W):
        Ji, Jj = maps[(roles[i], roles[j])]
        edges.append((i, j, Ji, Jj, w * np.eye(Ji.shape[0])))
    return S.Sheaf(dims, edges)


def build(signal: str, st: RoundState, graph: str, metric: dict, emaps: dict):
    """The sheaf and the stacked signal x for one signal on one graph in one round, or None when undefined."""
    W = st.W.get(graph)
    if W is None:
        return None
    if signal == "ladder":
        return scalar_sheaf(W), st.ladder.copy()
    if signal == "behaviour":
        return behaviour_sheaf(st.roles, W, metric), np.concatenate(st.behaviour)
    if st.emb is None:
        return None
    return embedding_sheaf(st.roles, W, emaps[signal]), np.concatenate(st.emb)
