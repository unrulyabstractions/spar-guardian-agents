"""What the access-log and network-log tests share to build a sidecar's rows: a moment as a UTC datetime, the tool
root's command line and its digest as the sidecar records them, and a tool root's process row.

    moment(START)                               # datetime of an epoch second, UTC
    root("cat notes.txt", pid=600)              # the process row of a tool call's root shell
"""
from __future__ import annotations

from datetime import datetime, timezone

from src.sandbox.access_log import access_monitor_daemon as daemon

TOOL_ROOT = "timeout -k 5s 300s bash --login -c"
"""The command line every tool call's root shell runs under (src/sandbox/command_jobs.py)."""


def moment(seconds: float) -> datetime:
    """The epoch second as a UTC datetime."""
    return datetime.fromtimestamp(seconds, timezone.utc)


def digest(command: str) -> str:
    """The sidecar's digest of a tool root's argv running the command."""
    return daemon.exec_digest([b"timeout", b"-k", b"5s", b"300s", b"bash", b"--login", b"-c", command.encode()])


def root(command: str, *, cmd: str | None = None, pid: int = 500, detached: bool = False) -> dict:
    """The process row of a tool call's root shell running the command."""
    return {"pid": pid, "ns_pid": 1 if detached else 7, "cmd": cmd or f"{TOOL_ROOT} {command}",
            "sha256": digest(command), "detached": detached}
