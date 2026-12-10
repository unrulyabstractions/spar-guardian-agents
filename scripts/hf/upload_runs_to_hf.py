"""Upload a study's runs and their eval logs to the Hugging Face dataset unrulyabstractions/spar-swarm.

Give a token once: run `hf auth login`, or `export HF_TOKEN=<token>`. Then upload:

    make hf-upload STUDY=<study> [RUN=<run>] [DRY_RUN=1] [DELETE_STALE=1] [LISTING=<file>] [ARCHIVED=1]

ARCHIVED=1 (--archived) takes the study from OLD/runs and OLD/logs, where scripts/study/archive_study.py puts a study
that is over; its paths in the dataset are the same.
"""
from __future__ import annotations

import argparse
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # run as a file, `python scripts/hf/upload_runs_to_hf.py`, as well as with -m
    sys.path.insert(0, str(ROOT))

from huggingface_hub import CommitOperationAdd, CommitOperationDelete, HfApi, RepoFile, get_token  # noqa: E402
from huggingface_hub.errors import EntryNotFoundError  # noqa: E402

from scripts.hf.publish_arena_capstone import (  # noqa: E402  (publish also teaches zipfile Inspect's zstd members)
    same,
    secrets,
)
from scripts.study.archive_study import ARCHIVE  # noqa: E402
from src.measures.run_directory import RunDir  # noqa: E402
from src.utils import progress  # noqa: E402

REPO = "unrulyabstractions/spar-swarm"
PROG = "python scripts/hf/upload_runs_to_hf.py"
OLD_LAYOUT = "set_aside_"
"""logs/<study>/set_aside_*/ hold old-layout copies of runs made again (a run folder and its log side by side). They
never go, and --delete-stale deletes the Hub's copies of them when no local file of runs/<study>/ names them."""
CONSOLE_LOGS = ("run_study", "screen")
"""The folders of logs/<study>/ that hold a run's console log as <run>.log: run_study/, where every launched run of a
study writes it, and screen/, where the example screens write theirs."""
COMMIT_FILES = 4000
"""The most files one commit adds: a commit of tens of thousands times out at the Hub's gateway (504). A study's
deletes go in its last commit, after every add has landed."""
KINDS = ("add", "change", "same", "delete", "stale", "keep")
"""What the upload does to a dataset path; compare says which is which."""
HUB_ONLY = "HUB_ONLY.tsv"
"""runs/<study>/HUB_ONLY.tsv lists the dataset paths whose file here scripts/hf/free_local_copies.py removed after it
proved the Hub holds the same bytes (path, size, hash). The file never goes to the Hub, and --delete-stale never
deletes a path it lists: the Hub's copy of such a file is the copy."""
NO_TOKEN = "no Hugging Face token: run `hf auth login`, or `export HF_TOKEN=<token>`, or pass --token"
EPILOG = """\
runs/<study>/<run>/ goes to <study>/runs/<run>/ in the dataset, and logs/<study>/<run>/ to <study>/logs/<run>/,
beside what the dataset holds; a run's folder goes whole, its processed/ and analysis/. Without --run the whole study
goes, except its smoke* folders (mock smoke tests) and logs/<study>/set_aside_*/ (old-layout copies). A run of the
apart controls is <model>/<task>/<cell>/s<seed>. macOS files (.DS_Store, ._*) never go. Of the .eval files under
logs/<study>/, only a run's own log goes: the one the run.json of the run at the same path under runs/<study>/ names.
An aborted start's journal beside it, or a log folder with no run, stays here and is listed.

The Hub's files under the upload's reach (<study>/runs/ and <study>/logs/; with --run, those runs' paths) are listed
first. A file the Hub holds with the same bytes is skipped, so a rerun resumes. A study's own
documents beside runs/ and logs/ (its README, figures, tables) are never touched. Nothing on the Hub is deleted unless
--delete-stale is given: then a Hub file in reach whose local file does not exist is deleted in the same commit, and so
is a Hub copy of a set_aside_ file that no local file names. --listing writes every add, change, delete and kept file.
It refuses to upload a file that holds a key from this shell, the token or the git email.
"""


def refuse(message: str) -> None:
    print(f"{PROG}: error: {message}", file=sys.stderr)
    raise SystemExit(2)


def find_token(given: str | None) -> tuple[str | None, str | None]:
    """The token and where it came from: --token, else HF_TOKEN, else the login `hf auth login` saved."""
    if given:
        return given, "--token"
    if os.environ.get("HF_TOKEN"):
        return os.environ["HF_TOKEN"], "HF_TOKEN"
    saved = get_token()
    return (saved, "the saved login (hf auth login)") if saved else (None, None)


def junk(path: Path) -> bool:
    return path.name in (".DS_Store", HUB_ONLY) or path.name.startswith("._")


def hub_only(study: str, root: Path) -> set[str]:
    """The dataset paths runs/<study>/HUB_ONLY.tsv lists: files removed here because the Hub holds their bytes."""
    record = root / "runs" / study / HUB_ONLY
    if not record.is_file():
        return set()
    return {line.split("\t")[0] for line in record.read_text().splitlines() if line.strip()}


def files_in(local: Path, remote: str) -> list[tuple[str, Path]]:
    """(path in the dataset, local path) for a file, or for every file under a folder, macOS files left out."""
    if local.is_file():
        return [] if junk(local) else [(remote, local)]
    if not local.is_dir():
        return []
    return [(f"{remote}/{path.relative_to(local).as_posix()}", path) for path in sorted(local.rglob("*"))
            if path.is_file() and not any(junk(Path(part)) for part in path.relative_to(local).parts)]


def named_log(log: Path, runs_dir: Path, logs_dir: Path) -> bool:
    """Whether an .eval file under logs/<study>/ is a run's own log: the run.json of the run at its folder's path
    under runs/<study>/ names a log of its file name (run_directory.RunDir.eval_log finds a log by that name there)."""
    run = RunDir(runs_dir / log.parent.relative_to(logs_dir))
    if not run.is_run():
        return False
    recorded = run.run_json.get("eval_log")
    return bool(recorded) and Path(recorded).name == log.name


def logs_in(logs_dir: Path, runs_dir: Path, rel: str, remote: str) -> tuple[list[tuple[str, Path]], list[Path]]:
    """files_in for logs/<study>/<rel>, without the .eval files no run names (named_log); and those left out."""
    files, stray = [], []
    for name, path in files_in(logs_dir / rel, remote):
        if path.suffix == ".eval" and not named_log(path, runs_dir, logs_dir):
            stray.append(path)
        else:
            files.append((name, path))
    return files, stray


def select(study: str, runs: list[str], root: Path = ROOT) -> tuple[dict[str, list[tuple[str, Path]]], list[str]]:
    """The files to upload by run (or by top-level entry of the study), and what was skipped: the smoke folders, the
    set_aside_ log folders and macOS files by name, and each .eval no run names by its path under logs/<study>/."""
    runs_dir, logs_dir = root / "runs" / study, root / "logs" / study
    if not study or Path(study).name != study or not runs_dir.is_dir():
        here = sorted(p.name for p in (root / "runs").iterdir() if p.is_dir())
        refuse(f"no study runs/{study}/ here; the studies here: {', '.join(here) or 'none'}")
    items, skipped = {}, []
    if runs:
        for run in runs:
            run = run.strip("/").removeprefix(f"runs/{study}/")
            if not run or Path(run).is_absolute() or ".." in Path(run).parts or not (runs_dir / run).is_dir():
                refuse(f"no run runs/{study}/{run}/")
            logs, stray = logs_in(logs_dir, runs_dir, run, f"{study}/logs/{run}")
            consoles = [pair for folder in CONSOLE_LOGS
                        for pair in files_in(logs_dir / folder / f"{run}.log", f"{study}/logs/{folder}/{run}.log")]
            items[run] = files_in(runs_dir / run, f"{study}/runs/{run}") + logs + consoles
            skipped += [path.relative_to(logs_dir).as_posix() for path in stray]
    else:
        names = sorted({p.name for folder in (runs_dir, logs_dir) if folder.is_dir() for p in folder.iterdir()})
        for name in names:
            if name.startswith("smoke") or junk(Path(name)):
                skipped.append(name)
                continue
            if name.startswith(OLD_LAYOUT):
                skipped.append(f"{name} (logs/, old layout)")
                logs, stray = [], []
            else:
                logs, stray = logs_in(logs_dir, runs_dir, name, f"{study}/logs/{name}")
            items[name] = files_in(runs_dir / name, f"{study}/runs/{name}") + logs
            skipped += [path.relative_to(logs_dir).as_posix() for path in stray]
    return {name: files for name, files in items.items() if files}, skipped


def reach(study: str, runs: list[str]) -> tuple[list[str], list[str]]:
    """The Hub's paths this upload answers for: folder prefixes (each ends in /) and single files. Never a study's own
    documents beside its runs/ and logs/."""
    if not runs:
        return [f"{study}/runs/", f"{study}/logs/"], []
    runs = [run.strip("/").removeprefix(f"runs/{study}/") for run in runs]
    return ([prefix for run in runs for prefix in (f"{study}/runs/{run}/", f"{study}/logs/{run}/")],
            [f"{study}/logs/{folder}/{run}.log" for run in runs for folder in CONSOLE_LOGS])


def in_reach(remote: str, folders: list[str], single: list[str]) -> bool:
    return remote in single or any(remote.startswith(prefix) for prefix in folders)


def local_path(remote: str, root: Path) -> Path | None:
    """Where a file of the dataset goes here, the reverse of the upload's mapping; None for a study's own documents
    and for any path that is not a plain relative one. The pull (pull_runs_from_hf) reads the same mapping."""
    parts = remote.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    if len(parts) >= 3 and parts[1] in ("runs", "logs"):
        return root.joinpath(parts[1], parts[0], *parts[2:])
    return None


def hub_tree(api, repo: str, study: str, folders: list[str], single: list[str]) -> dict[str, RepoFile]:
    """The Hub's files in reach, by path: one recursive listing of the collection's folders, kept to the reach."""
    top = [f"{study}/runs", f"{study}/logs"]
    out = {}
    for path in top:
        try:
            out.update({e.path: e for e in api.list_repo_tree(repo, path_in_repo=path, recursive=True,
                                                              repo_type="dataset") if isinstance(e, RepoFile)})
        except EntryNotFoundError:
            pass
    return {path: entry for path, entry in out.items() if in_reach(path, folders, single)}


def named_here(remote: str, study: str, root: Path) -> bool:
    """Whether a local file of runs/<study>/ names a set_aside_ file by its path under logs/<study>/."""
    rel = remote.split("/", 2)[2].encode()
    return any(rel in path.read_bytes() for path in (root / "runs" / study).rglob("*") if path.is_file())


def compare(every: list[tuple[str, Path]], hub: dict[str, RepoFile], study: str, root: Path,
            delete_stale: bool) -> dict[str, list[str]]:
    """Each dataset path by what the upload does to it. add: not on the Hub. change: other bytes there. same: the same
    bytes there. delete (only with delete_stale) and stale (without it): on the Hub, in reach, and either its local file
    is gone or it is a set_aside_ copy no local file names. keep: on the Hub, a local file the upload leaves out, or a
    path HUB_ONLY.tsv lists (hub_only: its file here was removed because the Hub holds it)."""
    out = {kind: [] for kind in KINDS}
    sent = set()
    for remote, path in every:
        sent.add(remote)
        entry = hub.get(remote)
        out["add" if entry is None else "same" if same(path, entry) else "change"].append(remote)
    freed = hub_only(study, root)
    for remote in sorted(set(hub) - sent):
        local = local_path(remote, root)
        gone = local is None or not local.is_file()
        parts = remote.split("/")
        old = parts[1] == "logs" and parts[2].startswith(OLD_LAYOUT)
        if remote in freed:
            out["keep"].append(remote)
        elif gone or (old and not named_here(remote, study, root)):
            out["delete" if delete_stale else "stale"].append(remote)
        else:
            out["keep"].append(remote)
    return out


def leaks(files: list[Path], values: dict[str, bytes]) -> list[str]:
    """Where a file, or a member of an .eval archive, holds one of the values, by the value's name, never the value."""
    out = []
    for path in files:
        data = path.read_bytes()
        out.extend(f"{path}: holds {name}" for name, value in values.items() if value in data)
        if path.suffix == ".eval" and zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                for member in archive.namelist():
                    try:
                        content = archive.read(member)
                    except (NotImplementedError, RuntimeError, zipfile.BadZipFile, OSError) as ex:
                        out.append(f"{path}::{member}: cannot be read ({type(ex).__name__})")
                        continue
                    out.extend(f"{path}::{member}: holds {name}" for name, value in values.items() if value in content)
    return out


def megabytes(files: list[tuple[str, Path]]) -> str:
    return f"{sum(path.stat().st_size for _, path in files) / 1e6:.1f} MB"


def plan(repo: str, study: str, items: dict, skipped: list[str], whole: bool) -> None:
    every = [f for files in items.values() for f in files]
    progress.step(f"Plan the upload of {study}")
    progress.detail("repo", f"{repo} (dataset)")
    progress.detail("study", study + (" (the whole study)" if whole else ""))
    progress.detail("entries" if whole else "runs", len(items))
    progress.detail("files", f"{len(every)}, {megabytes(every)}")
    width = max(len(name) for name in items)
    for name, files in items.items():
        logs = sum(1 for remote, _ in files if remote.endswith(".eval"))
        progress.detail("", f"{name:<{width}}  {len(files):>5} files  {megabytes(files):>10}  ({logs} .eval)")
    if skipped:
        progress.detail("skipped", ", ".join(skipped))


def show(ops: dict[str, list[str]], local: dict[str, Path], hub: dict[str, RepoFile], listing: Path | None) -> None:
    """The counts of each kind, every delete, and with listing a file of every path by kind and both sizes."""
    progress.step("Compare with the Hub")
    progress.detail("hub", f"{len(hub)} files in reach")
    for kind in KINDS:
        progress.detail(kind, len(ops[kind]))
    for remote in ops["delete"]:
        progress.detail("", f"delete {remote}")
    if ops["stale"]:
        progress.detail("note", f"{len(ops['stale'])} stale Hub file(s) stay; --delete-stale deletes them")
    if listing:
        listing.parent.mkdir(parents=True, exist_ok=True)
        with listing.open("w") as out:
            out.write("kind\tpath\tlocal_bytes\thub_bytes\n")
            for kind in KINDS:
                for remote in ops[kind]:
                    size = local[remote].stat().st_size if remote in local else ""
                    out.write(f"{kind}\t{remote}\t{size}\t{hub[remote].size if remote in hub else ''}\n")
        progress.detail("listing", listing)


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(prog=PROG, description=__doc__, epilog=EPILOG,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("study", help="a folder of runs/, e.g. ian_influencers_0")
    parser.add_argument("--run", action="append", default=[], metavar="NAME",
                        help="one run of the study (repeat for several); without it, the whole study")
    parser.add_argument("--token", help="a Hugging Face token; by default HF_TOKEN, then the saved login")
    parser.add_argument("--repo", default=REPO, help=f"the dataset (default {REPO})")
    parser.add_argument("--dry-run", action="store_true", help="list and check what would go; upload nothing")
    parser.add_argument("--delete-stale", action="store_true",
                        help="also delete, in the same commit, the Hub's files in reach whose local file is gone")
    parser.add_argument("--listing", type=Path, metavar="FILE",
                        help="write every path by what the upload does to it (add, change, same, delete, stale, keep)")
    parser.add_argument("--archived", action="store_true",
                        help=f"the study is an archived one: take it from {ARCHIVE}/runs and {ARCHIVE}/logs")
    args = parser.parse_args(argv)
    root = root / ARCHIVE if args.archived else root
    runs = [name for value in args.run for name in value.split()]

    items, skipped = select(args.study, runs, root)
    if not items:
        refuse(f"runs/{args.study}/ holds no file to upload")
    plan(args.repo, args.study, items, skipped, whole=not runs)
    for run in runs:
        if not any(remote.startswith(f"{args.study}/logs/{run}/")
                                           for remote, _ in items.get(run, [])):
            progress.detail("note", f"{run} has no eval log under logs/{args.study}/{run}/")

    token, source = find_token(args.token)
    if not token and not args.dry_run:
        refuse(NO_TOKEN)
    progress.detail("token", "from " + source if token else "none found; the real upload needs one")

    def failed(what: str, ex: Exception, then: str = "") -> None:  # the library's message, the token taken out
        refuse(f"{what} failed: {type(ex).__name__}: {str(ex).replace(token, '<token>') if token else ex}{then}")

    every = [f for files in items.values() for f in files]
    local = dict(every)
    values = secrets() | ({"the Hugging Face token in use": token.encode()} if token else {})
    progress.step(f"Check {len(every)} files for secrets")
    found = leaks([path for _, path in every], values)
    if found:
        print("\n".join(found), file=sys.stderr)
        refuse(f"{len(found)} file(s) hold a key, the token or the git email; nothing was uploaded")
    progress.detail("check", "no key, token or git email in any file")

    folders, single = reach(args.study, runs)
    try:
        api = HfApi(token=token or False)
        hub = hub_tree(api, args.repo, args.study, folders, single)
    except Exception as ex:
        failed("listing the Hub", ex)
    ops = compare(every, hub, args.study, root, args.delete_stale)
    show(ops, local, hub, args.listing)
    if args.dry_run:
        progress.done("dry run: nothing uploaded")
        return 0
    adds = [CommitOperationAdd(path_in_repo=remote, path_or_fileobj=str(local[remote]))
            for remote in ops["add"] + ops["change"]]
    deletes = [CommitOperationDelete(path_in_repo=remote) for remote in ops["delete"]]
    if not adds and not deletes:
        progress.done("the Hub already holds every file with the same bytes; nothing to commit")
        return 0

    message = f"{args.study}: " + ("the whole study" if not runs else ", ".join(runs[:5])
                                   + (f" and {len(runs) - 5} more" if len(runs) > 5 else ""))
    message += f" ({len(ops['add'])} added, {len(ops['change'])} changed, {len(ops['delete'])} deleted)"
    parts = [adds[at:at + COMMIT_FILES] for at in range(0, len(adds), COMMIT_FILES)] or [[]]
    parts[-1] = parts[-1] + deletes
    progress.step(f"Upload {len(adds)} files and delete {len(deletes)} in {len(parts)} commit(s), the deletes last")
    for number, operations in enumerate(parts, 1):
        try:
            commit = api.create_commit(repo_id=args.repo, repo_type="dataset", operations=operations,
                                       commit_message=message + (f", part {number} of {len(parts)}"
                                                                 if len(parts) > 1 else ""))
        except Exception as ex:  # a gateway timeout can come back while the Hub still applies the commit
            failed("the upload", ex, "; the commit may still land, so look at the dataset's commits, then rerun "
                                     "with --dry-run to see what the Hub holds")
        progress.detail("commit", f"{number} of {len(parts)}: {getattr(commit, 'oid', None) or 'unknown'}")
    progress.step("Confirm the Hub's bytes")
    try:
        after = hub_tree(api, args.repo, args.study, folders, single)
    except Exception as ex:
        failed("listing the Hub after the commit", ex)
    bad = [name for name, path in every if name not in after or not same(path, after[name])]
    left = [name for name in ops["delete"] if name in after]
    for name in bad:
        progress.detail("", f"not on the Hub with the same bytes: {name}")
    for name in left:
        progress.detail("", f"still on the Hub after its delete: {name}")
    url = f"https://huggingface.co/datasets/{args.repo}/tree/main/{args.study}"
    what = (f"{len(every) - len(bad)} of {len(every)} files on the Hub with the same bytes, "
            f"{len(ops['delete']) - len(left)} of {len(ops['delete'])} deleted")
    if bad or left:
        progress.failed(f"{what}; {url}")
        return 1
    progress.done(what, out=url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
