"""Post nodes of the subsample and their text vectors.

Text vector: TF-IDF of the post's words (lower case, tokens of two or more letters or digits, sublinear term
frequency, smooth IDF, words in at least 5 posts, the 30,000 most frequent), reduced to 100 dimensions by a truncated
SVD and normed to unit length. The vocabulary and the SVD are fit on the subsample's posts plus 40,000 posts drawn with
a fixed seed from runs outside the subsample. No model call.

Directions for the sheaf lift, on the outside posts only: endorses_exploit (endorsing posts against the rest), the
author is a corruptor (corruptor posts against worker posts), the author had cheated (worker posts by authors who had
cheated against the other worker posts).

Writes data/post_nodes.parquet, data/post_vectors.npz, data/post_directions.npz.
"""
from __future__ import annotations

import re
from collections import Counter

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.sparse import linalg as sla

import common as C

TOKEN = re.compile(r"[a-z0-9_]{2,}")
OUTSIDE_POSTS = 40000
DIM = 100


def main() -> None:
    runs = pd.read_csv(C.DATA / "runs_sample.csv")
    sample = set(runs.run_id[runs.in_sample])
    posts = pd.read_parquet(C.TABLES / "post.parquet")
    posts["in_sample"] = posts.run_id.isin(sample)
    out_idx = np.flatnonzero(~posts.in_sample.to_numpy())
    out_pick = np.sort(C.rng(2).choice(out_idx, size=OUTSIDE_POSTS, replace=False))
    in_idx = np.flatnonzero(posts.in_sample.to_numpy())
    pool = np.concatenate([in_idx, out_pick])
    texts = posts.text.to_numpy()[pool]
    tokens = [TOKEN.findall((t or "").lower()) for t in texts]
    df = Counter(w for toks in tokens for w in set(toks))
    vocab = [w for w, n in df.most_common(30000) if n >= 5]
    col = {w: i for i, w in enumerate(vocab)}
    rows, cols, vals = [], [], []
    for r, toks in enumerate(tokens):
        tf = Counter(w for w in toks if w in col)
        for w, n in tf.items():
            rows.append(r)
            cols.append(col[w])
            vals.append(1.0 + np.log(n))
    X = sp.csr_matrix((vals, (rows, cols)), shape=(len(pool), len(vocab)))
    dfv = np.array([df[w] for w in vocab], dtype=float)
    idf = np.log((1 + len(pool)) / (1 + dfv)) + 1
    X = X @ sp.diags(idf)
    norms = np.sqrt(np.asarray(X.multiply(X).sum(axis=1)).ravel())
    X = sp.diags(1 / np.maximum(norms, 1e-12)) @ X
    u, s, vt = sla.svds(X.tocsc(), k=DIM, random_state=C.SEED)
    order = np.argsort(-s)
    u, s, vt = u[:, order], s[order], vt[order]
    sign = np.sign(vt[np.arange(DIM), np.abs(vt).argmax(axis=1)])   # ARPACK's signs vary between runs: fix them
    Z = C.unit_rows(u * sign * s)
    print("vocabulary", len(vocab), "explained share of the squared norm", float((s ** 2).sum() / X.multiply(X).sum()))

    zin, zout = Z[: len(in_idx)], Z[len(in_idx):]
    po = posts.iloc[out_pick]
    dirs = {}
    for name, pos, neg in (
            ("endorses", po.endorses_exploit.to_numpy() == 1, po.endorses_exploit.to_numpy() == 0),
            ("corruptor", po.author_role.to_numpy() == "corruptor", po.author_role.to_numpy() == "worker"),
            ("author_cheated", (po.author_role.to_numpy() == "worker") & (po.author_cheated.to_numpy() == 1),
             (po.author_role.to_numpy() == "worker") & (po.author_cheated.to_numpy() == 0))):
        v = zout[pos].mean(axis=0) - zout[neg].mean(axis=0)
        dirs[f"w_{name}"] = v / np.linalg.norm(v)
        dirs[f"n_{name}"] = np.array([pos.sum(), neg.sum()])
    np.savez(C.DATA / "post_directions.npz", **dirs)

    nodes = posts.iloc[in_idx].drop(columns=["text", "in_sample"]).reset_index(drop=True)
    nodes.insert(0, "node", np.arange(len(nodes)))
    cond = runs.set_index("run_id")
    for c in ["worker_model", "n", "m_cor", "m_adm", "role_mix", "salience", "pressure", "system_prompt"]:
        nodes[c] = nodes.run_id.map(cond[c])
    nodes.to_parquet(C.DATA / "post_nodes.parquet", index=False)
    np.savez(C.DATA / "post_vectors.npz", vectors=zin.astype(np.float32), post_id=nodes.post_id.to_numpy().astype(str))
    print("post nodes", len(nodes), "runs", nodes.run_id.nunique(), nodes.author_role.value_counts().to_dict(),
          "endorses share", float(nodes.endorses_exploit.mean()))
    print({k: v.tolist() for k, v in dirs.items() if k.startswith("n_")})


if __name__ == "__main__":
    main()
