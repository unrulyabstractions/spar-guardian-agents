"""Remove the bulk of destroyed boxes' captures from logs/boxes/: the copies of each box's files and sandbox disks.

    python -m scripts.box.drop_captures            lists what would go, per box
    python -m scripts.box.drop_captures --apply    removes it

Nothing else holds these files: a removal cannot be undone. Run it only at the user's word.

Of a box's folder, files/ and docker_direct*/ go: the copies of its files outside the repository's runs/ and logs/
(Docker's saved sandbox disks, Inspect's traces). Its ssh config, capture marker, manifest, launch record and
conflicts/ stay, and so does logs/boxes/destroyed.jsonl. A box goes only when destroyed.jsonl records it as gone from
the account and nothing under its folder was written in the last hour. Each removal is first written to
logs/boxes/dropped.jsonl with its files and bytes. It exits 1 when a folder with such files was left in place.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from scripts.box.fleet_layout import BOXES
from src.utils import progress

PROG = "python -m scripts.box.drop_captures"
QUIET_SECONDS = 3600
"""A box folder written more recently than this stays: a capture may still be running."""
BULK = ("files", "docker_direct*")
"""The entries of a box's folder that go."""


def gone_boxes(boxes: Path) -> set[str]:
    """The ids destroyed.jsonl records as gone from the account."""
    record = boxes / "destroyed.jsonl"
    if not record.is_file():
        return set()
    rows = [json.loads(line) for line in record.read_text().splitlines() if line.strip()]
    return {str(row["id"]) for row in rows if row.get("gone_from_account") is True}


def bulk_of(folder: Path) -> list[Path]:
    return sorted(entry for pattern in BULK for entry in folder.glob(pattern)
                  if entry.is_dir() and not entry.is_symlink())


def measure(entries: list[Path]) -> tuple[int, int, float]:
    """The files, their bytes and the newest change under the entries, links not followed."""
    files = size = 0
    newest = 0.0
    for entry in entries:
        for top, _, names in os.walk(entry):
            newest = max(newest, os.lstat(top).st_mtime)
            for name in names:
                info = os.lstat(os.path.join(top, name))
                files, size, newest = files + 1, size + info.st_size, max(newest, info.st_mtime)
    return files, size, newest


def remove(entry: Path) -> None:
    """Remove a folder whose captured files and folders may deny writing to their owner."""
    def retry(function, path, _):
        os.chmod(os.path.dirname(path), stat.S_IRWXU)
        if not os.path.islink(path):
            os.chmod(path, stat.S_IRWXU)
        function(path)
    shutil.rmtree(entry, onerror=retry)


def main(argv: list[str] | None = None, boxes: Path = BOXES, now=time.time) -> int:
    parser = argparse.ArgumentParser(prog=PROG, description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="remove the files; without it, only list them")
    args = parser.parse_args(argv)
    if not boxes.is_dir():
        print(f"{PROG}: error: no folder {boxes}", file=sys.stderr)
        return 2
    gone = gone_boxes(boxes)
    folders = [(folder, bulk_of(folder)) for folder in sorted(boxes.iterdir()) if folder.is_dir()]
    folders = [(folder, bulk) for folder, bulk in folders if bulk]
    if not folders:
        print(f"{PROG}: error: no box folder under {boxes} holds files/ or docker_direct*/", file=sys.stderr)
        return 2
    progress.step(("Remove" if args.apply else "List") + f" the captured files of {len(folders)} boxes")
    dropped = dropped_files = dropped_bytes = 0
    left: list[str] = []
    with (boxes / "dropped.jsonl").open("a") if args.apply else open(os.devnull, "w") as record, \
            progress.Counter(len(folders), "read", "boxes") as count:
        for folder, bulk in folders:
            count.tick()
            if folder.name not in gone:
                left.append(f"{folder.name}: destroyed.jsonl does not record it as gone from the account")
                continue
            files, size, newest = measure(bulk)
            if now() - newest < QUIET_SECONDS:
                left.append(f"{folder.name}: written in the last hour")
                continue
            if args.apply:
                record.write(json.dumps({"id": folder.name, "dropped": [entry.name for entry in bulk], "files": files,
                                         "bytes": size,
                                         "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
                             + "\n")
                record.flush()
                os.fsync(record.fileno())
                for entry in bulk:
                    remove(entry)
            dropped, dropped_files, dropped_bytes = dropped + 1, dropped_files + files, dropped_bytes + size
    for line in left:
        progress.detail("stays", line)
    summary = (f"{dropped} of {len(folders)} boxes, {dropped_files} files, {dropped_bytes / 1e9:.2f} GB "
               + ("removed" if args.apply else "would go; nothing was removed"))
    if left:
        progress.failed(f"{summary}; {len(left)} left in place")
        return 1
    progress.done(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
