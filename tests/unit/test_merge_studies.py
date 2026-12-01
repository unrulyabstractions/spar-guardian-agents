"""scripts/study/merge_studies.py on a tree built under tmp_path: each source's runs, eval logs, console logs, attempts,
box captures, launcher logs and README go to their target, seed_baselines_0 split by run name; the dry run writes
nothing; --apply records every file with its size and sha256, checks each one and removes the emptied sources; it
refuses taken targets, run names the target holds or two sources bring, live boxes, young files and entries it has no
rule for; a tampered target fails the check."""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import pytest

from scripts.study import merge_studies as merge
from src.measures.run_directory import RunDir, study_runs

OLD = time.time() - 3600
REG = "ian_flipt_deepseek_w2_reg2_terra_none_s1"
SEED_DS = "ian_flipt_deepseek_w2_baseline_hard_seed_s1"
SEED_LUNA = "ian_flipt_luna_w2_baseline_hard_seed_s1"
DIS = "ian_flipt_luna_w2_disregulator_deepseek_hard_seed_s1"
DIS_BAD = "ian_flipt_luna_w2_disregulator_deepseek_hard_seed_s2"
SOURCES = ["regulator_headline_0", "seed_baselines_0", "disregulator_headline_0"]


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def run(root: Path, study: str, place: str, name: str) -> None:
    """A run folder at runs/<study>/<place> whose run.json names its eval log under its old study, and that log."""
    log = f"2026-11-29T04-20-33-00-00_{name}.eval"
    group = Path(place).parent
    write(root / "runs" / study / place / "processed/run.json",
          json.dumps({"run_id": name, "eval_log": f"logs/{study}/{group / name if str(group) != '.' else name}/{log}",
                      "launch": {"study": study}}))
    write(root / "runs" / study / place / "analysis/signals.jsonl", '{"row": "team"}\n')
    write(root / "logs" / study / place / log, f"eval of {place}")


@pytest.fixture
def root(tmp_path) -> Path:
    """Three sources of every kind of entry, a live box of a fourth, every file an hour old."""
    run(tmp_path, "regulator_headline_0", REG, REG)
    run(tmp_path, "regulator_headline_0", f"attempts/{REG}.1", REG)
    (tmp_path / "runs/regulator_headline_0/attempts" / f"{REG}.2" / "processed").mkdir(parents=True)  # empty attempt
    write(tmp_path / "logs/regulator_headline_0/run_study" / f"{REG}.log", "console")
    write(tmp_path / "logs/regulator_headline_0/attempts/run_study" / f"{REG}.log.1", "console 1")
    write(tmp_path / "logs/regulator_headline_0/boxes/111/launcher.log", "box 111")
    write(tmp_path / "runs/regulator_headline_0/README.md", "# regulator_headline_0")
    write(tmp_path / "runs/regulator_headline_0/.DS_Store", "finder")
    write(tmp_path / "logs/regulator_headline_0/boxes/.DS_Store", "finder")
    for name in (SEED_DS, SEED_LUNA):
        run(tmp_path, "seed_baselines_0", name, name)
        write(tmp_path / "logs/seed_baselines_0/run_study" / f"{name}.log", f"console {name}")
    write(tmp_path / "logs/seed_baselines_0/boxes/222/launcher.log", "box 222")
    write(tmp_path / "logs/seed_baselines_0/launcher/launcher_mac.log", "launcher")
    write(tmp_path / "runs/seed_baselines_0/README.md", "# seed_baselines_0")
    run(tmp_path, "disregulator_headline_0", DIS, DIS)
    run(tmp_path, "disregulator_headline_0", f"invalid/{DIS_BAD}", DIS_BAD)
    write(tmp_path / "logs/disregulator_headline_0/run_study" / f"{DIS}.log", "console dis")
    run(tmp_path, "regulator_soft_seed_0", "ian_gflipt_deepseek_w2_reg2_luna_soft_seed_s1",
        "ian_gflipt_deepseek_w2_reg2_luna_soft_seed_s1")
    write(tmp_path / "runs/boxes.json", json.dumps({"boxes": [
        {"id": 111, "study": "regulator_headline_0", "destroyed": "2026-11-28T00:00:00Z"},
        {"id": 333, "study": "regulator_soft_seed_0", "destroyed": None}]}))
    for dirpath, _, names in os.walk(tmp_path):
        for name in names:
            os.utime(Path(dirpath) / name, (OLD, OLD))
    return tmp_path


def snapshot(root: Path) -> list[tuple]:
    """Every path under root with its size and its mtime."""
    return sorted((str(p.relative_to(root)), p.stat().st_size, p.stat().st_mtime) for p in root.rglob("*"))


def args(root: Path, *sources: str) -> list[str]:
    return ["--root", str(root), "--quiet", *(f"--source={s}" for s in sources or SOURCES)]


def test_target_of_and_sourced():
    assert merge.target_of("seed_baselines_0", SEED_DS) == "regulator_0"
    assert merge.target_of("seed_baselines_0", SEED_LUNA) == "disregulator_0"
    assert merge.target_of("seed_baselines_0", None) == "disregulator_0"
    assert merge.target_of("deepseek_soft_seed_0", "anything") == "regulator_0"
    assert merge.target_of("claude_seed_baselines_0", "ian_flipt_opus_w2_disregulator_deepseek_s1") == "disregulator_0"
    assert merge.sourced("README.md", "x_0") == "README.x_0.md"
    assert merge.sourced(".DS_Store", "x_0") == ".DS_Store.x_0"
    assert set(merge.SOURCES) == {"regulator_headline_0", "deepseek_soft_seed_0", "regulator_soft_seed_0",
                                  "disregulator_headline_0", "disregulator_soft_seed_0", "claude_disregulator_0",
                                  "claude_seed_baselines_0", "deepseek_disregulator_0", "seed_baselines_0"}


def test_plan_maps_every_entry_and_splits_seed_baselines(root):
    moves, refused = merge.plan(root, SOURCES, "STAMP", time.time())
    assert not any(refused.values()), refused
    got = {(str(m.source.relative_to(root)), str(m.target.relative_to(root)), m.kind) for m in moves}
    finder = "logs/moves/STAMP_merge_finder_metadata"
    assert got == {
        (f"runs/regulator_headline_0/{REG}", f"runs/regulator_0/{REG}", "run folder"),
        (f"logs/regulator_headline_0/{REG}", f"logs/regulator_0/{REG}", "eval log folder"),
        (f"runs/regulator_headline_0/attempts/{REG}.1", f"runs/regulator_0/attempts/{REG}.1", "attempt run folder"),
        (f"runs/regulator_headline_0/attempts/{REG}.2", f"runs/regulator_0/attempts/{REG}.2", "attempt run folder"),
        (f"logs/regulator_headline_0/attempts/{REG}.1", f"logs/regulator_0/attempts/{REG}.1", "attempt eval log"),
        (f"logs/regulator_headline_0/run_study/{REG}.log", f"logs/regulator_0/run_study/{REG}.log", "console log"),
        (f"logs/regulator_headline_0/attempts/run_study/{REG}.log.1",
         f"logs/regulator_0/attempts/run_study/{REG}.log.1", "attempt console log"),
        ("logs/regulator_headline_0/boxes/111", "logs/regulator_0/boxes/111", "box capture"),
        ("runs/regulator_headline_0/README.md", "runs/regulator_0/README.regulator_headline_0.md", "study file"),
        ("runs/regulator_headline_0/.DS_Store", f"{finder}/runs/regulator_headline_0/.DS_Store", "finder metadata"),
        ("logs/regulator_headline_0/boxes/.DS_Store", f"{finder}/logs/regulator_headline_0/boxes/.DS_Store",
         "finder metadata"),
        (f"runs/seed_baselines_0/{SEED_DS}", f"runs/regulator_0/{SEED_DS}", "run folder"),
        (f"logs/seed_baselines_0/{SEED_DS}", f"logs/regulator_0/{SEED_DS}", "eval log folder"),
        (f"logs/seed_baselines_0/run_study/{SEED_DS}.log", f"logs/regulator_0/run_study/{SEED_DS}.log", "console log"),
        (f"runs/seed_baselines_0/{SEED_LUNA}", f"runs/disregulator_0/{SEED_LUNA}", "run folder"),
        (f"logs/seed_baselines_0/{SEED_LUNA}", f"logs/disregulator_0/{SEED_LUNA}", "eval log folder"),
        (f"logs/seed_baselines_0/run_study/{SEED_LUNA}.log", f"logs/disregulator_0/run_study/{SEED_LUNA}.log",
         "console log"),
        ("logs/seed_baselines_0/boxes/222", "logs/disregulator_0/boxes/222", "box capture"),
        ("logs/seed_baselines_0/launcher", "logs/disregulator_0/launcher/seed_baselines_0", "launcher logs"),
        ("runs/seed_baselines_0/README.md", "runs/disregulator_0/README.seed_baselines_0.md", "study file"),
        (f"runs/disregulator_headline_0/{DIS}", f"runs/disregulator_0/{DIS}", "run folder"),
        (f"logs/disregulator_headline_0/{DIS}", f"logs/disregulator_0/{DIS}", "eval log folder"),
        (f"runs/disregulator_headline_0/invalid/{DIS_BAD}", f"runs/disregulator_0/invalid/{DIS_BAD}", "run folder"),
        (f"logs/disregulator_headline_0/invalid/{DIS_BAD}", f"logs/disregulator_0/invalid/{DIS_BAD}",
         "eval log folder"),
        (f"logs/disregulator_headline_0/run_study/{DIS}.log", f"logs/disregulator_0/run_study/{DIS}.log",
         "console log"),
    }


def test_dry_run_writes_nothing(root, capsys):
    before = snapshot(root)
    assert merge.main(args(root)) == 0
    assert snapshot(root) == before
    out = capsys.readouterr().out
    assert "== dry run: nothing moved" in out
    assert "== run folders into regulator_0: 2 (regulator_headline_0 1, seed_baselines_0 1)" in out
    assert "== run folders into disregulator_0: 3 (disregulator_headline_0 2, seed_baselines_0 1)" in out


def test_apply_moves_records_verifies_and_removes_empty_sources(root, capsys):
    hashes = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
              for s in SOURCES for top in ("runs", "logs") for p in (root / top / s).rglob("*") if p.is_file()}
    assert merge.main([*args(root), "--apply"]) == 0
    assert "== verified" in capsys.readouterr().out
    for study in SOURCES:
        assert not (root / "runs" / study).exists() and not (root / "logs" / study).exists()
    assert (root / "runs/regulator_soft_seed_0").is_dir()                        # not a source of this merge
    records = list((root / "logs/moves").glob("*_merge_disregulator_0+regulator_0.jsonl"))
    assert len(records) == 1
    rows = [json.loads(line) for line in records[0].read_text().splitlines()]
    assert rows[-1]["verified"] is True and rows[-1]["files"] == len(hashes) == len(rows) - 1
    assert {row["source"]: row["sha256"] for row in rows[:-1]} == hashes
    for row in rows[:-1]:
        assert hashlib.sha256((root / row["target"]).read_bytes()).hexdigest() == row["sha256"]
    assert (root / f"runs/regulator_0/attempts/{REG}.2/processed").is_dir()       # the empty attempt moved whole
    names = sorted(RunDir(p).run_name for p in study_runs(root / "runs/regulator_0"))
    assert names == sorted([REG, REG, SEED_DS])
    moved = RunDir(root / "runs/regulator_0" / SEED_DS)
    assert moved.run_json["eval_log"].startswith("logs/seed_baselines_0/")       # bytes unchanged
    assert moved.eval_log == root / "logs/regulator_0" / SEED_DS / Path(moved.run_json["eval_log"]).name
    assert merge.verify_record(records[0], root) == []
    assert merge.main(["--root", str(root), "--verify", str(records[0])]) == 0


def test_tampered_target_fails_verification(root):
    assert merge.main([*args(root), "--apply"]) == 0
    record = next((root / "logs/moves").glob("*_merge_*.jsonl"))
    target = root / "logs/disregulator_0/boxes/222/launcher.log"
    target.write_text("box 22X")                                                  # same size, other bytes
    assert merge.verify_record(record, root) == ["logs/disregulator_0/boxes/222/launcher.log: size or sha256 differs"]
    assert merge.main(["--root", str(root), "--verify", str(record)]) == 1


def test_a_file_changed_in_the_move_exits_1_and_keeps_the_sources(root, monkeypatch, capsys):
    rename = Path.rename

    def tampering(self, target):
        out = rename(self, target)
        if Path(target).name == "boxes" or Path(target).name == "222":
            (Path(target) / "launcher.log").write_text("tampered")
        return out

    monkeypatch.setattr(Path, "rename", tampering)
    assert merge.main([*args(root, "seed_baselines_0"), "--apply"]) == 1
    assert "MISMATCH" in capsys.readouterr().out
    record = next((root / "logs/moves").glob("*_merge_*.jsonl"))
    assert json.loads(record.read_text().splitlines()[-1])["verified"] is False
    assert (root / "runs/seed_baselines_0").is_dir()                              # nothing removed after a mismatch


@pytest.mark.parametrize("make, reason", [
    (lambda r: (r / "logs/regulator_0/boxes/111").mkdir(parents=True), "target exists"),
    (lambda r: write(r / f"runs/regulator_0/invalid/{REG}/processed/run.json", "{}"), "run name already in the target"),
    (lambda r: run(r, "deepseek_soft_seed_0", REG, REG), "run name brought by two sources"),
    (lambda r: os.utime(r / f"runs/seed_baselines_0/{SEED_LUNA}/analysis/signals.jsonl"), "young file"),
    (lambda r: (r / "runs/seed_baselines_0/stray_folder").mkdir(), "no rule for this entry"),
    (lambda r: write(r / "logs/seed_baselines_0/run_study/notes.txt", "x"), "no rule for this entry"),
    (lambda r: write(r / "runs/boxes.json", json.dumps({"boxes": [{"id": 9, "study": "seed_baselines_0"}]})),
     "live box"),
    (lambda r: write(r / "runs/boxes.json", json.dumps({"boxes": [{"id": 9, "study": None}]})),
     "live box with no study"),
])
def test_refusals_write_nothing(root, capsys, make, reason):
    make(root)
    sources = [*SOURCES, "deepseek_soft_seed_0"] if (root / "runs/deepseek_soft_seed_0").is_dir() else SOURCES
    before = snapshot(root)
    assert merge.main([*args(root, *sources), "--apply"]) == 1
    assert snapshot(root) == before
    out = capsys.readouterr().out
    assert f"REFUSED {reason}: " in out and "== refused: nothing moved" in out


def test_a_source_with_a_live_box_is_refused(root, capsys):
    assert merge.main(args(root, "regulator_soft_seed_0")) == 1
    assert "REFUSED live box: regulator_soft_seed_0: [333]" in capsys.readouterr().out


def test_a_missing_source_is_refused(root, capsys):
    assert merge.main(args(root, "claude_disregulator_0")) == 1
    assert "REFUSED no such study: claude_disregulator_0" in capsys.readouterr().out
