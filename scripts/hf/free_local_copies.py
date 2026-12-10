"""Remove this machine's copy of a study's files that the Hugging Face dataset holds with the same bytes.

    make hf-free STUDY=<study> [ONLY="tmp_snapshots.json *.eval"] [LOGS=1] [ARCHIVED=1] [APPLY=1]

Without APPLY=1 (--apply) it lists what would go and removes nothing.
"""
from __future__ import annotations

import argparse
import contextlib
import fnmatch
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # run as a file, `python scripts/hf/free_local_copies.py`, as well as with -m
    sys.path.insert(0, str(ROOT))

from huggingface_hub import HfApi  # noqa: E402

from scripts.hf import upload_runs_to_hf as upload  # noqa: E402
from scripts.study.archive_study import ARCHIVE  # noqa: E402
from src.utils import progress  # noqa: E402

PROG = "python scripts/hf/free_local_copies.py"
QUIET_SECONDS = 3600
"""A file written more recently than this stays: something may still be producing it."""
NOT_THERE, OTHER_BYTES, RECENT = "not on the Hub", "other bytes on the Hub", "written in the last hour"
EPILOG = """\
The files are the ones the upload sends (scripts/hf/upload_runs_to_hf.py), under the same dataset paths. --only takes
file names (tmp_snapshots.json, '*.eval'); --logs takes every file of logs/<study>/. One of the two is required: nothing
is chosen by default.

A file is removed only when, at that moment, the Hub lists its path with the same size and hash, and the file was not
written in the last hour. A file the Hub does not hold, holds with other bytes, or that was written lately stays and is
named. Each removed path is first written to runs/<study>/HUB_ONLY.tsv with the Hub's size and hash. The upload never
sends that file, and its --delete-stale never deletes a path it lists, so the Hub's copy stays the copy.

Bring files back with `make hf-pull STUDY=<study> [RUN=<run>]`, and DEST=OLD for a study under OLD/.
It exits 1 when a chosen file stayed because the Hub does not hold its bytes, and 2 when it refuses to start.
"""


def refuse(message: str) -> None:
    print(f"{PROG}: error: {message}", file=sys.stderr)
    raise SystemExit(2)


def wanted(remote: str, study: str, only: list[str], logs: bool) -> bool:
    """Whether a dataset path is chosen: a file of the study's logs with --logs, or a file name --only matches."""
    if logs and remote.startswith(f"{study}/logs/"):
        return True
    return any(fnmatch.fnmatchcase(remote.rsplit("/", 1)[-1], pattern) for pattern in only)


def identity(entry) -> str:
    """The Hub's own name for a file's bytes: its LFS sha256, or its git blob id."""
    lfs = getattr(entry, "lfs", None)
    if lfs is not None:
        return f"sha256:{lfs.get('sha256') if isinstance(lfs, dict) else getattr(lfs, 'sha256', None)}"
    return f"git:{entry.blob_id}"


def main(argv: list[str] | None = None, root: Path = ROOT, now=time.time) -> int:
    parser = argparse.ArgumentParser(prog=PROG, description=__doc__, epilog=EPILOG,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("study", help="a folder of runs/, e.g. disregulator_0")
    parser.add_argument("--only", action="append", default=[], metavar="NAME",
                        help="a file name to free, e.g. tmp_snapshots.json or '*.eval' (repeat, or several in one "
                             "quoted value)")
    parser.add_argument("--logs", action="store_true", help="every file of logs/<study>/ that the upload sends")
    parser.add_argument("--archived", action="store_true",
                        help=f"the study is an archived one: under {ARCHIVE}/runs and {ARCHIVE}/logs")
    parser.add_argument("--apply", action="store_true", help="remove the files; without it, only list them")
    parser.add_argument("--token", help="a Hugging Face token; by default HF_TOKEN, then the saved login, else none")
    parser.add_argument("--repo", default=upload.REPO, help=f"the dataset (default {upload.REPO})")
    args = parser.parse_args(argv)
    only = [pattern for value in args.only for pattern in value.split()]
    if not only and not args.logs:
        refuse("say what to free: --only <file name> (tmp_snapshots.json, '*.eval') or --logs")
    root = root / ARCHIVE if args.archived else root

    items, _ = upload.select(args.study, [], root)
    every = [pair for files in items.values() for pair in files]
    chosen = [(remote, path) for remote, path in every if wanted(remote, args.study, only, args.logs)]
    if not chosen:
        refuse(f"no file of {args.study} that the upload sends matches; nothing to free")

    token, _ = upload.find_token(args.token)
    progress.step(f"List {args.study} on the Hub")
    try:
        api = HfApi(token=token or False)
        hub = upload.hub_tree(api, args.repo, args.study, *upload.reach(args.study, []))
    except Exception as ex:  # the library's message, the token taken out
        refuse(f"listing the Hub failed: {type(ex).__name__}: {str(ex).replace(token, '<token>') if token else ex}")
    if not hub:
        refuse(f"the Hub lists no file under {args.study}/; nothing was removed")
    progress.detail("repo", f"{args.repo} (dataset)")
    progress.detail("hub", f"{len(hub)} files under {args.study}/")
    progress.detail("chosen", f"{len(chosen)} of the {len(every)} local files the upload sends")

    manifest = root / "runs" / args.study / upload.HUB_ONLY
    kept: dict[str, list[str]] = {NOT_THERE: [], OTHER_BYTES: [], RECENT: []}
    freed = freed_bytes = 0
    progress.step(("Remove" if args.apply else "Check") + f" {len(chosen)} files against the Hub's bytes")
    with (manifest.open("a") if args.apply else contextlib.nullcontext()) as record, \
            progress.Counter(len(chosen), "checked", "files") as count:
        for remote, path in chosen:
            count.tick()
            entry, stat = hub.get(remote), path.stat()
            if entry is None:
                kept[NOT_THERE].append(remote)
            elif now() - stat.st_mtime < QUIET_SECONDS:
                kept[RECENT].append(remote)
            elif not upload.same(path, entry):
                kept[OTHER_BYTES].append(remote)
            else:
                if args.apply:
                    record.write(f"{remote}\t{entry.size}\t{identity(entry)}\n")
                    record.flush()
                    os.fsync(record.fileno())
                    path.unlink()
                freed, freed_bytes = freed + 1, freed_bytes + stat.st_size

    for why, names in kept.items():
        for remote in names:
            progress.detail("stays", f"{remote} ({why})")
    progress.detail("removed" if args.apply else "would go", f"{freed} files, {freed_bytes / 1e9:.2f} GB")
    for why, names in kept.items():
        progress.detail(why, len(names))
    if args.apply and freed:
        progress.detail("record", manifest)
    stayed = len(kept[NOT_THERE]) + len(kept[OTHER_BYTES])
    summary = (f"{freed} of {len(chosen)} files " + ("removed" if args.apply else "would go; nothing was removed")
               + f", {freed_bytes / 1e9:.2f} GB")
    if stayed:
        progress.failed(f"{summary}; {stayed} stayed because the Hub does not hold their bytes")
        return 1
    progress.done(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
