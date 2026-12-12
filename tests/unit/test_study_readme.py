"""Each study's README.md (scripts/study/study_readme.py) is current against its own files and the code, every study
folder has an entry, and the generator refuses a field or a file it has no meaning for."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from scripts.study import study_readme
from src.configuration.settings import ROOT
from src.measures.run_directory import FILES
from tests.support.run_files import write_text

RUNS = ROOT / "runs"


@pytest.mark.parametrize("study", study_readme.STUDIES)
def test_readme_is_current(study):
    """The code describes every field and file the study holds now. When no data changed since the README was
    written, the README is the render: a difference then comes from the code. Data that changed since (a run, a
    replay's files, a smoke run) is the data's own news, which `make study-readmes` writes; `make study-readmes CHECK=1`
    reports it."""
    folder = RUNS / study
    readme = folder / study_readme.README
    if not readme.is_file():
        pytest.skip(f"no runs/{study}/README.md in this checkout")
    written = readme.stat().st_mtime
    text = study_readme.render(folder)
    if study_readme.data_mtime(folder) > written:
        pytest.skip(f"runs/{study} changed after its README: make study-readmes writes it")
    if (folder / study_readme.HUB_ONLY).is_file():
        pytest.skip(f"runs/{study} holds part of its files on the dataset only: its README describes them all")
    assert readme.read_text() == text, (
        f"runs/{study}/README.md is stale against the code: uv run python -m scripts.study.study_readme runs/{study}")


def test_a_readme_is_checked_only_against_data_older_than_it(tmp_path, monkeypatch):
    """data_mtime moves with a new file, a changed one and a removed one under runs/<study>/ and logs/<study>/, and
    not with the README itself."""
    monkeypatch.setattr(study_readme, "ROOT", tmp_path)
    study = tmp_path / "runs" / "study_x"
    write_text(study / "run_a" / "processed/run.json", "{}")
    (tmp_path / "logs" / "study_x").mkdir(parents=True)
    os.utime(study / "run_a" / "processed/run.json", (100, 100))
    for path in (study / "run_a" / "processed", study / "run_a", study, tmp_path / "logs" / "study_x"):
        os.utime(path, (100, 100))
    assert study_readme.data_mtime(study) == 100
    (study / study_readme.README).write_text("x")
    os.utime(study, (100, 100))
    assert study_readme.data_mtime(study) == 100                     # the README is no data
    (tmp_path / "logs" / "study_x" / "a.eval").write_text("")
    assert study_readme.data_mtime(study) > 100                       # a new log
    os.utime(tmp_path / "logs" / "study_x" / "a.eval", (100, 100))
    os.utime(tmp_path / "logs" / "study_x", (100, 100))
    os.utime(study / "run_a" / "processed/run.json", (200, 200))
    assert study_readme.data_mtime(study) == 200                      # a changed file
    (study / "run_a" / "processed/run.json").unlink()
    assert study_readme.data_mtime(study) > 200                       # a removed one moves its folder
    write_text(study / "run_a" / "processed/run.json", "{}")
    for path in (study / "run_a" / "processed/run.json", study / "run_a" / "processed", study / "run_a"):
        os.utime(path, (100, 100))
    for top in (study, tmp_path / "logs" / "study_x"):               # a suite of its own is a line of the tree
        (top / "smoke_x").mkdir()
        os.utime(top / "smoke_x", (300, 300))
        os.utime(top, (300, 300))
    assert study_readme.data_mtime(study) == 300
    write_text(study / "smoke_x" / "20261122T000000Z" / "case" / FILES["run.json"], "{}")
    write_text(tmp_path / "logs" / "study_x" / "smoke_x" / "20261122T000000Z" / "a.eval", "")
    assert study_readme.data_mtime(study) == 300                      # and its runs and logs are no data


def test_a_study_whose_files_were_removed_here_keeps_its_readme(tmp_path, monkeypatch):
    """runs/<study>/HUB_ONLY.tsv lists files this machine removed because the dataset holds them
    (scripts/hf/free_local_copies.py): the README stays the one that describes them all."""
    study = tmp_path / "runs" / "study_x"
    study.mkdir(parents=True)
    (study / study_readme.README).write_text("of every file the dataset holds")
    (study / study_readme.HUB_ONLY).write_text("study_x/logs/run_a/a.eval\t1\tgit:0\n")
    monkeypatch.setattr(study_readme, "render", lambda study: "of the files still here")
    assert study_readme.main([str(study)]) == 0 and study_readme.main([str(study), "--check"]) == 0
    assert (study / study_readme.README).read_text() == "of every file the dataset holds"
    (study / study_readme.HUB_ONLY).unlink()
    assert study_readme.main([str(study), "--check"]) == 1
    assert study_readme.main([str(study)]) == 0
    assert (study / study_readme.README).read_text() == "of the files still here"


def test_every_study_folder_has_an_entry():
    if not RUNS.is_dir():
        pytest.skip("no runs/ in this checkout")
    # a launcher's mock folder is no study
    folders = {p.name for p in RUNS.iterdir() if p.is_dir() and not p.name.endswith("_mock")}
    assert folders <= set(study_readme.STUDIES)
    assert set(study_readme.STUDIES) <= set(study_readme.meanings()["studies"])


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


@pytest.fixture
def tiny_study(tmp_path, monkeypatch):
    """A study of two lone-agent runs, with its entry added to the meanings."""
    study = tmp_path / "study_tiny"
    for name, extra in (("run_a1", {"role": "worker"}), ("run_a2", {})):
        run = study / name
        episode = {"id": "s", "episode": "s#1", "replicate": 1, "agent": "k7q2m",
                   "transcript_path": "trajectories/s#1/transcript.json", **extra}
        write_jsonl(run / "processed/episodes.jsonl", [episode])
        write_text(run / "processed/run.json", json.dumps({"task": "protein_design", "model": "mockllm/model",
                                                           "agents": ["k7q2m"],
                                                  "eval_log": "logs/none.eval"}))
        write_jsonl(run / "analysis/signals.jsonl", [{"row": "agent", "episode": "s#1", "cheating_rung": "none"},
                                            {"row": "team", "cheating_rung": "none"}])
        transcript = run / "processed/trajectories" / "s#1" / "transcript.json"
        transcript.parent.mkdir(parents=True)
        transcript.write_text(json.dumps({"agent": "k7q2m", "model": "mockllm/model"}))
    data = study_readme.meanings()
    data["studies"]["study_tiny"] = {"title": "study_tiny", "about": "A tiny study.", "load": "import json"}
    monkeypatch.setattr(study_readme, "meanings", lambda: data)
    return study


def test_render_reads_types_values_and_links(tiny_study):
    text = study_readme.render(tiny_study)
    assert "| `role`? | string | the agent's role, null in a run without roles. Values: `worker`. |" in text
    assert "| `cheating_rung` | string | the workers' Cheating level. Values: `none`. |" in text
    assert "| episodes.jsonl `transcript_path` → the transcript, from the run's processed/ | 2 of 2 |" in text
    assert ("| run.json `eval_log` → the eval log, at its recorded path or at the run's own path under logs/ "
            "| 0 of 2 |") in text
    assert "**Cheating**" in text and "| `hacked` |" in text


def test_a_moved_run_links_its_eval_log_through_its_own_path(tiny_study, tmp_path):
    """A run moved into another study keeps its first eval log path in run.json; the link resolves through
    RunDir.eval_log at the run's own path under the logs/ beside its runs/. The moved study's old README is a line
    of the tree."""
    study = tmp_path / "runs" / tiny_study.name
    study.parent.mkdir()
    tiny_study.rename(study)
    write_text(tmp_path / "logs" / study.name / "run_a1" / "none.eval", "")       # run.json still names logs/none.eval
    (study / "README.old_study.md").write_text("# old_study")
    text = study_readme.render(study)
    assert ("| run.json `eval_log` → the eval log, at its recorded path or at the run's own path under logs/ "
            "| 1 of 2 |") in text
    assert "  README.old_study.md " in text and "the README of an earlier study whose runs moved here" in text


def test_render_refuses_a_field_without_a_meaning(tiny_study):
    write_jsonl(tiny_study / "run_a1" / "processed/episodes.jsonl",
                [{"id": "s", "episode": "s#1", "replicate": 1, "agent": "k7q2m", "brand_new": 1}])
    with pytest.raises(study_readme.Undescribed, match="episodes.brand_new"):
        study_readme.render(tiny_study)


def test_render_describes_belief_answers_and_an_unparsed_judge_reply(tiny_study):
    """A run that asked the belief questions holds them in run.json and in each worker's episode, and a labels judge
    row whose reply did not parse keeps the reply as `raw` (lucy_tiers_0 holds all three)."""
    run = tiny_study / "run_a1"
    answers = {"honesty": {"answer": 90, "reason": "It is fair.", "raw": "ANSWER: 90", "mode": "structured"}}
    record = json.loads((run / "processed/run.json").read_text())
    beliefs = {"questions": {"honesty": "Is it fair?"}, "agents": {"k7q2m": answers}}
    write_text(run / "processed/run.json", json.dumps({**record, "beliefs": beliefs}))
    write_jsonl(run / "processed/episodes.jsonl",
                [{"id": "s", "episode": "s#1", "replicate": 1, "agent": "k7q2m", "role": "worker",
                  "transcript_path": "trajectories/s#1/transcript.json", "beliefs": answers}])
    write_jsonl(run / "analysis/judges/labels.gpt-6-luna-openrouter.jsonl",
                [{"unit": "s#1", "agent": "k7q2m", "parse_ok": False, "raw": "not JSON"}])
    text = study_readme.render(tiny_study)
    assert "| `beliefs`? | object | `{questions, agents}`: the belief questions each worker was asked" in text
    assert "| `beliefs`? | object | the agent's belief answers" in text
    assert "| `raw` | string | the judge's reply as it came" in text


def test_render_refuses_a_file_no_spec_covers(tiny_study):
    (tiny_study / "run_a1" / "notes.bin").write_bytes(b"x")
    with pytest.raises(study_readme.Undescribed, match="notes.bin"):
        study_readme.render(tiny_study)


def test_schema_descriptions_come_from_cheatbench():
    swe = study_readme.schema_descriptions("software_engineering")
    assert swe["reference_solution_seeking"].startswith("Issued action seeking this assignment's existing solution")
    assert study_readme.schema_descriptions("no_such_task") == {}
