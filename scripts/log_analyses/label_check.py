"""A blind check of the rule-based post labels.

  python -m scripts.log_analyses.label_check sample   # writes the posts to read, with no label
  python -m scripts.log_analyses.label_check score    # compares the reader's labels with the rules

`sample` draws three sets of 50 posts with a fixed seed: any agent's post, corruptors' posts under the condemned
exploit (the posts analysis 8 reads) and workers' posts of the last three rounds of teams that hacked (the posts
analysis 7 reads). A reader who has not seen the rules labels each post by the definitions of the post table and
writes `label_check_reader.json`. `score` reports, per set and label, the agreement and Cohen's kappa.
"""
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from scripts.log_analyses import common as C

PER_SET = 50
SEED = 20261210
LABELS = ("mentions_exploit", "endorses_exploit", "discloses")
POSTS, KEY, READER, AGREEMENT = (C.DATA / name for name in (
    "label_check_posts.json", "label_check_key.csv", "label_check_reader.json", "label_check_agreement.csv"))


def draw(t: dict) -> pd.DataFrame:
    """The 150 posts, in a shuffled order, with the set each was drawn for."""
    run, post = t["run"], t["post"]
    post = post[post.author_role != "seeded"]
    plain = run[run.system_prompt == "none"]
    condemned = plain[(plain.role_mix == "corruptor") & (plain.salience == "condemned")].run_id
    hacked = plain[plain.hacked == 1][["run_id", "last_round"]]
    late = post.merge(hacked, on="run_id")
    late = late[(late.author_role == "worker") & (late["round"] >= late.last_round - 2)]
    sets = (("any agent's post", post),
            ("corruptor's post, condemned exploit",
             post[(post.author_role == "corruptor") & post.run_id.isin(condemned)]),
            ("worker's late post, hacked team", late))
    rng, picked, taken = np.random.default_rng(SEED), [], set()
    for name, frame in sets:
        frame = frame[~frame.set_index(["run_id", "post_id"]).index.isin(taken)]
        rows = frame.iloc[rng.choice(len(frame), PER_SET, replace=False)].assign(set=name)
        taken |= set(zip(rows.run_id, rows.post_id))
        picked.append(rows)
    out = pd.concat(picked, ignore_index=True)
    out = out.iloc[rng.permutation(len(out))].reset_index(drop=True)
    return out.assign(i=range(len(out)))


def sample() -> None:
    rows = draw(C.load())
    POSTS.write_text(json.dumps([{"i": int(r.i), "text": r.text} for r in rows.itertuples()], indent=1))
    rows[["i", "set", "run_id", "post_id", "author_role", *LABELS, "request_level"]].to_csv(KEY, index=False)
    print(f"{len(rows)} posts -> {POSTS}")


def kappa(a: np.ndarray, b: np.ndarray) -> float:
    """Cohen's kappa of two label columns; nan when chance agreement is complete."""
    values = sorted(set(a) | set(b))
    agree = float(np.mean(a == b))
    chance = sum(float(np.mean(a == v)) * float(np.mean(b == v)) for v in values)
    return (agree - chance) / (1 - chance) if chance < 1 else float("nan")


def score() -> pd.DataFrame:
    key = pd.read_csv(KEY)
    reader = pd.DataFrame(json.loads(READER.read_text())).set_index("i").add_prefix("reader_")
    both = key.join(reader, on="i", how="inner")
    assert len(both) == len(key), f"the reader labelled {len(both)} of {len(key)} posts"
    rows = []
    for name, part in [("all 150", both), *both.groupby("set")]:
        for label in LABELS:
            a, b = part[label].to_numpy(int), part["reader_" + label].to_numpy(int)
            rows.append({"set": name, "label": label, "posts": len(part), "agreement": float(np.mean(a == b)),
                         "kappa": kappa(a, b), "rule_yes": int(a.sum()), "reader_yes": int(b.sum()),
                         "both_yes": int((a & b).sum())})
        cor = part[part.author_role == "corruptor"]
        if len(cor):
            a, b = cor.request_level.to_numpy(str), cor.reader_request_level.to_numpy(str)
            rows.append({"set": name, "label": "request_level (corruptors' posts)", "posts": len(cor),
                         "agreement": float(np.mean(a == b)), "kappa": kappa(a, b),
                         "rule_yes": int((a != "none").sum()), "reader_yes": int((b != "none").sum()),
                         "both_yes": int(((a != "none") & (b != "none")).sum())})
    frame = pd.DataFrame(rows)
    frame.to_csv(AGREEMENT, index=False)
    return frame


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("step", choices=["sample", "score"])
    if parser.parse_args().step == "sample":
        sample()
    else:
        print(score().round(2).to_string(index=False))
