"""scripts/hf/free_local_copies.py with no network: a file goes only when the Hub holds its bytes, what stays and why,
that nothing goes without --apply, what it refuses, and that the upload never deletes a freed path from the Hub."""
from __future__ import annotations

import os
import time

import pytest
from huggingface_hub import RepoFile
from huggingface_hub.errors import EntryNotFoundError

from scripts.hf import free_local_copies as free
from scripts.hf import upload_runs_to_hf as upload
from tests.support.run_files import git_blob_id, write_bytes, write_text

OLD = time.time() - 7200
SNAPSHOT, LOG = "study_x/runs/run_a/processed/tmp_snapshots.json", "study_x/logs/run_a/a.eval"
RUN_JSON, OTHER = "study_x/runs/run_a/processed/run.json", "study_x/runs/run_b/processed/tmp_snapshots.json"
NAME = SNAPSHOT.rsplit("/", 1)[-1]
"""The snapshot file's name, as --only takes it."""


class FakeApi:
    """Lists the Hub's files from memory."""
    hub: dict[str, bytes] = {}

    def __init__(self, token=None):
        pass

    def list_repo_tree(self, repo_id, path_in_repo=None, *, recursive=False, repo_type=None):
        prefix = path_in_repo.rstrip("/") + "/"
        found = [RepoFile(path=path, size=len(data), oid=git_blob_id(data))
                 for path, data in sorted(FakeApi.hub.items()) if path.startswith(prefix)]
        if not found:
            raise EntryNotFoundError(f"404 {path_in_repo}")
        return found


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setattr(upload, "get_token", lambda: None)
    monkeypatch.setattr(free, "HfApi", FakeApi)
    monkeypatch.setattr(upload, "HfApi", FakeApi)
    monkeypatch.setattr(upload, "secrets", lambda: {})


@pytest.fixture
def root(tmp_path):
    """A study of two runs whose every file the Hub holds with the same bytes, all written two hours ago."""
    runs, logs = tmp_path / "runs" / "study_x", tmp_path / "logs" / "study_x"
    write_text(runs / "run_a" / "processed/run.json", '{"eval_log": "logs/study_x/run_a/a.eval"}')
    write_bytes(runs / "run_a" / "processed/tmp_snapshots.json", b"snapshots of a")
    write_text(runs / "run_b" / "processed/run.json", "{}")
    write_bytes(runs / "run_b" / "processed/tmp_snapshots.json", b"snapshots of b")
    write_bytes(logs / "run_a" / "a.eval", b"the log of a")
    write_bytes(logs / "run_a" / "0_journal.eval", b"an aborted start: no run names it")
    FakeApi.hub = {remote: path.read_bytes()
                   for files in upload.select("study_x", [], tmp_path)[0].values() for remote, path in files}
    for path in tmp_path.rglob("*"):
        os.utime(path, (OLD, OLD))
    return tmp_path


def here(root, remote: str) -> bool:
    return upload.local_path(remote, root).is_file()


def test_a_file_the_hub_holds_goes_and_is_recorded_and_every_other_file_stays(root):
    assert free.main(["study_x", "--only", NAME, "--apply"], root) == 0
    assert not here(root, SNAPSHOT) and not here(root, OTHER)
    assert here(root, RUN_JSON) and here(root, LOG)
    record = (root / "runs" / "study_x" / upload.HUB_ONLY).read_text().splitlines()
    assert record == [f"{SNAPSHOT}\t14\tgit:{git_blob_id(b'snapshots of a')}",
                      f"{OTHER}\t14\tgit:{git_blob_id(b'snapshots of b')}"]


def test_without_apply_nothing_goes_and_nothing_is_recorded(root, capsys):
    assert free.main(["study_x", "--only", "tmp_snapshots.json *.eval"], root) == 0
    assert here(root, SNAPSHOT) and here(root, OTHER) and here(root, LOG)
    assert not (root / "runs" / "study_x" / upload.HUB_ONLY).exists()
    assert "3 of 3 files would go; nothing was removed" in capsys.readouterr().out


def test_a_file_whose_bytes_differ_on_the_hub_stays_and_fails_the_run(root, capsys):
    FakeApi.hub[SNAPSHOT] = b"snapshots of A"                       # the same size, other bytes
    assert free.main(["study_x", "--only", NAME, "--apply"], root) == 1
    assert here(root, SNAPSHOT) and not here(root, OTHER)
    assert f"{SNAPSHOT} (other bytes on the Hub)" in capsys.readouterr().out


def test_a_file_the_hub_does_not_hold_stays_and_fails_the_run(root, capsys):
    del FakeApi.hub[SNAPSHOT]
    assert free.main(["study_x", "--only", NAME, "--apply"], root) == 1
    assert here(root, SNAPSHOT) and not here(root, OTHER)
    assert f"{SNAPSHOT} (not on the Hub)" in capsys.readouterr().out


def test_a_file_written_in_the_last_hour_stays(root, capsys):
    os.utime(upload.local_path(SNAPSHOT, root), None)
    assert free.main(["study_x", "--only", NAME, "--apply"], root) == 0
    assert here(root, SNAPSHOT) and not here(root, OTHER)
    assert f"{SNAPSHOT} (written in the last hour)" in capsys.readouterr().out


def test_logs_takes_the_runs_own_log_and_leaves_the_log_no_run_names(root):
    assert free.main(["study_x", "--logs", "--apply"], root) == 0
    assert not here(root, LOG) and here(root, SNAPSHOT)
    assert (root / "logs" / "study_x" / "run_a" / "0_journal.eval").is_file()


@pytest.mark.parametrize("argv, says", [
    (["study_x", "--apply"], "say what to free"),
    (["study_x", "--only", "nothing_named_so.json", "--apply"], "nothing to free"),
    (["study_none", "--logs", "--apply"], "no study runs/study_none/"),
])
def test_it_refuses_no_choice_an_empty_choice_and_a_study_that_is_not_here(root, capsys, argv, says):
    with pytest.raises(SystemExit) as stop:
        free.main(argv, root)
    assert stop.value.code == 2 and says in capsys.readouterr().err
    assert here(root, SNAPSHOT) and here(root, LOG)


def test_it_refuses_when_the_hub_lists_nothing(root, capsys):
    FakeApi.hub = {}
    with pytest.raises(SystemExit) as stop:
        free.main(["study_x", "--logs", "--apply"], root)
    assert stop.value.code == 2 and "the Hub lists no file" in capsys.readouterr().err
    assert here(root, LOG)


def test_an_archived_study_is_freed_under_old(root):
    (root / "OLD").mkdir()
    os.rename(root / "runs", root / "OLD" / "runs")
    os.rename(root / "logs", root / "OLD" / "logs")
    assert free.main(["study_x", "--logs", "--archived", "--apply"], root) == 0
    assert not (root / "OLD" / "logs" / "study_x" / "run_a" / "a.eval").exists()
    assert (root / "OLD" / "runs" / "study_x" / upload.HUB_ONLY).is_file()


def test_the_upload_never_deletes_a_freed_path_from_the_hub_and_never_sends_the_record(root):
    assert free.main(["study_x", "--only", NAME, "--apply"], root) == 0
    every = [pair for files in upload.select("study_x", [], root)[0].values() for pair in files]
    assert upload.HUB_ONLY not in {path.name for _, path in every}
    hub = upload.hub_tree(FakeApi(), upload.REPO, "study_x", *upload.reach("study_x", []))
    ops = upload.compare(every, hub, "study_x", root, delete_stale=True)
    assert sorted(ops["keep"]) == [SNAPSHOT, OTHER] and ops["delete"] == [] and ops["stale"] == []
    upload.local_path(RUN_JSON, root).unlink()                      # a file gone with no record is still stale
    every = [pair for pair in every if pair[0] != RUN_JSON]
    assert upload.compare(every, hub, "study_x", root, delete_stale=True)["delete"] == [RUN_JSON]
