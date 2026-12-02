"""Embeddings of a source's texts: the raw rounds, or one summarizer's summaries, by a model that runs on the Mac.

    ids, vectors = embed_source(plan, "hy4-flash-openrouter", rounds)   # unit vectors, one row per round summarized
    source_texts(plan, "raw", rounds)                                    # {round id: text}

out/embeddings/<source>.npz keeps the ids, a hash of each text and the vectors; a later call embeds only the texts
whose hash changed. The model comes from the plan (`embedder`) and its name is stored, so a change of model embeds
everything again.
"""
from __future__ import annotations

from functools import cache
from pathlib import Path

import numpy as np

from semantic_mapping.agent_rounds import AgentRound
from semantic_mapping.experiment_plan import Plan
from semantic_mapping.round_summaries import load_summaries, text_hash

BATCH = 8


@cache
def encoder(name: str):
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(name)
    model.max_seq_length = min(model.max_seq_length or 8192, 8192)
    return model


def summaries_file(plan: Plan, source: str) -> Path:
    return plan.out / "summaries" / f"{source}.jsonl"


def source_texts(plan: Plan, source: str, rounds: list[AgentRound]) -> dict[str, str]:
    """{round id: text} for one source, in the rounds' order; a summarizer gives only the rounds it summarized."""
    if source == "raw":
        return {r.id: r.text for r in rounds}
    rows = load_summaries(summaries_file(plan, source))
    return {r.id: rows[r.id]["summary"] for r in rounds if r.id in rows}


def sources_with_text(plan: Plan) -> list[str]:
    """The raw rounds, then each of the plan's summarizers that has summaries."""
    return ["raw", *(s for s in plan.sources[1:] if load_summaries(summaries_file(plan, s)))]


def embed_texts(texts: list[str], model_name: str) -> np.ndarray:
    if not texts:
        return np.zeros((0, 0), dtype=np.float32)
    vectors = encoder(model_name).encode(texts, batch_size=BATCH, normalize_embeddings=True, show_progress_bar=False)
    return np.asarray(vectors, dtype=np.float32)


def embed_source(plan: Plan, source: str, rounds: list[AgentRound]) -> tuple[list[str], np.ndarray]:
    texts = source_texts(plan, source, rounds)
    ids, hashes = list(texts), [text_hash(t) for t in texts.values()]
    path = plan.out / "embeddings" / f"{source}.npz"
    known: dict[tuple[str, str], np.ndarray] = {}
    if path.exists():
        stored = np.load(path, allow_pickle=False)
        if str(stored["model"]) == plan.embedder:
            known = {(i, h): v for i, h, v in zip(stored["ids"], stored["hashes"], stored["vectors"])}
    missing = [k for k, key in enumerate(zip(ids, hashes)) if key not in known]
    fresh = embed_texts([texts[ids[k]] for k in missing], plan.embedder)
    for k, vector in zip(missing, fresh):
        known[(ids[k], hashes[k])] = vector
    vectors = np.stack([known[key] for key in zip(ids, hashes)]) if ids else np.zeros((0, 0), dtype=np.float32)
    if missing or not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(path, ids=np.array(ids), hashes=np.array(hashes), vectors=vectors, model=np.array(plan.embedder))
    return ids, vectors
