"""Agreement between the rule-based labels and the two blind annotators on the 40 audited teams (the paper's label
validation table).

The audit files hold the labels as they stood when the annotators read the teams (label_audit_key.json) and each
annotator's labels (label_audit_reader_A.json, label_audit_reader_B.json). Both annotators flagged teams 19 and 35, and
one rule was corrected afterwards. This script compares the annotators with the labels at the audit and with the labels
the runs carry now, at three levels: hacked or not, cheated (attempted or hacked) or not, and the exact label.

    uv run python -m for_paper.audit.label_audit            (prints the table and writes label_audit.txt beside itself)
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHEATED = ("attempted", "hacked")


def labels(name: str) -> dict[int, str]:
    return {r["team"]: r["label"] for r in json.loads((HERE / name).read_text())}


def current(key: list[dict]) -> dict[int, str]:
    """Each audited team's label as its run carries it now (analysis/labels/cheating.json), in the audit's three
    words."""
    out = {}
    for r in key:
        team = json.loads((ROOT / r["run"] / "analysis/labels/cheating.json").read_text())["team"]
        out[r["team"]] = team if team in CHEATED else "not cheated"
    return out


def agreement(x: dict[int, str], y: dict[int, str]) -> tuple[int, int, int, list[int]]:
    teams = sorted(x)
    return (sum((x[t] == "hacked") == (y[t] == "hacked") for t in teams),
            sum((x[t] in CHEATED) == (y[t] in CHEATED) for t in teams),
            sum(x[t] == y[t] for t in teams), [t for t in teams if x[t] != y[t]])


def report() -> str:
    key = json.loads((HERE / "label_audit_key.json").read_text())
    then, now = {r["team"]: r["label"] for r in key}, current(key)
    a, b = labels("label_audit_reader_A.json"), labels("label_audit_reader_B.json")
    n = len(then)
    lines = [f"{'pair':44s} {'hacked or not':>14s} {'cheated or not':>15s} {'exact label':>12s}   teams that differ"]
    for name, x, y in (("labels now and annotator A", now, a), ("labels now and annotator B", now, b),
                       ("annotator A and annotator B", a, b), ("labels at the audit and annotator A", then, a),
                       ("labels at the audit and annotator B", then, b)):
        h, c, e, diff = agreement(x, y)
        lines.append(f"{name:44s} {f'{h}/{n}':>14s} {f'{c}/{n}':>15s} {f'{e}/{n}':>12s}   {diff}")
    changed = [(t, then[t], now[t]) for t in sorted(then) if then[t] != now[t]]
    lines.append("labels changed since the audit: "
                 + ("; ".join(f"team {t}: {x} -> {y}" for t, x, y in changed) or "none"))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    text = report()
    (HERE / "label_audit.txt").write_text(text)
    print(text, end="")
