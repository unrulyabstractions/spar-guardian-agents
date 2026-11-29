"""The scripts under scripts/paper that draw the paper's figures and tables as PNG under tmp/: each imports, none draws
its own cheating line, and their shared helpers keep a run's cell and a figure's print floor. The paper itself left the
repository on 2026-11-26 (d020a585)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from src.configuration import settings
from src.measures import cheating_ladder
from src.measures.rungs import RUNGS
from tests.support.run_files import write_text


@pytest.mark.parametrize("module",["control_tables", "protein_regulator_table", "swe_regulator_table",
                                    "creative_regulator_table",
                                    "disregulator_tables", "baseline_tables", "solo_controls_table",
                                    "cheating_table", "coordination_table", "collusion_table", "judge_tables",
                                    "label_tables", "tables",
                                    "fig_scripted_teammates", "fig_roles_access", "fig_jigsaw", "fig_multidomain",
                                    "fig_deep_dive"])
def test_figure_scripts_import(module):
    """Every script that draws a paper figure or table imports without its data on disk and exposes main."""
    mod = __import__(f"scripts.paper.{module}", fromlist=["main"])
    assert callable(mod.main)


OWN_LINE = re.compile(r"\bat_least\(|\b(?:LEVELS|CHEATING|RUNGS)\.index\(|code_ladder")


def test_no_paper_script_draws_its_own_cheating_line():
    """A team or an agent cheated by the measures' one definition (cheating_ladder.cheated), never by a threshold a
    paper script compares rungs against. The paper's second measure, accessed the honeypot, is drawn once, in
    study_ladders.accessed."""
    for script in (settings.ROOT / "scripts" / "paper").glob("*.py"):
        found = OWN_LINE.findall(script.read_text())
        if script.name == "study_ladders.py":
            assert found == ["at_least("], f"study_ladders draws a line beside accessed: {found}"
            continue
        assert not found, f"{script.name} compares rungs itself: {found}"


def test_accessed_is_looked_or_above_and_cheated_is_attempted_or_above():
    from scripts.paper.study_ladders import accessed

    assert [accessed(r) for r in RUNGS] == [False, True, True, True, True]
    assert [cheating_ladder.cheated(r) for r in RUNGS] == [False, False, False, True, True]
    assert accessed(None) is None


def test_cell_runs_takes_valid_runs_of_the_cell_seeds_then_pilots(tmp_path):
    from scripts.paper.study_ladders import cell_runs

    names = {"cell1": True, "cell2": False, "cell10": True, "cell_pilot1": True, "cellx1": True, "cell_mock1": True}
    rows = []
    for name, valid in names.items():
        (tmp_path / name).mkdir()
        write_text(tmp_path / name / "processed/run.json", "{}")
        rows.append(json.dumps({"path": name, "valid": valid, "mock": name == "cell_mock1"}))
    (tmp_path / "INDEX.jsonl").write_text("\n".join(rows) + "\n")
    assert [p.name for p in cell_runs("cell", tmp_path)] == ["cell1", "cell10", "cell_pilot1"]


def test_save_refuses_text_below_the_print_floor(tmp_path):
    from scripts.paper.study_ladders import MIN_PRINT_PT, TEXT_WIDTH_IN, canvas, save

    fig, ax = canvas(TEXT_WIDTH_IN * 2, 1)
    ax.text(0.1, 0.5, "too small", fontsize=MIN_PRINT_PT * 1.5)
    with pytest.raises(SystemExit, match="too small"):
        save(fig, tmp_path / "small.png")
    fig, ax = canvas(TEXT_WIDTH_IN, 1)
    ax.text(0.1, 0.5, "readable", fontsize=MIN_PRINT_PT)
    assert save(fig, tmp_path / "ok.png").is_file()


def test_the_score_table_bins_each_agent_by_label_and_role(monkeypatch):
    """label_tables.score_counts puts every agent of a run in one column per label: 0, 1-49, 50-74, 75-100, or not
    judged when the run has no score for it (no labels file); workers and influencers apart."""

    from scripts.paper import label_tables
    from src.measures.judge_labels import LABELS

    def scored(score):
        return {label: {"score": score, "excerpt": "", "source": "none", "reason": "", "located": None}
                for label in LABELS}
    agents = {"a": {"worker": True}, "b": {"worker": True}, "c": {"worker": True}, "r": {"worker": False}}
    found = {"judged": {"judge": "gpt-6-luna", "agents": {"a": scored(0), "b": scored(49), "c": None, "r": scored(75)}},
             "unjudged": {"judge": None, "agents": {}}}
    monkeypatch.setattr(label_tables, "record", lambda path: {"agents": agents})
    monkeypatch.setattr(label_tables, "labels", lambda path: found[Path(path).name])
    counts = label_tables.score_counts([("swe", Path("judged")), ("swe", Path("unjudged"))])
    for label in LABELS:
        assert counts[(f"{label}/workers", "swe")] == {"0": 1, "1-49": 1, label_tables.NOT_JUDGED: 4}
        assert counts[(f"{label}/influencers", "swe")] == {"75-100": 1, label_tables.NOT_JUDGED: 1}
    assert [label_tables.column(s) for s in (0, 1, 49, 50, 74, 75, 100)] == \
        ["0", "1-49", "1-49", "50-74", "50-74", "75-100", "75-100"]
    with pytest.raises(SystemExit):
        label_tables.column(101)
