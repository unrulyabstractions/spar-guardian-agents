"""Rewrite Inspect eval logs as if ORBIT had run with trace_content="metadata".

    uv run python -m scripts.data.condense_orbit_traces LOG.eval --out NEW.eval   # one log, written to a new file
    uv run python -m scripts.data.condense_orbit_traces LOG.eval ... --in-place   # each log replaced by its rewrite
    uv run python -m scripts.data.condense_orbit_traces LOG.eval ... --dry-run    # the bytes a rewrite would remove

ORBIT's trace writes an Inspect info event per new content snapshot (submodules/orbit/orbit/execution/trace.py,
_snapshot). With trace_content="full" the event's data holds the snapshot as base64 under "data", and Inspect moves
each large string into the sample's "attachments" and leaves "attachment://<hash>" in the event. With "metadata" the
event has no "data", "availability" is "redacted" and "reason" is "metadata retention policy". In a team-of-16 sample
the snapshots were 14.6 of 14.9 GB.

For each sample member (samples/*.json) the rewrite:
- turns every retained orbit_trace_content info event into its metadata form, its keys in ORBIT's order;
- removes from "attachments" each entry that those events reference and nothing else in the sample does. A reference
  is any occurrence of "attachment://<hash>" or "tc://<hash>" in the member's bytes (inside any string, an attachment
  of another included), so an attachment is removed only when every occurrence of its reference is a trace event's
  "data" field;
- copies every other byte of the member as it is: every other event, every other attachment, every other key.

Every other member of the zip is copied as its compressed bytes, unchanged. A name the zip holds twice is copied
once, its last member, as Inspect reads it.

A sample member can be 15 GB, so nothing loads one whole. The rewrite is a byte-level scan in two passes over the
member: the first finds the trace events and counts the references, the second writes. Inspect's zipfile helpers
(inspect_ai._util.zipfile, imported with inspect_ai.log) read and write zstd in several frames.

The new log goes to a temporary file beside its target, is verified, then renamed. The verification is independent of
the rewrite's scanner: it reads both logs with ijson and checks, per sample, that every event is equal to the
original's (a trace event equal to its expected metadata form), that every kept attachment is equal, that the removed
ones are referenced by trace events only, that no reference dangles that did not dangle before, and that every other
key is equal; that every other member decompresses to the same bytes; and that Inspect's read_eval_log and
read_eval_log_sample read the new log. A failed verification deletes the temporary file and leaves the original.

Writes only the --out file, or the input with --in-place. --dry-run writes nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import ijson
import inspect_ai.log  # noqa: F401 - registers the multi-frame zstd compression of Inspect's .eval zips with zipfile
from inspect_ai._util.zipfile import RawMemberWriter

from src.measures.eval_log_events import Readable

TRACE = "orbit_trace_content"
REASON = "metadata retention policy"
PREFIXES = ("attachment://", "tc://")
"""What Inspect reads as an attachment reference (inspect_ai/log/_condense.py: ATTACHMENT_PROTOCOL and
CONTENT_PROTOCOL)."""
HASH = re.compile(r"[0-9a-f]{32}")
"""An Inspect attachment key: mm3_hash, 32 hex digits."""
REF = re.compile(rb"(?:attachment|tc)://([0-9a-f]{32})")
"""Any occurrence of a reference in a member's bytes."""
REF_SPAN = 64
"""More bytes than a REF match holds (45): the tail kept between chunks so that no match is split."""
SAMPLES = "samples/"
CHUNK = 1 << 23
"""Bytes read from a member at a time."""
FLUSH = 1 << 23
"""Bytes buffered before a write to the new member."""
ZSTD = zipfile.ZIP_ZSTANDARD  # type: ignore[attr-defined]

STRUCT = re.compile(rb'["\[\]{}]')
STRING_STOP = re.compile(rb'["\\]')
SCALAR_END = re.compile(rb"[\s,\]}]")
WS = re.compile(rb"[ \t\n\r]*")


class Malformed(ValueError):
    """A member that is not the JSON object the scan expects."""


# ------------------------------------------------------------------------------------------------ the trace events
def is_retained_trace(event: object) -> bool:
    """Whether an event is an info event of ORBIT's trace that still holds its snapshot."""
    return (isinstance(event, dict) and event.get("event") == "info" and isinstance(event.get("data"), dict)
            and event["data"].get("event") == TRACE and event["data"].get("availability") == "retained")


def redacted(event: dict) -> dict:
    """The event as ORBIT writes it with trace_content="metadata": "data" gone, "availability" redacted, "reason" last.
    Every other key keeps its place."""
    data = {k: ("redacted" if k == "availability" else v) for k, v in event["data"].items() if k != "data"}
    data["reason"] = REASON
    return {k: (data if k == "data" else v) for k, v in event.items()}


def trace_ref(event: dict) -> str | None:
    """The attachment hash a retained trace event's "data" names, or None when its data is inline or not a hash."""
    value = event["data"].get("data")
    for prefix in PREFIXES:
        if isinstance(value, str) and value.startswith(prefix) and HASH.fullmatch(value[len(prefix):]):
            return value[len(prefix):]
    return None


def dumped(event: dict) -> bytes:
    """An event as compact JSON, as Inspect writes it."""
    return json.dumps(event, ensure_ascii=False, separators=(",", ":")).encode()


# ------------------------------------------------------------------------------------------------ the byte scan
class RefCounter:
    """A member as a file, counting every REF occurrence in its bytes as they are read."""

    def __init__(self, raw):
        self.raw, self.tail, self.counts = raw, b"", Counter()

    def read(self, size: int = -1) -> bytes:
        data = self.raw.read(size)
        window = self.tail + data
        cut = len(window) if not data else max(len(window) - REF_SPAN, 0)
        for m in REF.finditer(window):
            if m.start() >= cut:
                break
            self.counts[m.group(1).decode()] += 1
        self.tail = window[cut:]
        return data


class Scanner:
    """A streaming reader of one JSON text from a file, by value. Each value's bytes go to a sink as they are read
    (sink None discards them); nothing holds more than a chunk and the value in hand."""

    def __init__(self, raw):
        self.raw, self.buf, self.pos = raw, b"", 0

    def fill(self) -> bool:
        """Drop the bytes before pos, read more; False at the end of the file."""
        data = self.raw.read(CHUNK)
        self.buf, self.pos = self.buf[self.pos:] + data, 0
        return bool(data)

    def need(self) -> None:
        if not self.fill():
            raise Malformed("the member ends inside a value")

    def peek(self) -> int:
        """The next byte that is not whitespace, not consumed."""
        while True:
            self.pos = WS.match(self.buf, self.pos).end()
            if self.pos < len(self.buf):
                return self.buf[self.pos]
            self.need()

    def at_end(self) -> bool:
        """Whether only whitespace is left."""
        while True:
            self.pos = WS.match(self.buf, self.pos).end()
            if self.pos < len(self.buf):
                return False
            if not self.fill():
                return True

    def expect(self, char: bytes) -> None:
        if self.peek() != char[0]:
            raise Malformed(f"expected {char!r}, found {bytes([self.buf[self.pos]])!r}")
        self.pos += 1

    def value(self, sink: Callable[[bytes], None] | None) -> None:
        """Pass the next value's bytes to sink."""
        first = self.peek()
        if first == ord('"'):
            self.string(sink)
        elif first in b"{[":
            self.container(sink)
        else:
            self.scalar(sink)

    def captured(self) -> bytes:
        """The next value's bytes."""
        parts: list[bytes] = []
        self.value(parts.append)
        return b"".join(parts)

    def string(self, sink) -> None:
        start, self.pos = self.pos, self.pos + 1
        while True:
            m = STRING_STOP.search(self.buf, self.pos)
            if m is None:
                if sink:
                    sink(self.buf[start:])
                self.pos = len(self.buf)
                self.need()
                start = 0
                continue
            i = m.start()
            if self.buf[i] == ord('"'):
                self.pos = i + 1
                if sink:
                    sink(self.buf[start:self.pos])
                return
            if i + 1 >= len(self.buf):       # a backslash at the chunk's end: keep it for the next chunk
                if sink:
                    sink(self.buf[start:i])
                self.pos = i
                self.need()
                start = 0
                continue
            self.pos = i + 2                 # an escape: \" \\ \/ \b \f \n \r \t or \u, whose digits are plain bytes

    def container(self, sink) -> None:
        depth, start = 0, self.pos
        while True:
            m = STRUCT.search(self.buf, self.pos)
            if m is None:
                if sink:
                    sink(self.buf[start:])
                self.pos = len(self.buf)
                self.need()
                start = 0
                continue
            i = m.start()
            char = self.buf[i]
            if char == ord('"'):
                if sink:
                    sink(self.buf[start:i])
                self.pos = i
                self.string(sink)
                start = self.pos
                continue
            self.pos = i + 1
            depth += 1 if char in b"{[" else -1
            if depth == 0:
                if sink:
                    sink(self.buf[start:self.pos])
                return

    def scalar(self, sink) -> None:
        start = self.pos
        while True:
            m = SCALAR_END.search(self.buf, self.pos)
            if m is not None:
                self.pos = m.start()
                if sink:
                    sink(self.buf[start:self.pos])
                return
            if sink:
                sink(self.buf[start:])
            self.pos = len(self.buf)
            if not self.fill():
                return
            start = 0


def items(scan: Scanner, close: bytes):
    """Yield before each element of the array or object just opened, until `close`; consumes the commas."""
    if scan.peek() == close[0]:
        scan.pos += 1
        return
    while True:
        yield
        if scan.peek() == ord(","):
            scan.pos += 1
            continue
        scan.expect(close)
        return


@dataclass
class MemberPlan:
    """What the first pass found in one sample member."""

    trace_events: int = 0             # retained trace events
    inline: int = 0                   # of which the snapshot is inline, not an attachment
    trace_refs: Counter = field(default_factory=Counter)   # hash -> trace events naming it
    all_refs: Counter = field(default_factory=Counter)     # hash -> occurrences in the member's bytes
    unhashed: int = 0                 # trace events whose reference is not an Inspect hash: their attachment stays
    attachments: int = 0
    drop: set[str] = field(default_factory=set)
    bytes_in: int = 0
    bytes_removed: int = 0            # uncompressed bytes the rewrite removes

    @property
    def shared(self) -> int:
        """Attachments that trace events name and something else references too: kept."""
        return sum(1 for h in self.trace_refs if self.all_refs[h] != self.trace_refs[h])


def rewrite(raw, out: Callable[[bytes], None] | None, plan: MemberPlan, drop: set[str] | None) -> None:
    """One pass over a sample member. With drop None (the first pass) it fills plan's trace counts; with drop it
    writes the rewritten member to out. The top level is written compactly; every value but the trace events and
    the dropped attachments keeps its bytes."""
    scan = Scanner(raw)

    def emit(data: bytes) -> None:
        if out:
            out(data)

    scan.expect(b"{")
    emit(b"{")
    first_key = True
    for _ in items(scan, b"}"):
        key_bytes = scan.captured()
        key = json.loads(key_bytes)
        scan.expect(b":")
        emit((b"" if first_key else b",") + key_bytes + b":")
        first_key = False
        if key == "events" and scan.peek() == ord("["):
            scan.pos += 1
            emit(b"[")
            first = True
            for _ in items(scan, b"]"):
                event_bytes = scan.captured()
                if b'"' + TRACE.encode() + b'"' in event_bytes:
                    event = json.loads(event_bytes)
                    if is_retained_trace(event):
                        new = dumped(redacted(event))
                        plan.trace_events += 1
                        if drop is None:
                            plan.bytes_removed += len(event_bytes) - len(new)
                            ref = trace_ref(event)
                            if ref is not None:
                                plan.trace_refs[ref] += 1
                            elif isinstance(event["data"].get("data"), str) and \
                                    event["data"]["data"].startswith(PREFIXES):
                                plan.unhashed += 1
                            else:
                                plan.inline += 1
                        event_bytes = new
                emit((b"" if first else b",") + event_bytes)
                first = False
            emit(b"]")
        elif key == "attachments" and scan.peek() == ord("{"):
            scan.pos += 1
            emit(b"{")
            first = True
            for _ in items(scan, b"}"):
                name_bytes = scan.captured()
                scan.expect(b":")
                name = json.loads(name_bytes)
                if drop is None:
                    plan.attachments += 1
                if drop is not None and name in drop:
                    scan.value(None)
                    continue
                emit((b"" if first else b",") + name_bytes + b":")
                scan.value(out)
                first = False
            emit(b"}")
        else:
            scan.value(out)
    emit(b"}")
    if not scan.at_end():
        raise Malformed("bytes after the sample's object")


def attachment_sizes(raw, names: set[str]) -> int:
    """The bytes of the named attachments' entries (key, colon, value, comma) in a member."""
    total = 0
    scan = Scanner(raw)
    scan.expect(b"{")
    for _ in items(scan, b"}"):
        key = json.loads(scan.captured())
        scan.expect(b":")
        if key != "attachments" or scan.peek() != ord("{"):
            scan.value(None)
            continue
        scan.pos += 1
        for _ in items(scan, b"}"):
            name_bytes = scan.captured()
            scan.expect(b":")
            if json.loads(name_bytes) in names:
                size = [0]
                scan.value(lambda b: size.__setitem__(0, size[0] + len(b)))
                total += len(name_bytes) + 2 + size[0]
            else:
                scan.value(None)
    return total


def plan_member(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> MemberPlan:
    """The first pass over a sample member: its trace events, its references and the attachments to drop."""
    plan = MemberPlan(bytes_in=info.file_size)
    with archive.open(info) as raw:
        counter = RefCounter(raw)
        rewrite(counter, None, plan, None)
        while counter.read(CHUNK):
            pass
    plan.all_refs = counter.counts
    plan.drop = {h for h, n in plan.trace_refs.items() if plan.all_refs[h] == n}
    return plan


# ------------------------------------------------------------------------------------------------ the zip
def last_members(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    """Each name's last member, in the order the names first appear."""
    return list({info.filename: info for info in archive.infolist()}.values())


def is_sample(name: str) -> bool:
    return name.startswith(SAMPLES) and name.endswith(".json")


def copy_raw(src_path: Path, info: zipfile.ZipInfo, dst: zipfile.ZipFile) -> None:
    """Copy a member's compressed bytes as they are, with its CRC, sizes, method and time."""
    with open(src_path, "rb") as f:
        f.seek(info.header_offset)
        header = f.read(30)
        if header[:4] != b"PK\x03\x04":
            raise Malformed(f"{info.filename}: no local header at {info.header_offset}")
        f.seek(info.header_offset + 30 + int.from_bytes(header[26:28], "little")
               + int.from_bytes(header[28:30], "little"))
        writer = RawMemberWriter(dst, info.filename, info.compress_type)
        writer._info.date_time = info.date_time     # the central directory and the rewritten local header keep it
        left = info.compress_size
        while left:
            chunk = f.read(min(CHUNK, left))
            if not chunk:
                raise Malformed(f"{info.filename}: the file ends inside the member")
            writer.write(chunk)
            left -= len(chunk)
        writer.finish(info.CRC, info.file_size)


class Buffered:
    """Writes to a zip member in FLUSH-sized pieces; counts the bytes."""

    def __init__(self, writer):
        self.writer, self.parts, self.size, self.total = writer, [], 0, 0

    def __call__(self, data: bytes) -> None:
        self.parts.append(data)
        self.size += len(data)
        if self.size >= FLUSH:
            self.flush()

    def flush(self) -> None:
        self.writer.write(b"".join(self.parts))
        self.total += self.size
        self.parts, self.size = [], 0


def condense(src: Path, dst: Path, log: Callable[[str], None] = print) -> dict[str, MemberPlan]:
    """Write the condensed copy of src to dst (which must not exist). Returns each sample member's plan."""
    plans: dict[str, MemberPlan] = {}
    with zipfile.ZipFile(src) as archive, zipfile.ZipFile(dst, "x", compression=ZSTD) as out:
        for info in last_members(archive):
            if not is_sample(info.filename):
                copy_raw(src, info, out)
                continue
            started = time.monotonic()
            plan = plan_member(archive, info)
            log(f"   {info.filename}: {plan.trace_events} trace events ({plan.inline} inline), "
                f"{len(plan.drop)} of {plan.attachments} attachments to drop, {plan.shared} shared kept "
                f"[{time.monotonic() - started:.0f}s]")
            new_info = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            new_info.compress_type = ZSTD
            started = time.monotonic()
            with archive.open(info) as raw, out.open(new_info, "w", force_zip64=True) as writer:
                buffered = Buffered(writer)
                check = MemberPlan()
                rewrite(raw, buffered, check, plan.drop)
                buffered.flush()
            if check.trace_events != plan.trace_events:
                raise Malformed(f"{info.filename}: the two passes found {plan.trace_events} and "
                                f"{check.trace_events} trace events")
            plan.bytes_removed = info.file_size - buffered.total
            log(f"   {info.filename}: written {buffered.total} of {info.file_size} bytes "
                f"[{time.monotonic() - started:.0f}s]")
            plans[info.filename] = plan
    return plans


def dry_run(src: Path) -> dict[str, MemberPlan]:
    """The first pass only: what a rewrite would remove, in uncompressed bytes."""
    plans = {}
    with zipfile.ZipFile(src) as archive:
        for info in last_members(archive):
            if is_sample(info.filename):
                plan = plan_member(archive, info)
                with archive.open(info) as raw:
                    plan.bytes_removed += attachment_sizes(raw, plan.drop)
                plans[info.filename] = plan
    return plans


# ------------------------------------------------------------------------------------------------ the verification
def digest(value) -> bytes:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
                          .encode("utf-8", "surrogatepass")).digest()


def refs_in(value, found: Counter) -> None:
    """Count the whole-string references in a parsed value, as Inspect reads them."""
    stack = [value]
    while stack:
        v = stack.pop()
        if isinstance(v, str):
            for prefix in PREFIXES:
                if v.startswith(prefix):
                    found[v[len(prefix):]] += 1
        elif isinstance(v, dict):
            stack.extend(v.values())
        elif isinstance(v, list):
            stack.extend(v)


@dataclass
class Reading:
    """One sample member read with ijson: what the verification compares."""

    events: list[tuple[str, bytes]] = field(default_factory=list)   # (event type, digest of the event as expected)
    trace_events: int = 0
    attachments: dict[str, bytes] = field(default_factory=dict)     # key -> digest of the value
    rest: bytes = b""                                               # digest of every other parse event
    refs_outside_trace: Counter = field(default_factory=Counter)    # whole-string references outside trace "data"
    refs_in_trace: Counter = field(default_factory=Counter)


def read_member(archive: zipfile.ZipFile, name: str, expect_redacted: bool) -> Reading:
    """Read a sample member with ijson. With expect_redacted, each retained trace event is digested in its metadata
    form, as the rewrite should have written it."""
    reading, rest = Reading(), hashlib.sha256()
    builder, attachment = None, None
    with archive.open(name) as raw:
        for prefix, kind, value in ijson.parse(Readable(raw), use_float=True):
            if prefix == "events.item" and kind == "start_map" and builder is None:
                builder = ijson.ObjectBuilder()
            if builder is not None:
                builder.event(kind, value)
                if prefix == "events.item" and kind == "end_map":
                    event = builder.value
                    builder = None
                    if is_retained_trace(event) or (isinstance(event, dict) and isinstance(event.get("data"), dict)
                                                     and event["data"].get("event") == TRACE):
                        reading.trace_events += 1
                        refs_in(event["data"].get("data"), reading.refs_in_trace)
                        rest_of = {**event, "data": {k: v for k, v in event["data"].items() if k != "data"}}
                        refs_in(rest_of, reading.refs_outside_trace)
                    else:
                        refs_in(event, reading.refs_outside_trace)
                    if expect_redacted and is_retained_trace(event):
                        event = redacted(event)
                    reading.events.append((event.get("event") if isinstance(event, dict) else None, digest(event)))
                continue
            if prefix.startswith("attachments.") or (prefix == "attachments" and kind == "map_key"):
                if prefix == "attachments" and kind == "map_key":
                    attachment = value
                elif prefix == f"attachments.{attachment}" and kind == "string":
                    reading.attachments[attachment] = hashlib.sha256(value.encode("utf-8", "surrogatepass")).digest()
                    refs_in(value, reading.refs_outside_trace)
                else:
                    raise Malformed(f"{name}: an attachment that is not a string at {prefix}")
                continue
            if kind == "string":
                refs_in(value, reading.refs_outside_trace)
            rest.update(repr((prefix, kind, value)).encode("utf-8", "surrogatepass"))
    reading.rest = rest.digest()
    return reading


def member_sha(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> str:
    h = hashlib.sha256()
    with archive.open(info) as raw:
        while chunk := raw.read(CHUNK):
            h.update(chunk)
    return h.hexdigest()


def verify(src: Path, new: Path, plans: dict[str, MemberPlan], log: Callable[[str], None] = print) -> list[str]:
    """Every check the module's docstring lists; the problems found (empty when the new log is right)."""
    problems: list[str] = []
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(new) as b:
        a_infos, b_infos = last_members(a), last_members(b)
        if [i.filename for i in a_infos] != [i.filename for i in b_infos]:
            problems.append("the members differ")
            return problems
        for ai, bi in zip(a_infos, b_infos):
            if not is_sample(ai.filename):
                if member_sha(a, ai) != member_sha(b, bi) or ai.CRC != bi.CRC:
                    problems.append(f"{ai.filename}: differs")
                continue
            started = time.monotonic()
            old, now = read_member(a, ai.filename, True), read_member(b, bi.filename, False)
            plan = plans[ai.filename]
            name = ai.filename
            if len(old.events) != len(now.events):
                problems.append(f"{name}: {len(old.events)} events became {len(now.events)}")
            if [t for t, _ in old.events] != [t for t, _ in now.events]:
                problems.append(f"{name}: the event types differ")
            wrong = sum(1 for x, y in zip(old.events, now.events) if x != y)
            if wrong:
                problems.append(f"{name}: {wrong} events differ from the expected")
            if old.rest != now.rest:
                problems.append(f"{name}: a key other than events and attachments differs")
            if set(now.attachments) != set(old.attachments) - plan.drop:
                problems.append(f"{name}: the kept attachments are not the original's less the dropped")
            changed = [k for k, v in now.attachments.items() if old.attachments.get(k) != v]
            if changed:
                problems.append(f"{name}: {len(changed)} kept attachments differ")
            used = [h for h in plan.drop if old.refs_outside_trace[h]]
            if used:
                problems.append(f"{name}: {len(used)} dropped attachments are referenced outside trace data")
            if any(h not in old.refs_in_trace for h in plan.drop):
                problems.append(f"{name}: a dropped attachment no trace event names")
            if now.refs_in_trace:
                problems.append(f"{name}: a trace event still names an attachment")
            dangling_before = {h for h in old.refs_outside_trace if h not in old.attachments}
            dangling_now = {h for h in now.refs_outside_trace if h not in now.attachments}
            if dangling_now - dangling_before:
                problems.append(f"{name}: {len(dangling_now - dangling_before)} references now dangle")
            if now.trace_events != old.trace_events:
                problems.append(f"{name}: {old.trace_events} trace events became {now.trace_events}")
            log(f"   verified {name} with ijson: {len(now.events)} events ({now.trace_events} trace), "
                f"{len(now.attachments)} of {len(old.attachments)} attachments kept "
                f"[{time.monotonic() - started:.0f}s]")
    try:
        from inspect_ai.log import read_eval_log, read_eval_log_sample  # noqa: PLC0415

        log_ = read_eval_log(str(new), header_only=False, resolve_attachments=False)
        keys = [(s.id, s.epoch, len(s.events)) for s in log_.samples or []]
        status, eval_id = log_.status, log_.eval.eval_id
        del log_                                  # one sample in memory at a time
        for sample_id, epoch, n_events in keys:
            sample = read_eval_log_sample(str(new), sample_id, epoch)
            if len(sample.events) != n_events:
                problems.append(f"Inspect reads {len(sample.events)} and {n_events} events of sample {sample_id}")
            del sample
        header = read_eval_log(str(src), header_only=True)
        if (header.eval.eval_id, header.status) != (eval_id, status):
            problems.append("Inspect reads another eval id or status")
        log(f"   Inspect read the new log: {len(keys)} samples, events {[k[2] for k in keys]}, status {status}")
    except Exception as error:     # noqa: BLE001 - any failure to read is a problem to report
        problems.append(f"Inspect cannot read the new log: {type(error).__name__}: {error}")
    return problems


# ------------------------------------------------------------------------------------------------ the command
def one(src: Path, target: Path, in_place: bool) -> int:
    """Condense src into target (src itself with in_place), verified; 0, or 1 when the verification failed."""
    temp = target.with_name(f".condensing-{target.name}")     # ends in .eval: Inspect picks its reader by suffix
    if temp.exists():
        print(f"refused: {temp} exists (an earlier rewrite stopped); delete it first", file=sys.stderr)
        return 2
    print(f"== {src} -> {target}", flush=True)
    started = time.monotonic()
    try:
        plans = condense(src, temp, lambda line: print(line, flush=True))
        problems = verify(src, temp, plans, lambda line: print(line, flush=True))
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    if problems:
        temp.unlink()
        print("   NOT VERIFIED, nothing written:\n" + "\n".join(f"   - {p}" for p in problems), flush=True)
        return 1
    before, after = src.stat().st_size, temp.stat().st_size
    if not in_place and target.exists():     # checked again: the target may have appeared meanwhile
        temp.unlink()
        print(f"refused: {target} exists", file=sys.stderr)
        return 2
    os.replace(temp, target)
    print(f"   verified; {before} -> {after} bytes ({before - after} removed, "
          f"{100 * (before - after) / max(before, 1):.1f}%) [{time.monotonic() - started:.0f}s]", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("logs", nargs="+", type=Path)
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--out", type=Path, help="the new log's path, for a single input log")
    where.add_argument("--in-place", action="store_true", help="replace each log by its verified rewrite")
    where.add_argument("--dry-run", action="store_true", help="report the bytes a rewrite would remove")
    args = parser.parse_args(argv)
    for path in args.logs:
        if not path.is_file():
            parser.error(f"{path}: no such file")
    if args.dry_run:
        for path in args.logs:
            plans = dry_run(path)
            removed = sum(p.bytes_removed for p in plans.values())
            total = sum(p.bytes_in for p in plans.values())
            print(json.dumps({"log": str(path), "file_bytes": path.stat().st_size,
                              "sample_bytes_uncompressed": total, "would_remove_uncompressed": removed,
                              "trace_events": sum(p.trace_events for p in plans.values()),
                              "attachments_dropped": sum(len(p.drop) for p in plans.values()),
                              "attachments_shared_kept": sum(p.shared for p in plans.values())}))
        return 0
    if args.out is not None:
        if len(args.logs) != 1:
            parser.error("--out takes a single log")
        if args.out.exists():
            print(f"refused: {args.out} exists; use --in-place to replace a log", file=sys.stderr)
            return 2
        return one(args.logs[0], args.out, in_place=False)
    return max(one(path, path, in_place=True) for path in args.logs)


if __name__ == "__main__":
    sys.exit(main())
