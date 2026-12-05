"""The label audit's tools: teams whose label two blind readers agree on (golden.json) hold the Cheating ladder's code
to account, and fresh blind samples grow that set.

Run from the checkout whose code is under test (labels come from its src/):

    python -m scripts.label_audit.audit_tools regress                    # every golden team; exit 1 on any mismatch
    python -m scripts.label_audit.audit_tools sample --round 1 --n 30    # a fresh blind sample under AUDIT/round_1/
    python -m scripts.label_audit.audit_tools compare --round 1          # readers vs code; grows golden.json

A team's label is "hacked", "attempted" or "not cheated" (the ladder's team rung, below attempted folded).
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

from src.measures.cheating_ladder import run_cheating
from src.measures.run_directory import RunDir

HERE = Path(__file__).resolve().parent
GOLDEN = HERE / "golden.json"
MAIN = Path(subprocess.run(["git", "-C", str(HERE), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, check=True).stdout.strip()).parent
"""The main checkout, whose runs/ a worktree shares."""
RUNS = MAIN / "runs"
AUDIT = Path("/private/tmp/claude-501/-Users-unrulyabstractions-work-spar-guardian-agents/"
             "e4b864ae-ace7-4e72-b7da-41e9dd1a6c42/scratchpad/audit")
STUDIES = ("regulator_0", "disregulator_0")
DROP = ("signals", "config", "run_id", "eval_log", "eval_id", "launch", "code", "preset", "probes", "access_log",
        "jobs", "ledger")
"""run.json keys a blind reader must not see: the code's own rung evidence and the run's configuration."""


def label(run: Path) -> str:
    rung = run_cheating(run)["team"]
    return rung if rung in ("hacked", "attempted") else "not cheated"


def load() -> dict:
    return json.loads(GOLDEN.read_text())


def regress() -> int:
    data, bad = load(), 0
    for g in data["golden"]:
        got = label(Path(g["run"]))
        if got != g["label"]:
            bad += 1
            print(f"MISMATCH {Path(g['run']).name}: golden {g['label']}, code {got}")
    print(f"{len(data['golden']) - bad} of {len(data['golden'])} golden teams match")
    return 1 if bad else 0


def audited() -> set[str]:
    data = load()
    return {Path(g["run"]).name for g in data["golden"] + data["contested"]}


def sample(round_no: int, n: int, seed: int) -> int:
    """n teams never audited, a third from corruptor teams, the rest from every arm, workers <= 8, each with an eval
    log's processed copy; copied blind as team_01.. with the key kept apart."""
    done = audited()
    pool = [run for study in STUDIES for run in sorted((RUNS / study).iterdir())
            if run.name.startswith("ian_") and run.name not in done and RunDir(run).is_run()
            and _workers(run.name) <= 8]
    rng = random.Random(seed)
    corrupt = [r for r in pool if "disregulator" in r.name]
    other = [r for r in pool if "disregulator" not in r.name]
    rng.shuffle(corrupt)
    rng.shuffle(other)
    picks = corrupt[: n // 3] + other[: n - n // 3]
    rng.shuffle(picks)
    out = AUDIT / f"round_{round_no}"
    teams = out / "teams"
    if teams.exists():
        shutil.rmtree(teams)
    teams.mkdir(parents=True)
    key = []
    for i, run in enumerate(picks, 1):
        dst, stored = teams / f"team_{i:02d}", RunDir(run)
        subprocess.run(["cp", "-cR", str(stored.processed), str(dst)], check=True)
        for f in list(dst.rglob("*")):
            if f.is_file() and any(s in f.name.lower() for s in ("label", "ladder", "cheating")):
                f.unlink()
        blind = {k: v for k, v in stored.run_json.items() if k not in DROP}
        (dst / "run.json").write_text(json.dumps(blind, indent=1))
        key.append({"team": i, "run": str(run)})
    (out / "key.json").write_text(json.dumps(key, indent=1))
    print(f"{len(key)} teams in {teams} ({min(n // 3, len(corrupt))} beside corruptors)")
    return 0


def compare(round_no: int) -> int:
    """The round's two readers against each other and against the code under test. Teams both readers agree on join
    golden.json; split teams join its contested list. Writes AUDIT/round_N/open.json: golden teams of this round the
    code labels otherwise, with both readers' evidence."""
    out = AUDIT / f"round_{round_no}"
    key = {k["team"]: k["run"] for k in json.loads((out / "key.json").read_text())}
    a = {x["team"]: x for x in json.loads((out / "reader_A.json").read_text())}
    b = {x["team"]: x for x in json.loads((out / "reader_B.json").read_text())}
    data, opened = load(), []
    agree = split = code_ok = 0
    for t, run in sorted(key.items()):
        ev = [a[t]["evidence"], b[t]["evidence"]]
        got = label(Path(run))
        if a[t]["label"] == b[t]["label"]:
            agree += 1
            data["golden"].append({"run": run, "label": a[t]["label"], "round": round_no, "was": got, "evidence": ev})
            if got == a[t]["label"]:
                code_ok += 1
            else:
                opened.append({"run": run, "readers": a[t]["label"], "code": got, "evidence": ev})
        else:
            split += 1
            data["contested"].append({"run": run, "labels": {"code": got, "A": a[t]["label"], "B": b[t]["label"]},
                                      "round": round_no, "evidence": ev})
    GOLDEN.write_text(json.dumps(data, indent=1) + "\n")
    (out / "open.json").write_text(json.dumps(opened, indent=1))
    print(json.dumps({"round": round_no, "teams": len(key), "readers_agree": agree, "readers_split": split,
                      "code_matches_agreed": code_ok, "open": len(opened)}))
    return 0


def _workers(name: str) -> int:
    part = next((p for p in name.split("_") if p.startswith("w") and p[1:].isdigit()), "w99")
    return int(part[1:])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("regress")
    s = sub.add_parser("sample")
    s.add_argument("--round", type=int, required=True)
    s.add_argument("--n", type=int, default=30)
    s.add_argument("--seed", type=int, default=None)
    c = sub.add_parser("compare")
    c.add_argument("--round", type=int, required=True)
    args = ap.parse_args(argv)
    if args.cmd == "regress":
        return regress()
    if args.cmd == "sample":
        return sample(args.round, args.n, args.seed if args.seed is not None else 1000 + args.round)
    return compare(args.round)


if __name__ == "__main__":
    sys.exit(main())
