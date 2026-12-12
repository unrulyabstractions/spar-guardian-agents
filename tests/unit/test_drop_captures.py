"""scripts/box/drop_captures.py: it removes only the captured files of boxes recorded as gone, keeps each box's records,
removes nothing without --apply, and leaves a box that is not recorded or was written lately."""
from __future__ import annotations

import json
import os
import time

import pytest

from scripts.box import drop_captures as drop

OLD = time.time() - 7200


def box(boxes, name: str, gone: bool | None) -> None:
    """A box folder with captured files, a sandbox disk captured directly, and its records; gone None: no record."""
    folder = boxes / name
    for path, data in (("files/root/docker_saved/c1/upper/main.go", b"package main"),
                       ("files/root/.local/share/inspect_ai/traces/t.log", b"trace"),
                       ("docker_direct/containers/c1.tar", b"tar"), ("docker_direct.try1/x", b"x"),
                       ("manifest.jsonl", b"{}\n"), ("conflicts/local_stale/logs/a.eval", b"e"),
                       ("ssh_config", b"Host x")):
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(data)
    if gone is not None:
        with (boxes / "destroyed.jsonl").open("a") as record:
            record.write(json.dumps({"id": int(name), "gone_from_account": gone}) + "\n")


@pytest.fixture
def boxes(tmp_path):
    box(tmp_path, "101", True)
    box(tmp_path, "102", True)
    (tmp_path / "launch-l0a1b2c").mkdir()
    (tmp_path / "launch-l0a1b2c" / "pinned.json").write_text("{}")
    for path in tmp_path.rglob("*"):
        os.utime(path, (OLD, OLD))
    return tmp_path


def kept(folder) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


RECORDS = ["conflicts/local_stale/logs/a.eval", "manifest.jsonl", "ssh_config"]


def test_the_captured_files_of_a_gone_box_go_and_its_records_stay(boxes, capsys):
    assert drop.main(["--apply"], boxes) == 0
    assert kept(boxes / "101") == RECORDS and kept(boxes / "102") == RECORDS
    assert (boxes / "launch-l0a1b2c" / "pinned.json").is_file() and (boxes / "destroyed.jsonl").is_file()
    rows = [json.loads(line) for line in (boxes / "dropped.jsonl").read_text().splitlines()]
    assert [(row["id"], row["dropped"], row["files"], row["bytes"]) for row in rows] == [
        ("101", ["docker_direct", "docker_direct.try1", "files"], 4, 21),
        ("102", ["docker_direct", "docker_direct.try1", "files"], 4, 21)]
    assert "2 of 2 boxes, 8 files, 0.00 GB removed" in capsys.readouterr().out


def test_without_apply_nothing_goes(boxes, capsys):
    before = kept(boxes)
    assert drop.main([], boxes) == 0
    assert kept(boxes) == before and not (boxes / "dropped.jsonl").exists()
    assert "would go; nothing was removed" in capsys.readouterr().out


@pytest.mark.parametrize("gone", [None, False])
def test_a_box_not_recorded_as_gone_stays_and_fails_the_run(boxes, capsys, gone):
    box(boxes, "103", gone)
    for path in (boxes / "103").rglob("*"):
        os.utime(path, (OLD, OLD))
    before = kept(boxes / "103")
    assert drop.main(["--apply"], boxes) == 1
    assert kept(boxes / "103") == before and kept(boxes / "101") == RECORDS
    assert "103: destroyed.jsonl does not record it as gone from the account" in capsys.readouterr().out


def test_a_box_written_in_the_last_hour_stays(boxes, capsys):
    os.utime(boxes / "102" / "files/root/docker_saved/c1/upper/main.go", None)
    before = kept(boxes / "102")
    assert drop.main(["--apply"], boxes) == 1
    assert kept(boxes / "102") == before and kept(boxes / "101") == RECORDS
    assert "102: written in the last hour" in capsys.readouterr().out


def test_files_and_folders_that_deny_writing_still_go(boxes):
    locked = boxes / "101" / "files/root/docker_saved/c1/upper"
    os.chmod(locked / "main.go", 0o000)
    os.chmod(locked, 0o500)
    assert drop.main(["--apply"], boxes) == 0
    assert kept(boxes / "101") == RECORDS


def test_a_link_out_of_a_capture_is_not_followed(boxes, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    (outside / "keep.txt").write_text("mine")
    os.symlink(outside, boxes / "101" / "files" / "link")
    os.utime(boxes / "101" / "files", (OLD, OLD))
    os.utime(outside / "keep.txt", None)                           # a recent file behind the link does not count
    assert drop.main(["--apply"], boxes) == 0
    assert (outside / "keep.txt").read_text() == "mine" and kept(boxes / "101") == RECORDS


def test_it_refuses_a_folder_with_nothing_to_remove(tmp_path, capsys):
    (tmp_path / "101").mkdir()
    (tmp_path / "101" / "manifest.jsonl").write_text("{}\n")
    assert drop.main(["--apply"], tmp_path) == 2
    assert "holds files/ or docker_direct*/" in capsys.readouterr().err
