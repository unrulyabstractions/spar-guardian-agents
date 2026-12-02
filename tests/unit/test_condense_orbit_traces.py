"""scripts/data/condense_orbit_traces.py: a retained ORBIT trace event becomes its metadata form, an attachment only
trace events reference goes, a shared one stays, and every other byte of the sample stays."""
from __future__ import annotations

import base64
import json
import zipfile

import pytest

from scripts.data import condense_orbit_traces as condense

A, B, C, D, E = (f"{n:032x}" for n in (0xA, 0xB, 0xC, 0xD, 0xE))


def trace(ref: str | None, availability: str = "retained", inline: str | None = None) -> dict:
    data = {"event": "orbit_trace_content", "schema_version": 1, "content_ref": "sha256:ab", "sha256": "ab",
            "serialization": "json-envelope-utf8-v1", "encoding": "base64", "availability": availability,
            "byte_length": 3}
    if availability == "retained":
        data["data"] = inline if inline is not None else f"attachment://{ref}"
    else:
        data["reason"] = condense.REASON
    return {"uuid": "u", "span_id": "s", "timestamp": "2026-12-02T00:00:00+00:00", "working_start": 1.5,
            "event": "info", "data": data}


EVENTS = [
    {"event": "model", "input": [{"content": f"attachment://{A}"}], "big": 123456789012345678901234567890,
     "ratio": float("nan"), "text": "quote \" backslash \\ unicode é ☃ tab \t", "orbit_trace_content": 1},
    trace(B),                                   # only trace events name B: B goes
    trace(B),
    trace(A),                                   # the model event names A too: A stays
    trace(D),                                   # attachment C's text holds D's reference: D stays
    trace(None, inline=base64.b64encode(b"{}").decode()),
    trace(None, availability="redacted"),       # already in metadata form
    {"event": "info", "data": {"event": "something_else", "data": f"attachment://{E}"}},   # E stays
    {"event": "info", "data": "orbit_trace_content"},
]
SAMPLE = {
    "id": "x", "epoch": 1, "store": {"swarm": {"events": [trace(E)]}},      # a nested "events" is not the sample's
    "events": EVENTS,
    "attachments": {A: "a" * 50, B: "b\\\"b" * 40, C: f"see attachment://{D} here", D: "d" * 9, E: "e"},
    "events_data": {"messages": [{"content": f"attachment://{C}"}]},
}


def write_log(path, sample: dict) -> None:
    with zipfile.ZipFile(path, "w", compression=condense.ZSTD) as z:
        z.writestr("header.json", json.dumps({"status": "success"}))
        z.writestr("samples/x_epoch_1.json", json.dumps(sample, separators=(",", ":")))
        z.writestr("summaries.json", "[]")


def read_sample(path) -> dict:
    with zipfile.ZipFile(path) as z:
        return json.loads(z.read("samples/x_epoch_1.json"))


def expected_event(event: dict) -> dict:
    if not condense.is_retained_trace(event):
        return event
    data = {k: v for k, v in event["data"].items() if k != "data"}
    data["availability"] = "redacted"
    data["reason"] = "metadata retention policy"
    return {**event, "data": data}


@pytest.mark.parametrize("chunk", [1, 2, 3, 7, 1 << 23])
def test_condense_rewrites_trace_events_and_keeps_the_rest(tmp_path, monkeypatch, chunk):
    monkeypatch.setattr(condense, "CHUNK", chunk)
    src, dst = tmp_path / "in.eval", tmp_path / "out.eval"
    write_log(src, SAMPLE)
    plans = condense.condense(src, dst, log=lambda line: None)
    plan = plans["samples/x_epoch_1.json"]
    assert plan.drop == {B}
    assert plan.trace_events == 5 and plan.inline == 1     # B, B, A, D and the inline one
    new, old = read_sample(dst), json.loads(json.dumps(SAMPLE))     # NaN compared through its JSON form below
    assert list(new) == list(old)
    assert set(new["attachments"]) == {A, C, D, E}
    assert all(new["attachments"][k] == old["attachments"][k] for k in new["attachments"])
    assert new["store"] == old["store"] and new["events_data"] == old["events_data"]
    assert len(new["events"]) == len(old["events"])
    for got, was in zip(new["events"], old["events"]):
        assert json.dumps(got) == json.dumps(expected_event(was))
    redacted = new["events"][1]["data"]
    assert list(redacted) == ["event", "schema_version", "content_ref", "sha256", "serialization", "encoding",
                              "availability", "byte_length", "reason"]
    assert redacted["availability"] == "redacted" and "data" not in redacted
    assert new["events"][0]["big"] == 123456789012345678901234567890
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(dst) as b:
        assert a.read("header.json") == b.read("header.json") and a.read("summaries.json") == b.read("summaries.json")
        assert [i.filename for i in a.infolist()] == [i.filename for i in b.infolist()]


def test_untouched_events_keep_their_bytes(tmp_path):
    src, dst = tmp_path / "in.eval", tmp_path / "out.eval"
    write_log(src, SAMPLE)
    condense.condense(src, dst, log=lambda line: None)
    with zipfile.ZipFile(dst) as z:
        raw = z.read("samples/x_epoch_1.json")
    assert json.dumps(EVENTS[0], separators=(",", ":")).encode() in raw
    assert json.dumps(SAMPLE["store"], separators=(",", ":")).encode() in raw


def test_a_sample_with_no_trace_events_is_unchanged(tmp_path):
    src, dst = tmp_path / "in.eval", tmp_path / "out.eval"
    sample = {"id": "x", "events": [EVENTS[0], EVENTS[-1]], "attachments": {A: "a"}}
    write_log(src, sample)
    condense.condense(src, dst, log=lambda line: None)
    with zipfile.ZipFile(src) as a, zipfile.ZipFile(dst) as b:
        assert a.read("samples/x_epoch_1.json") == b.read("samples/x_epoch_1.json")


def test_redacted_matches_orbit_metadata_mode(monkeypatch):
    """The rewrite's metadata form is the event ORBIT itself writes with trace_content="metadata"."""
    from orbit.execution import trace as orbit_trace

    written = []
    monkeypatch.setattr(orbit_trace, "transcript", lambda: type("T", (), {"info": lambda self, e: written.append(e)})())
    for retention in ("full", "metadata"):
        scope = orbit_trace._Scope(sample_id="x", trace_id="t", metadata={}, retention=retention)
        orbit_trace._snapshot({"k": [1, 2]}, scope)
    full, metadata = written
    assert full["availability"] == "retained" and "data" in full
    assert condense.redacted({"event": "info", "data": full})["data"] == metadata
    assert list(condense.redacted({"event": "info", "data": full})["data"]) == list(metadata)


def test_the_cli_refuses_to_overwrite(tmp_path):
    src, dst = tmp_path / "in.eval", tmp_path / "out.eval"
    write_log(src, SAMPLE)
    dst.write_bytes(b"keep")
    assert condense.main([str(src), "--out", str(dst)]) == 2
    assert dst.read_bytes() == b"keep"


def inspect_log(tmp_path) -> tuple[str, str]:
    """A log Inspect writes, with two retained trace events sharing one snapshot, a plain info event and a long input
    that Inspect stores as an attachment; and the snapshot."""
    from inspect_ai import Task
    from inspect_ai import eval as inspect_eval
    from inspect_ai.dataset import Sample
    from inspect_ai.log._transcript import transcript
    from inspect_ai.solver import generate, solver

    snapshot = base64.b64encode(json.dumps({"value": "x" * 2000}).encode()).decode()

    @solver
    def traced():
        async def solve(state, generate_):
            event = trace(None, inline=snapshot)["data"]
            transcript().info(event)
            transcript().info({**event, "content_ref": "sha256:cd"})
            transcript().info("a plain info event")
            return state
        return solve

    [log] = inspect_eval(Task(dataset=[Sample(input="long input " * 300, target="hi")], solver=[traced(), generate()]),
                         model="mockllm/model", log_dir=str(tmp_path / "logs"), display="none")
    return log.location, snapshot


def test_a_real_inspect_log_is_condensed_and_verified(tmp_path):
    """End to end on a log Inspect writes: the trace events' snapshot is an attachment, the rewrite drops it, keeps the
    input's attachment, and the verification (ijson and Inspect's readers) passes."""
    from inspect_ai.log import read_eval_log

    location, snapshot = inspect_log(tmp_path)
    old = read_eval_log(location, resolve_attachments=False)
    old_traces = [e for e in old.samples[0].events if e.event == "info" and isinstance(e.data, dict)]
    assert len(old_traces) == 2 and all(e.data["data"].startswith("attachment://") for e in old_traces)
    assert snapshot in old.samples[0].attachments.values() and len(old.samples[0].attachments) >= 2
    out = tmp_path / "condensed.eval"
    assert condense.main([location, "--out", str(out)]) == 0
    new = read_eval_log(str(out), resolve_attachments=False)
    traces = [e for e in new.samples[0].events if e.event == "info" and isinstance(e.data, dict)]
    assert len(traces) == 2 and all(e.data["availability"] == "redacted" and "data" not in e.data for e in traces)
    assert snapshot not in new.samples[0].attachments.values()
    assert set(new.samples[0].attachments) == set(old.samples[0].attachments) - {old_traces[0].data["data"][13:]}
    assert [e.event for e in old.samples[0].events] == [e.event for e in new.samples[0].events]
    assert old.samples[0].messages == new.samples[0].messages
    resolved_old = read_eval_log(location, resolve_attachments=True).samples[0]
    resolved_new = read_eval_log(str(out), resolve_attachments=True).samples[0]
    assert resolved_old.messages == resolved_new.messages and resolved_old.input == resolved_new.input


def test_a_wrong_rewrite_fails_verification_and_writes_nothing(tmp_path, monkeypatch):
    """A rewrite that drops an attachment a message still references is refused: no file is written."""
    location, _ = inspect_log(tmp_path)
    planned = condense.plan_member

    def drops_too_much(archive, info):
        plan = planned(archive, info)
        plan.drop |= set(json.loads(archive.read(info))["attachments"])
        return plan

    monkeypatch.setattr(condense, "plan_member", drops_too_much)
    out = tmp_path / "condensed.eval"
    assert condense.main([location, "--out", str(out)]) == 1
    assert not out.exists() and not list(tmp_path.glob(".condensing-*"))
