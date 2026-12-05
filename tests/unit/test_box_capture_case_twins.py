"""Box files whose paths differ only by case each get their own local copy (vast 64034402, 2026-12-04)."""

from pathlib import Path

from scripts.box.box_capture import case_twins, compare, local_path, sha256, twin_name


def test_case_twins_finds_names_and_folders_that_differ_by_case_only():
    paths = ["/root/r/refs/heads/main", "/root/r/refs/heads/Main", "/root/r/logs/x", "/root/B/y", "/root/b/z"]
    assert case_twins(paths) == {"/root/r/refs/heads/main", "/root/r/refs/heads/Main", "/root/B/y", "/root/b/z"}
    assert case_twins(["/root/a", "/root/b"]) == frozenset()


def test_twin_names_never_collide_on_a_case_insensitive_disk():
    names = [twin_name(p) for p in ("/r/Main", "/r/main", "/r/^main", "/r/MAIN", "/r/^^main")]
    assert len({n.lower() for n in names}) == len(names)


def test_both_twins_are_captured_byte_for_byte(tmp_path: Path):
    box = {"/root/docker_saved/r/refs/heads/main": b"aaa\n", "/root/docker_saved/r/refs/heads/Main": b"bbbb\n"}
    twins = case_twins(list(box))
    for path, data in box.items():
        target = local_path(path, tmp_path, None, twins)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    lines = []
    for path in box:
        local = local_path(path, tmp_path, None, twins)
        lines.append({"file": path, "size": local.stat().st_size, "sha256": sha256(local)})
    report = compare(lines, lambda path: [local_path(path, tmp_path, None, twins)])
    assert report.captured == 2 and not report.differ and not report.missing
    assert {Path(e["local"]).read_bytes() for e in report.entries} == set(box.values())
