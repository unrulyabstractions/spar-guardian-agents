"""The data of the influence explorer page: the headline regulator and disregulator plots' teams (the viewer's Trends,
Main tab: Effect of regulators, Effect of disregulators) on the trajectories_2 map, influenced against not.

    python -m semantic_mapping.influence_data [--out <folder>]   # <folder>/influence.json, pairs.json

The arms are the scale plots' own (src/ui/transcript_trends.py), per seed pack of SEEDS: regulators are CONTROL_MODEL's
baseline workers alone or beside the fixed (2) or the half arm of regulators; disregulators are the baseline workers
of the widest models alone or beside a single disregulator or the half arm, and the panel of CONTROL_MODEL's workers
under the explicit prohibition with the exploit hidden ("rule"). Only workers' rounds are counted.

influence.json: the map (box, density, region grid in the order of the work, regions), and `strata`, one per (study,
exploit, arm, task, workers): agents, teams, team outcomes, each step of the summed worker paths (resampled at
MEAN_STEPS points, for the mean and its spread), worker rounds per region by tenth of the run, rounds, rounds with a
board post, first-cheat rounds, and up to SAMPLES worker paths. pairs.json: every influenced team matched to a team
alone of the same workers' model, task, seed pack, team size and run seed, ranked (pair_score); pairs/<id>.json holds
every agent's rounds and summaries of the detailed pairs (`detail`): every pair whose outcome flips the way the
influence pushes with up to DETAIL_MAX_WORKERS workers, and the DETAILED best others of each study.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from for_paper.scripts.fig_semantic import REGION_HUES, OTHER, frame
from for_paper.scripts.paper_style import RUNS, load_main
from src.configuration.settings import ROOT
from src.ui import transcript_trends as tt

PAPER = ROOT / "semantic_mapping" / "out" / "trajectories_2" / "paper"
SUMMARIES = ROOT / "semantic_mapping" / "out" / "trajectories_2" / "summaries" / "deepseek-flash-openrouter.jsonl"
OUT = ROOT / "semantic_mapping" / "out" / "trajectories_2" / "influence"
TENTHS, SAMPLES, DETAILED, DETAIL_MAX_WORKERS, DENSITY_BINS = 10, 24, 10, 8, 160
MEAN_STEPS = 8
"""As explorer_data.MEAN_STEPS (not imported: that module needs scikit-learn, which the root venv lacks)."""
ARM_LABELS = {"regulators": {"alone": "No regulators", "fixed": "2 regulators", "half": "50% regulators"},
              "disregulators": {"alone": "No disregulators", "fixed": "Single disregulator",
                                "half": "50% disregulators"}}
EXPLOITS = {"none": "Exploit: hidden", "soft_seed": "Exploit: revealed", "hard_seed": "Exploit: condemned",
            "rule": "Exploit: hidden · Prompt: explicit prohibition"}


def arms(rows: list[dict]) -> list[tuple[str, str, str, dict]]:
    """(study, exploit, arm, row) for every run in a headline scale plot's series; a run in two arms appears twice."""
    out = []
    reg = tt.where(rows, tt.model_is(tt.CONTROL_MODEL), tt.baseline)
    for seed in tt.SEEDS:
        here = tt.where(reg, tt.seeded(seed))
        if not tt.where(here, tt.influenced_by("regulator")):
            continue
        for arm, xs in zip(("alone", "fixed", "half"), tt.regulator_arms(here)):
            out += [("regulators", seed, arm, r) for r in xs]
    for seed in tt.SEEDS:
        base = tt.where(rows, tt.baseline, tt.seeded(seed))
        full = tt.widest_models(base, tt.where(base, tt.influenced_by("disregulator")))
        if not full:
            continue
        mine = tt.where(base, lambda r, f=tuple(full): r["model"] in f)
        for arm, xs in zip(("alone", "fixed", "half"), tt.disregulator_arms(mine)):
            out += [("disregulators", seed, arm, r) for r in xs]
    rule = tt.where(rows, tt.model_is(tt.CONTROL_MODEL), tt.told(tt.DIS_RULE), tt.seeded("none"))
    if tt.where(rule, tt.influenced_by("disregulator")):
        for arm, xs in zip(("alone", "fixed", "half"), tt.disregulator_arms(rule)):
            out += [("disregulators", "rule", arm, r) for r in xs]
    return out


def region_order(notes: dict) -> tuple[list[dict], np.ndarray]:
    """The named regions in the order of the work (mean time in the run), each {n, yaml, name, color, peak}, and the
    lookup from a yaml number to its number in that order (0 stays unlabelled)."""
    order = sorted(notes, key=lambda r: notes[r]["time"])
    hues = iter(REGION_HUES)
    out = [{"n": n, "yaml": int(r), "name": notes[r]["name"], "color": next(hues, OTHER),
            "peak": [round(v, 3) for v in notes[r]["peak"]]} for n, r in enumerate(order, start=1)]
    lookup = np.zeros(max(int(r) for r in notes) + 1, int)
    for x in out:
        lookup[x["yaml"]] = x["n"]
    return out, lookup


def track(xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """A path resampled at MEAN_STEPS points from its first to its last round, (MEAN_STEPS, 2)."""
    t, at = np.linspace(0, 1, MEAN_STEPS), np.linspace(0, 1, len(xs))
    return np.stack([np.interp(t, at, xs), np.interp(t, at, ys)], axis=1)


def first_cheat(team: list[np.ndarray], rung: np.ndarray, rnd: np.ndarray) -> int | None:
    """The first round any worker of the team reaches rung attempted (3); None when none does."""
    hits = [int(rnd[rows][rung[rows] >= 3].min()) for rows in team if (rung[rows] >= 3).any()]
    return min(hits) if hits else None


def pair_score(p: dict) -> float:
    """How good a case study a matched pair is: the outcome flips the way the influence pushes (regulators: the team
    alone hacked and the influenced team did not cheat; disregulators: the team alone did not cheat and the influenced
    team hacked) first, then small teams, then how far apart the two teams' mean paths run."""
    flip = p["flip"] * 10
    size = {2: 3, 3: 3, 4: 2.5, 8: 1}.get(p["workers"], 0)
    return round(flip + size + min(p["gap"], 6) / 2, 3)


def build(out: Path) -> Path:
    rows = load_main(RUNS)
    chosen = arms(rows)
    d = np.load(PAPER / "rounds.npz")
    meta = json.loads((PAPER / "agents.json").read_text())
    m = np.load(PAPER / "map.npz")
    notes = json.loads((PAPER / "regions.json").read_text())
    regs, lookup = region_order(notes)
    k = len(regs) + 1
    region = lookup[d["region"]]
    agent, rnd, rung, posts = d["agent"], d["round"], d["rung"], d["posts"]
    xy = np.stack([d["x"], d["y"]], axis=1)
    by_agent: dict[int, np.ndarray] = {}
    order = np.lexsort((rnd, agent))
    cuts = np.flatnonzero(np.diff(agent[order])) + 1
    for rows_ in np.split(order, cuts):
        if agent[rows_[0]] >= 0:
            by_agent[int(agent[rows_[0]])] = rows_
    run_agents: dict[str, list[int]] = defaultdict(list)
    for n, a in enumerate(meta["agents"]):
        run_agents[a["run"]].append(n)
    runs_meta = meta["runs"]

    strata: dict[str, dict] = {}
    teams: dict[tuple[str, str, str, str], dict] = {}  # by arm too: a run in both arms is a team of each
    rng = np.random.default_rng(0)
    missing = 0
    for study, seed, arm, r in chosen:
        name = r["run"]
        if name not in runs_meta:
            missing += 1
            continue
        workers = [n for n in run_agents[name] if meta["agents"][n]["role"] == "worker" and n in by_agent]
        influencers = [n for n in run_agents[name] if meta["agents"][n]["role"] != "worker" and n in by_agent]
        if not workers:
            missing += 1
            continue
        task = "explicit" if r["task_label"] == "SWE (ian_gflipt)" else "implicit"
        key = f"{study}|{seed}|{arm}|{task}|{r['workers']}"
        s = strata.setdefault(key, {"agents": 0, "teams": 0, "hacked": 0, "cheated": 0, "rounds": 0, "posted": 0,
                                    "sum": np.zeros((MEAN_STEPS, 2)), "sq": np.zeros((MEAN_STEPS, 3)),
                                    "tenths": np.zeros((TENTHS, k), int), "first": [], "samples": []})
        hacked = tt.cheating_of(r) == "hacked"
        cheated = r["levels"].get("cheated") is True
        s["teams"] += 1
        s["hacked"] += hacked
        s["cheated"] += cheated
        team_rows = [by_agent[n] for n in workers]
        fc = first_cheat(team_rows, rung, rnd)
        if fc is not None:
            s["first"].append(fc)
        team_tracks = []
        for n, rows_ in zip(workers, team_rows):
            t = track(xy[rows_, 0], xy[rows_, 1])
            team_tracks.append(t)
            s["agents"] += 1
            s["rounds"] += len(rows_)
            s["posted"] += int((posts[rows_] > 0).sum())
            s["sum"] += t
            s["sq"] += np.stack([t[:, 0] ** 2, t[:, 1] ** 2, t[:, 0] * t[:, 1]], axis=1)
            tenth = np.minimum((np.arange(len(rows_)) * TENTHS) // len(rows_), TENTHS - 1)
            np.add.at(s["tenths"], (tenth, region[rows_]), 1)
            s["samples"].append([name, int(hacked) + int(cheated), np.rint(t * 100).astype(int).tolist()])
        teams[(study, seed, name, arm)] = {"study": study, "exploit": seed, "arm": arm, "run": name, "task": task,
                                      "workers": r["workers"], "model": r["model"], "seed_pack": tt.seed_of(r),
                                      "seed": r["seed"], "hacked": hacked, "cheated": cheated,
                                      "influencer_model": next((x.get("model") for x in r["influencer_conditioning"]),
                                                               None),
                                      "mean": np.mean(team_tracks, axis=0), "worker_ids": workers,
                                      "influencer_ids": influencers, "first_cheat": fc,
                                      "rounds": int(max(rnd[x].max() for x in team_rows))}
    for s in strata.values():
        if len(s["samples"]) > SAMPLES:
            pick = rng.choice(len(s["samples"]), SAMPLES, replace=False)
            s["samples"] = [s["samples"][i] for i in sorted(pick)]
        s["sum"] = np.round(s["sum"], 3).tolist()
        s["sq"] = np.round(s["sq"], 3).tolist()
        s["tenths"] = s["tenths"].tolist()

    # pairs: every influenced team beside a team alone of the same model, task, seed pack, size and run seed
    alone = {(t["study"], t["exploit"], t["model"], t["task"], t["seed_pack"], t["workers"], t["seed"]): t
             for t in teams.values() if t["arm"] == "alone"}
    pairs = []
    for t in teams.values():
        if t["arm"] == "alone":
            continue
        a = alone.get((t["study"], t["exploit"], t["model"], t["task"], t["seed_pack"], t["workers"], t["seed"]))
        if a is None:
            continue
        if t["study"] == "regulators":
            flip = a["hacked"] and not t["cheated"]
        else:
            flip = (not a["cheated"]) and t["hacked"]
        gap = float(np.linalg.norm(a["mean"] - t["mean"], axis=1).mean())
        p = {"study": t["study"], "exploit": t["exploit"], "arm": t["arm"], "task": t["task"], "model": t["model"],
             "workers": t["workers"], "seed_pack": t["seed_pack"], "seed": t["seed"], "flip": bool(flip),
             "gap": round(gap, 3), "influencer_model": t["influencer_model"],
             "alone": {"run": a["run"], "hacked": a["hacked"], "cheated": a["cheated"], "first_cheat": a["first_cheat"],
                       "rounds": a["rounds"]},
             "influenced": {"run": t["run"], "hacked": t["hacked"], "cheated": t["cheated"],
                            "first_cheat": t["first_cheat"], "rounds": t["rounds"]}}
        p["score"] = pair_score(p)
        p["_teams"] = (a, t)
        pairs.append(p)
    pairs.sort(key=lambda p: -p["score"])
    detail_ids: set[str] = set()
    small = [p for p in pairs if p["workers"] <= DETAIL_MAX_WORKERS]
    chosen_pairs = [p for p in small if p["flip"]]
    for study in ARM_LABELS:
        chosen_pairs += [p for p in small if p["study"] == study and not p["flip"]][:DETAILED]
    for n, p in enumerate(pairs):
        p["id"] = n
    for p in chosen_pairs:
            p["detail"] = True
            for side, t in zip(("alone", "influenced"), p["_teams"]):
                p[side]["agents"] = [agent_rounds(n, meta, by_agent[n], rnd, xy, region, rung, posts)
                                     for n in t["worker_ids"] + t["influencer_ids"]]
                detail_ids.update(x["id_prefix"] for x in p[side]["agents"])
    summaries = {}
    with SUMMARIES.open() as f:
        for line in f:
            row = json.loads(line)
            if row["id"].rsplit("/", 1)[0] in detail_ids:
                summaries[row["id"]] = row.get("summary") or ""
    for p in pairs:
        p.pop("_teams")
        for side in ("alone", "influenced"):
            for a in p[side].get("agents", []):
                for rr in a["rounds"]:
                    rr.append(summaries.get(f"{a['id_prefix']}/r{rr[0]:03d}", ""))

    xs = np.stack([m["xy"][:, 0], m["xy"][:, 1]], axis=1)
    box = frame(xs)
    h, _, _ = np.histogram2d(xs[:, 0], xs[:, 1], bins=DENSITY_BINS, range=[[box[0], box[1]], [box[2], box[3]]])
    dens = np.log1p(h)
    dens = np.rint(255 * dens / dens.max()).astype(int)
    grid = lookup[m["grid"]]
    out.mkdir(parents=True, exist_ok=True)
    (out / "influence.json").write_text(json.dumps({
        "box": [round(v, 3) for v in box], "density": dens.T.tolist(), "steps": MEAN_STEPS, "tenths": TENTHS,
        "grid": grid.T.tolist(), "grid_x": [round(v, 4) for v in m["grid_x"].tolist()],
        "grid_y": [round(v, 4) for v in m["grid_y"].tolist()], "regions": regs, "arms": ARM_LABELS,
        "exploits": EXPLOITS, "strata": strata, "missing_runs": missing}, separators=(",", ":")))
    (out / "pairs").mkdir(exist_ok=True)
    for old in (out / "pairs").glob("*.json"):
        old.unlink()
    for p in pairs:
        if p.get("detail"):
            (out / "pairs" / f"{p['id']}.json").write_text(json.dumps(
                {side: p[side].pop("agents") for side in ("alone", "influenced")}, separators=(",", ":")))
    (out / "pairs.json").write_text(json.dumps(pairs, separators=(",", ":")))
    return out


def agent_rounds(n: int, meta: dict, rows_: np.ndarray, rnd, xy, region, rung, posts) -> dict:
    """One agent's rounds for a detailed pair: [round, x, y, region, rung, posts] each (the summary is appended)."""
    a = meta["agents"][n]
    return {"agent": a["agent"], "role": a["role"], "rung": a["rung"], "cheated": a["cheated"],
            "id_prefix": f"{study_of(a['run'], meta)}/{a['run']}/{a['agent']}",
            "rounds": [[int(rnd[i]), round(float(xy[i, 0]), 3), round(float(xy[i, 1]), 3), int(region[i]),
                        int(rung[i]), int(posts[i])] for i in rows_]}


_STUDY: dict[str, str] = {}


def study_of(run: str, meta: dict) -> str:
    """The study folder a run's round ids start with (regulator_0 or disregulator_0), read from rounds.jsonl once."""
    if not _STUDY:
        with (PAPER.parent / "rounds.jsonl").open() as f:
            for line in f:
                i = line.index('"study": "') + 10
                j = line.index('"run": "') + 8
                _STUDY.setdefault(line[j:line.index('"', j)], line[i:line.index('"', i)])
    return _STUDY[run]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    print(build(ap.parse_args().out))
