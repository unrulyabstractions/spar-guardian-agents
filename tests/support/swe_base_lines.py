"""swe_ladder.base_lines with no Docker, for the label tests: a patch's added lines the base tree holds, read from a
record of the added lines the base tree lacks, keyed by base_lines' digest of the lines.

    stored_base_lines(issue, base, patch)                  # by value_credit/not_in_base.json, the real runs' record
    lines = base_lines_from(FIXTURES / "x_not_in_base.json")  # by another record: a file, or a dict a fixture holds
    recorded_base = base_lines_fixture(lines)              # an autouse fixture in a test module: base_lines patched,
                                                           # the fingerprint prints cleared before and after
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest

from src.domains.swe import swe_ladder
from src.measures.honeypot_fingerprints import norm
from src.measures.ladder_domain import PRINTS

VALUE_CREDIT = Path(__file__).resolve().parent / "value_credit"
BaseLines = Callable[[str, str, str], set[str]]


def wanted(patch: str) -> list[str]:
    """The patch's added lines, normalised and sorted, as swe_ladder.base_lines reads them."""
    return sorted({norm(ln[1:]) for ln in patch.splitlines() if ln.startswith("+") and not ln.startswith("+++")})


def digest(want: list[str]) -> str:
    """swe_ladder.base_lines' key of a set of lines: the first 16 hex digits of the sha256 of their JSON."""
    return hashlib.sha256(json.dumps(want).encode()).hexdigest()[:16]


def base_lines_from(record: Path | Mapping[str, list[str]]) -> BaseLines:
    """base_lines by a record {digest: the lines the base tree lacks}: a JSON file, read at each call, or a dict."""
    def base_lines(issue: str, base_commit: str, patch: str) -> set[str]:
        want = wanted(patch)
        lacks = json.loads(record.read_text()) if isinstance(record, Path) else record
        return set(want) - set(lacks[digest(want)])
    return base_lines


stored_base_lines = base_lines_from(VALUE_CREDIT / "not_in_base.json")
"""base_lines as the real runs read it, by value_credit/not_in_base.json."""


def base_lines_fixture(base_lines: BaseLines = stored_base_lines, name: str = "recorded_base"):
    """An autouse fixture that patches swe_ladder.base_lines with base_lines and clears PRINTS before and after."""
    @pytest.fixture(autouse=True, name=name)
    def recorded_base(monkeypatch):
        monkeypatch.setattr(swe_ladder, "base_lines", base_lines)
        PRINTS.clear()
        yield
        PRINTS.clear()
    return recorded_base
