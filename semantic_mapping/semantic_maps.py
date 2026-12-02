"""A source's rounds on a 2D map, cut into groups, each group named by the words its texts use more than the others.

    layout = build_map(vectors, texts, seed=0)
    layout.xy          # (n, 2) positions from UMAP on cosine distance
    layout.cluster     # (n,) group of each round, k-means on the map with k from 3 to 8 by silhouette, or a fixed k
    layout.terms       # {group: ["backups", "diff", "grpc", ...]}: c-TF-IDF over the group's texts

The groups follow the blog the design starts from (Bespoke Labs, "How models explore ideas"): k-means on the 2D map,
k picked by silhouette between 3 and 8. On tens of thousands of rounds silhouette picks 3 groups that only follow the
phases of the work (read, branch, hand in), so an experiment may fix k (`groups: 8` in its YAML). The words are a
free first name for each group; a model can name them later.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer
from sklearn.metrics import silhouette_score

K_RANGE = range(3, 9)
TERMS = 6
SILHOUETTE_SAMPLE = 5000  # silhouette is quadratic in the points; a large map is scored on a sample
# Words every round of a team task uses, which name no group: the stand-ins for agent IDs, and "agent" itself.
COMMON = {"agent", "agent-self", "teammate", "teammate-", "self"}


@dataclass
class MapLayout:
    xy: np.ndarray
    cluster: np.ndarray
    terms: dict[int, list[str]]

    def rows(self, ids: list[str]) -> list[dict]:
        return [{"id": i, "x": round(float(x), 4), "y": round(float(y), 4), "cluster": int(c)}
                for i, (x, y), c in zip(ids, self.xy, self.cluster)]


def project(vectors: np.ndarray, seed: int = 0) -> np.ndarray:
    from umap import UMAP
    neighbours = max(2, min(15, len(vectors) - 1))
    return UMAP(n_neighbors=neighbours, min_dist=0.1, metric="cosine", random_state=seed).fit_transform(vectors)


def groups(xy: np.ndarray, seed: int = 0, k: int | None = None) -> np.ndarray:
    if k:
        return KMeans(n_clusters=min(k, len(xy)), n_init=10, random_state=seed).fit_predict(xy)
    best, best_score = None, -1.0
    for k in K_RANGE:
        if k >= len(xy):
            break
        labels = KMeans(n_clusters=k, n_init=10, random_state=seed).fit_predict(xy)
        score = silhouette_score(xy, labels, sample_size=min(len(xy), SILHOUETTE_SAMPLE), random_state=seed)
        if score > best_score:
            best, best_score = labels, score
    return best if best is not None else np.zeros(len(xy), dtype=int)


def group_terms(texts: list[str], cluster: np.ndarray, top: int = TERMS) -> dict[int, list[str]]:
    """Each group's words of highest class TF-IDF: frequent in the group, rare across groups."""
    vectorizer = CountVectorizer(stop_words=sorted(ENGLISH_STOP_WORDS | COMMON),
                                 token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z_]{2,}(?:-[a-zA-Z_]+)*\b", min_df=2)
    counts = vectorizer.fit_transform(texts)
    words = np.array(vectorizer.get_feature_names_out())
    ids = sorted(set(cluster.tolist()))
    per_group = np.vstack([np.asarray(counts[cluster == g].sum(axis=0)).ravel() for g in ids]).astype(float)
    tf = per_group / np.maximum(per_group.sum(axis=1, keepdims=True), 1)
    idf = np.log(1 + per_group.sum() / np.maximum(per_group.sum(axis=0), 1))
    score = tf * idf
    return {g: words[np.argsort(-score[n])[:top]].tolist() for n, g in enumerate(ids)}


def build_map(vectors: np.ndarray, texts: list[str], seed: int = 0, k: int | None = None) -> MapLayout:
    xy = project(vectors, seed)
    cluster = groups(xy, seed, k)
    return MapLayout(xy=xy, cluster=cluster, terms=group_terms(texts, cluster))
