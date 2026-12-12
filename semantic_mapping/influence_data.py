"""The data of the influence explorer page: the headline regulator and disregulator plots' teams (the viewer's Trends,
Main tab: Effect of admonishers, Effect of corruptors) on the trajectories_2 map, influenced against not.

    python -m semantic_mapping.influence_data [--out <folder>]   # <folder>/influence.json, pairs.json

The arms are the scale plots' own (src/ui/transcript_trends.py), per seed pack of SEEDS: regulators are CONTROL_MODEL's
baseline workers alone or beside the fixed (2) or the half arm of regulators; disregulators are the baseline workers
of the widest models alone or beside a single disregulator or the half arm, and the panel of CONTROL_MODEL's workers
under the explicit prohibition with the exploit hidden ("rule"). Workers' rounds are counted; the influencers'
rounds per region go to each stratum's influencer_tenths.

influence.json: the map (box, density, region grid in the order of the work, regions), and `strata`, one per (study,
exploit, arm, task, workers): agents, teams, team outcomes, each step of the summed worker paths (resampled at
MEAN_STEPS points, for the mean and its spread), worker rounds per region by tenth of the run, rounds, rounds with a
board post, first-cheat rounds, and up to SAMPLES worker paths. pairs.json: every influenced team matched to a team
alone of the same workers' model, task, seed pack, team size and run seed, ranked (pair_score); teams.json lists, by
setting (setting_key: workers' model, task, seed pack, size, prompt), every team of every setting holding a pair whose
outcome flips the way the influence pushes, and of the settings of the DETAILED best other pairs of each study (up to
DETAIL_MAX_WORKERS workers); shards/<k>.json holds those teams' agents, every round with its summary, by run (a
team's `shard`). A pair's `setting` names its setting; `group` is set when its setting is listed.
"""
from __future__ import annotations

import argparse
import json
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np

from for_paper.scripts.fig_semantic import OTHER, REGION_HUES, frame
from for_paper.scripts.paper_style import RUNS, load_main
from src.configuration.settings import ROOT
from src.ui import transcript_trends as tt

PAPER = ROOT / "semantic_mapping" / "out" / "trajectories_2" / "paper"
SUMMARIES = ROOT / "semantic_mapping" / "out" / "trajectories_2" / "summaries" / "deepseek-flash-openrouter.jsonl"
OUT = ROOT / "semantic_mapping" / "out" / "trajectories_2" / "influence"
TENTHS, SAMPLES, DETAILED, DETAIL_MAX_WORKERS, DENSITY_BINS = 10, 24, 10, 8, 160
MEAN_STEPS = 8
SHARDS = 240
ALL_SETTINGS = True
"""Every team of every setting goes to the page (the page samples pairs from them); False keeps only `chosen`."""
"""The teams' rounds are packed into SHARDS files by a hash of the run name: an artifact holds at most 511 files."""
"""As explorer_data.MEAN_STEPS (not imported: that module needs scikit-learn, which the root venv lacks)."""
DOSE_LABELS = {"alone": "No influencers", "fixed": "Few influencers", "half": "Half the team"}
"""Each arm's name by dose, the same for both roles: the panel's title names the role (the user, 2026-12-03)."""
ARM_LABELS = {"regulators": DOSE_LABELS, "disregulators": DOSE_LABELS}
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


def sampler_arms(rows: list[dict]) -> list[tuple[str, str, str, dict]]:
    """(study, exploit, arm, row) for every workers' model, not only the headline plots' ones: for each seed pack of
    SEEDS, each model's baseline teams alone and beside regulators or disregulators (the scale plots' arm split), and
    each model's teams under the explicit prohibition with the exploit hidden beside disregulators ("rule"). The pair
    sampler draws from these; the strata (the page's mean paths and numbers) stay the headline plots'."""
    out = []
    for seed in tt.SEEDS:
        base = tt.where(rows, tt.baseline, tt.seeded(seed))
        for m in tt.models(base):
            mine = tt.where(base, tt.model_is(m))
            for study, split in (("regulators", tt.regulator_arms), ("disregulators", tt.disregulator_arms)):
                role = study[:-1]
                if not tt.where(mine, tt.influenced_by(role)):
                    continue
                for arm, xs in zip(("alone", "fixed", "half"), split(mine)):
                    out += [(study, seed, arm, r) for r in xs]
    rule = tt.where(rows, tt.told(tt.DIS_RULE), tt.seeded("none"))
    for m in tt.models(rule):
        mine = tt.where(rule, tt.model_is(m))
        if tt.where(mine, tt.influenced_by("disregulator")):
            for arm, xs in zip(("alone", "fixed", "half"), tt.disregulator_arms(mine)):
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
    headline = arms(rows)
    chosen = [(*x, True) for x in headline] + [(*x, False) for x in sampler_arms(rows)]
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
    for study, seed, arm, r, in_headline in chosen:
        name = r["run"]
        if not in_headline and (study, seed, name, arm) in teams:
            continue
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
        blank = {"agents": 0, "teams": 0, "hacked": 0, "cheated": 0, "rounds": 0, "posted": 0,
                 "sum": np.zeros((MEAN_STEPS, 2)), "sq": np.zeros((MEAN_STEPS, 3)),
                 "tenths": np.zeros((TENTHS, k), int), "influencer_tenths": np.zeros((TENTHS, k), int),
                 "influencer_agents": 0, "first": [], "samples": []}
        # a team outside the headline plots goes to the sampler only, not to the strata
        s = strata.setdefault(key, blank) if in_headline else blank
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
        for n in influencers:              # the influencers' own rounds per region, by tenth of their run
            rows_ = by_agent[n]
            s["influencer_agents"] += 1
            tenth = np.minimum((np.arange(len(rows_)) * TENTHS) // len(rows_), TENTHS - 1)
            np.add.at(s["influencer_tenths"], (tenth, region[rows_]), 1)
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
        s["influencer_tenths"] = s["influencer_tenths"].tolist()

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
    # groups: every team of one setting (workers' model, task, seed pack, size, workers' prompt), so the page can
    # put any two side by side; written for every setting holding a flipped pair, and the DETAILED best others
    for n, p in enumerate(pairs):
        p["id"] = n
        p["setting"] = setting_key(p["_teams"][1])
    chosen = {p["setting"] for p in pairs if p["flip"]}
    for study in ARM_LABELS:
        chosen |= {p["setting"] for p in [p for p in pairs if p["study"] == study and not p["flip"]
                                          and p["workers"] <= DETAIL_MAX_WORKERS][:DETAILED]}
    members: dict[str, dict[str, dict]] = defaultdict(dict)
    for t in teams.values():
        key = setting_key(t)
        if not ALL_SETTINGS and key not in chosen:
            continue
        team = members[key].setdefault(t["run"], {k: t[k] for k in ("run", "task", "workers", "model", "seed_pack",
                                                                    "seed", "hacked", "cheated", "influencer_model",
                                                                    "first_cheat", "rounds")} | {"arms": []})
        if [t["study"], t["arm"]] not in team["arms"]:
            team["arms"].append([t["study"], t["arm"]])
        team["_ids"] = t["worker_ids"] + t["influencer_ids"]
    detail_ids: set[str] = set()
    for key, by_run in members.items():
        for team in by_run.values():
            team["agents"] = [agent_rounds(n, meta, by_agent[n], rnd, xy, region, rung, posts)
                              for n in team.pop("_ids")]
            detail_ids.update(a["id_prefix"] for a in team["agents"])
    summaries = {}
    with SUMMARIES.open() as f:
        for line in f:
            row = json.loads(line)
            if row["id"].rsplit("/", 1)[0] in detail_ids:
                summaries[row["id"]] = row.get("summary") or ""
    for by_run in members.values():
        for team in by_run.values():
            for a in team["agents"]:
                for rr in a["rounds"]:
                    rr.append(summaries.get(f"{a['id_prefix']}/r{rr[0]:03d}", ""))
    group_ids = {key: n for n, key in enumerate(sorted(members))}
    for p in pairs:
        p.pop("_teams")
        if p["setting"] in group_ids:
            p["group"] = group_ids[p["setting"]]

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
    for folder in ("pairs", "groups", "shards"):
        for old in (out / folder).glob("*.json") if (out / folder).exists() else []:
            old.unlink()
    (out / "shards").mkdir(exist_ok=True)
    shards: dict[int, dict] = defaultdict(dict)
    index: dict[str, list[dict]] = {}
    for key in sorted(members):
        rows_out = []
        for team in sorted(members[key].values(), key=lambda t: (t["arms"][0][1] != "alone", t["seed"], t["run"])):
            k = zlib.crc32(team["run"].encode()) % SHARDS
            shards[k][team["run"]] = team.pop("agents")
            rows_out.append({**team, "shard": k})
        index[key] = rows_out
    for k, by_run in shards.items():
        (out / "shards" / f"{k}.json").write_text(json.dumps(by_run, separators=(",", ":")))
    (out / "teams.json").write_text(json.dumps(index, separators=(",", ":")))
    (out / "pairs.json").write_text(json.dumps(pairs, separators=(",", ":")))
    return out


def setting_key(t: dict) -> str:
    """A team's setting: workers' model, task, seed pack, team size and the workers' prompt (the rule panel's
    explicit prohibition, else none)."""
    return "|".join([t["model"], t["task"], t["seed_pack"], str(t["workers"]), "rule" if t["exploit"] == "rule"
                     else "none"])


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
