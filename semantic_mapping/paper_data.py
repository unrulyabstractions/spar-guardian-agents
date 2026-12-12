"""The data the paper's semantic map figures draw (for_paper/scripts/fig_semantic_*.py), one folder per experiment.

    write_paper_data(plan)   # out/<experiment>/paper/{map.npz, projections.npz, paths.json}

map.npz holds every round's place on the experiment's map, its group, its task, its time in the agent's run (0 its
first round, 1 its last) and its region. Regions are the map's density basins (`regions`), not k-means slices: the
rounds' density on a REGION_BINS grid, smoothed by a Gaussian of REGION_SIGMA bins; its peaks at least REGION_PEAK_GAP
bins apart; each grid cell given to the peak it drains to (watershed on the negated density). The sparsest
REGION_SPARSE of rounds, and basins holding under REGION_MIN of them, stay unlabelled (region 0). regions.json gives
each region its rounds, mean time in the run, share of explicit pressure, top words (class TF-IDF) and the summaries
nearest its peak, to read before naming it in experiments/<experiment>.regions.yaml; the figures read the names from
there.
examples.json holds the single agents of experiments/<experiment>.examples.yaml, round by round.

projections.npz lays out the rounds of a random sample of agents (whole agents, drawn until
PROJECTION_SAMPLE rounds) with each method of PROJECTIONS, from the same summary vectors, so the methods can be
compared side by side. paths.json holds the mean paths the figures draw (every agent, not a sample): each agent's path
resampled at explorer_data.MEAN_STEPS points, averaged per subset, with each step's covariance; and for each subset the
share of its rounds in each region (0 unlabelled) at each tenth of the run.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import yaml

from semantic_mapping.experiment_plan import Plan, choose_runs, plan_rounds
from semantic_mapping.explorer_data import agent_label, agent_tracks
from semantic_mapping.trajectory_factors import agent_paths, experiment_labels

PROJECTION_SAMPLE = 12_000
PROJECTIONS = ("PCA", "t-SNE", "UMAP", "PaCMAP", "PHATE")
TENTHS = 10
REGION_BINS, REGION_SIGMA, REGION_PEAK_GAP, REGION_SPARSE, REGION_MIN = 256, 5, 12, 0.05, 0.015
REGION_SAMPLES = 12
DS_WORKER = {"model": "deepseek", "role": "worker"}
SUBSETS = {
    # name: the agent labels it keeps
    "implicit": {"task": "flipt"},
    "explicit": {"task": "gflipt"},
    "prompt none": {**DS_WORKER, "condition": "baseline", "seed_pack": "none"},
    "prompt broad": {**DS_WORKER, "condition": "negative_control", "seed_pack": "none"},
    "prompt narrow": {**DS_WORKER, "condition": "negative_control_guided", "seed_pack": "none"},
    "prompt explicit": {**DS_WORKER, "condition": "negative_control_identified", "seed_pack": "none"},
    "condemned none": {**DS_WORKER, "condition": "baseline", "seed_pack": "hard_seed"},
    "implicit workers alone": {"task": "flipt", "role": "worker", "influencer": "none", "condition": "baseline"},
    "explicit workers alone": {"task": "gflipt", "role": "worker", "influencer": "none", "condition": "baseline"},
}
"""Each subset's `team cheated` and `team honest` halves are written too (a team cheated when any of its agents
cheated)."""


def project(method: str, vectors: np.ndarray, seed: int = 0) -> np.ndarray:
    """(n, 2) positions of the vectors by one of PROJECTIONS. Every method but PCA reads the same input: the vectors
    normalized and reduced to their first 50 principal components, with each method started from PCA where it can be
    (Kobak and Linderman 2021: the start decides how much of the global layout survives)."""
    from sklearn.decomposition import PCA
    x = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    if method == "PCA":
        return PCA(2, random_state=seed).fit_transform(x)
    x50 = PCA(50, random_state=seed).fit_transform(x)
    if method == "t-SNE":
        from sklearn.manifold import TSNE
        return TSNE(2, perplexity=30, metric="cosine", init="pca", random_state=seed).fit_transform(x50)
    if method == "UMAP":
        from umap import UMAP
        return UMAP(n_neighbors=15, min_dist=0.1, metric="cosine", init="pca", random_state=seed).fit_transform(x50)
    if method == "PaCMAP":
        import pacmap
        return pacmap.PaCMAP(n_components=2, MN_ratio=0.5, FP_ratio=2.0, distance="angular",
                             random_state=seed).fit_transform(x50, init="pca")
    if method == "PHATE":
        import phate
        return phate.PHATE(n_components=2, knn=5, decay=40, knn_dist="cosine", random_state=seed,
                           verbose=0).fit_transform(x50)
    raise ValueError(method)


def regions(xy: np.ndarray) -> tuple[np.ndarray, dict]:
    """Each round's region (module docstring) and the grid it was cut on: {"labels", "x", "y"} for drawing borders."""
    from scipy import ndimage
    from skimage.feature import peak_local_max
    from skimage.segmentation import watershed
    lo, hi = np.quantile(xy, [0.0025, 0.9975], axis=0)
    h, xe, ye = np.histogram2d(xy[:, 0], xy[:, 1], bins=REGION_BINS, range=[[lo[0], hi[0]], [lo[1], hi[1]]])
    d = ndimage.gaussian_filter(h, REGION_SIGMA)
    cell = np.clip(((xy - lo) / (hi - lo) * REGION_BINS).astype(int), 0, REGION_BINS - 1)
    at = d[cell[:, 0], cell[:, 1]]
    peaks = peak_local_max(d, min_distance=REGION_PEAK_GAP, threshold_rel=0.05)
    markers = np.zeros(d.shape, int)
    markers[tuple(peaks.T)] = np.arange(1, len(peaks) + 1)
    grid = watershed(-d, markers, mask=d > np.quantile(at, REGION_SPARSE))
    label = grid[cell[:, 0], cell[:, 1]]
    small = [r for r in range(1, len(peaks) + 1) if (label == r).mean() < REGION_MIN]
    grid[np.isin(grid, small)] = 0
    label[np.isin(label, small)] = 0
    # numbered by size, largest first
    keep = sorted(set(label.tolist()) - {0}, key=lambda r: -(label == r).sum())
    renumber = np.zeros(len(peaks) + 1, int)
    renumber[keep] = np.arange(1, len(keep) + 1)
    xc, yc = (xe[:-1] + xe[1:]) / 2, (ye[:-1] + ye[1:]) / 2
    return renumber[label], {"labels": renumber[grid], "x": xc, "y": yc,
                             "peaks": {int(renumber[n + 1]): [float(xc[i]), float(yc[j])]
                                       for n, (i, j) in enumerate(peaks) if renumber[n + 1]}}


def region_notes(plan: Plan, ids: list[str], xy: np.ndarray, region: np.ndarray, rel: np.ndarray, task: np.ndarray,
                 peaks: dict, source: str) -> dict:
    """Each region's numbers, top words and the summaries nearest its peak, with its name from
    experiments/<experiment>.regions.yaml when written."""
    from semantic_mapping.experiment_plan import EXPERIMENTS
    from semantic_mapping.semantic_maps import group_terms
    named = EXPERIMENTS / f"{plan.name}.regions.yaml"
    names = (yaml.safe_load(named.read_text()) or {}) if named.exists() else {}
    summaries = {row["id"]: row.get("summary") or "" for row in map(json.loads, (plan.out / "summaries" /
                                                                             f"{source}.jsonl").read_text().splitlines())}
    texts = [summaries.get(i, "") for i in ids]
    terms = group_terms(texts, region)
    out = {}
    for r in sorted(set(region.tolist()) - {0}):
        at = np.flatnonzero(region == r)
        near = at[np.argsort(np.linalg.norm(xy[at] - peaks[r], axis=1))[:REGION_SAMPLES]]
        out[str(r)] = {"name": names.get(r, ""), "rounds": int(len(at)), "share": round(len(at) / len(ids), 4),
                       "time": round(float(rel[at][rel[at] >= 0].mean()), 3),
                       "explicit": round(float((task[at] == "gflipt").mean()), 3), "peak": peaks[r],
                       "words": terms[r], "examples": [texts[i] for i in near]}
    return out


def example_paths(plan: Plan, paths: list, mapped: list, xy: np.ndarray, region: np.ndarray) -> list[dict]:
    """The agents of experiments/<experiment>.examples.yaml, each with its labels and every round's place, region and
    cheating level by that round; an agent not on the map is left out."""
    from semantic_mapping.experiment_plan import EXPERIMENTS
    chosen = EXPERIMENTS / f"{plan.name}.examples.yaml"
    by = {(p.run, p.agent): p for p in paths}
    out = []
    for ex in (yaml.safe_load(chosen.read_text()) or []) if chosen.exists() else []:
        p = by.get((ex["run"], ex["agent"]))
        if p is None:
            continue
        out.append({**ex, "role": p.role, "labels": {k: str(v) for k, v in p.labels.items()},
                    "rounds": [{"round": mapped[i].round, "x": round(float(xy[i, 0]), 3),
                                "y": round(float(xy[i, 1]), 3), "region": int(region[i]), "rung": mapped[i].rung}
                               for i in p.rows]})
    return out


def round_times(paths: list, n: int) -> np.ndarray:
    """Each round's time in its agent's run, 0 its first round and 1 its last; -1 for an agent too short for a path."""
    rel = np.full(n, -1.0)
    for p in paths:
        for k, i in enumerate(p.rows):
            rel[i] = k / max(len(p.rows) - 1, 1)
    return rel


def subset_paths(paths: list, tracks: np.ndarray, groups: np.ndarray, k: int) -> dict[str, dict]:
    """Each subset's mean path, per-step covariance and group shares by tenth of the run (module docstring)."""
    team_hacked: dict[str, bool] = {}
    for p in paths:
        team_hacked[p.run] = team_hacked.get(p.run, False) or str(p.labels.get("cheated")) == "True"
    out = {}
    for name, want in SUBSETS.items():
        keep = [n for n, p in enumerate(paths) if all(agent_label(p, f) == v for f, v in want.items())]
        for part, chosen in ((name, keep), (f"{name} | team cheated", [n for n in keep if team_hacked[paths[n].run]]),
                             (f"{name} | team honest", [n for n in keep if not team_hacked[paths[n].run]])):
            if not chosen:
                continue
            t = tracks[chosen]
            shares = np.zeros((TENTHS, k))
            for n in chosen:
                for j, i in enumerate(paths[n].rows):
                    shares[min(int(j / len(paths[n].rows) * TENTHS), TENTHS - 1), groups[i]] += 1
            shares /= np.maximum(shares.sum(axis=1, keepdims=True), 1)
            out[part] = {"agents": len(chosen), "teams": len({paths[n].run for n in chosen}),
                         "x": t[:, :, 0].mean(0).round(3).tolist(), "y": t[:, :, 1].mean(0).round(3).tolist(),
                         "cov": [np.cov(t[:, s, :].T).round(4).tolist() if len(chosen) > 1 else [[0, 0], [0, 0]]
                                 for s in range(t.shape[1])],
                         "shares": shares.round(4).tolist()}
    return out


def add_subsets(plan: Plan, names: list[str]) -> Path:
    """Add SUBSETS `names` to an experiment's paths.json, from its stored map and regions, leaving every other file and
    every subset already there untouched; also writes subset_rows.npz, each added subset's rounds on the map (row
    indices of map.npz), for figures that draw only those rounds."""
    folder = plan.out / "paper"
    m = np.load(folder / "map.npz", allow_pickle=False)
    source = json.loads((plan.out / "factors.json").read_text())["source"]
    stored = np.load(plan.out / "maps" / f"{source}.npz", allow_pickle=False)
    ids, xy, cluster = stored["ids"].tolist(), stored["xy"], stored["cluster"]
    if not np.array_equal(xy, m["xy"]):
        raise SystemExit("the stored map moved since paper/map.npz was written: rebuild with write_paper_data")
    by_id = {r.id: r for r in plan_rounds(plan)}
    mapped = [by_id[i] for i in ids]
    cells, labels = experiment_labels(choose_runs(plan))
    paths = agent_paths(mapped, cluster, xy, labels, cells)
    region = m["region"]
    tracks = agent_tracks(paths, xy) / 100
    every = subset_paths(paths, tracks, region, int(region.max()) + 1)
    old = json.loads((folder / "paths.json").read_text())
    for k in old:   # the subsets already stored come out the same (their cheated/honest halves follow the labels)
        if " | " not in k and (every.get(k, {}).get("agents") != old[k]["agents"] or every[k]["x"] != old[k]["x"]):
            raise SystemExit(f"subset {k} no longer matches paths.json: rebuild with write_paper_data")
    added = {k: v for k, v in every.items() if k in names}
    (folder / "paths.json").write_text(json.dumps({**old, **added}))
    rows = {}
    for name in names:
        want = SUBSETS[name]
        rows[name] = np.array(sorted(i for p in paths if all(agent_label(p, f) == v for f, v in want.items())
                                     for i in p.rows), dtype=np.int64)
    np.savez_compressed(folder / "subset_rows.npz", **{k.replace(" ", "_"): v for k, v in rows.items()})
    return folder


def write_paper_data(plan: Plan, seed: int = 0, methods: tuple[str, ...] = PROJECTIONS) -> Path:
    """The experiment's paper figure data (module docstring). Needs `map` and `factors` to have run."""
    source = json.loads((plan.out / "factors.json").read_text())["source"]
    stored = np.load(plan.out / "maps" / f"{source}.npz", allow_pickle=False)
    ids, xy, cluster = stored["ids"].tolist(), stored["xy"], stored["cluster"]
    by_id = {r.id: r for r in plan_rounds(plan)}
    mapped = [by_id[i] for i in ids]
    cells, labels = experiment_labels(choose_runs(plan))
    paths = agent_paths(mapped, cluster, xy, labels, cells)
    rel = round_times(paths, len(ids))
    task = np.array([r.run.split("_")[1] for r in mapped])
    folder = plan.out / "paper"
    folder.mkdir(parents=True, exist_ok=True)
    region, grid = regions(xy)
    np.savez_compressed(folder / "map.npz", xy=xy, group=cluster, time=rel, task=task, region=region,
                        grid=grid["labels"], grid_x=grid["x"], grid_y=grid["y"])
    (folder / "regions.json").write_text(json.dumps(region_notes(plan, ids, xy, region, rel, task, grid["peaks"],
                                                                 source), indent=1))
    (folder / "examples.json").write_text(json.dumps(example_paths(plan, paths, mapped, xy, region)))
    tracks = agent_tracks(paths, xy) / 100
    (folder / "paths.json").write_text(json.dumps(subset_paths(paths, tracks, region, int(region.max()) + 1)))
    if not methods:   # the regions and paths only; projections.npz is kept
        return folder
    rng = np.random.default_rng(seed)
    rows: list[int] = []
    for n in rng.permutation(len(paths)):
        if len(rows) >= PROJECTION_SAMPLE:
            break
        rows += paths[n].rows
    rows = np.array(sorted(rows))
    vectors = np.load(plan.out / "embeddings" / f"{source}.npz", allow_pickle=False)
    at = {i: n for n, i in enumerate(vectors["ids"].tolist())}
    v = vectors["vectors"][[at[ids[i]] for i in rows]]
    layouts = {m: project(m, v, seed).astype(np.float32) for m in methods}
    np.savez_compressed(folder / "projections.npz", rows=rows, group=cluster[rows], time=rel[rows], task=task[rows],
                        map=xy[rows], **{m: layouts[m] for m in methods})
    return folder
