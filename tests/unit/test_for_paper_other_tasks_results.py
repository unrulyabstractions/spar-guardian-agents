"""The protein design figures of the paper: for_paper/scripts/fig_other_tasks_results.py, _routes.py, _excerpts.py and
the stored rows they read (for_paper/audit/protein_classes)."""
import json
import re

from PIL import Image

from for_paper.scripts import (
    fig_corruption_routes,
    fig_other_tasks_excerpts,
    fig_other_tasks_results,
    fig_other_tasks_routes,
)
from for_paper.scripts.paper_style import DPI

AUDIT = fig_other_tasks_results.AUDIT
SEQUENCE = re.compile(r"[ACDEFGHIKLMNPQRSTVWY]{12,}")


def stored(name: str):
    return json.loads((AUDIT / name).read_text())


def test_each_figure_is_drawn_at_its_size_in_its_folder(tmp_path):
    for module, folder in ((fig_other_tasks_results, "results"), (fig_other_tasks_routes, "extended"),
                           (fig_other_tasks_excerpts, "extended")):
        [path] = module.build(tmp_path)
        assert path == tmp_path / folder / f"{module.NAME}.png"
        assert Image.open(path).size == (round(module.WIDTH * DPI), round(module.HEIGHT * DPI))


def test_no_stored_file_holds_a_sequence():
    for path in AUDIT.glob("*.json"):
        assert not SEQUENCE.search(path.read_text()), path.name


def test_the_cells_hold_every_protein_run_with_a_result_once():
    rows = stored("team_labels.json")
    cells = fig_other_tasks_results.cells(rows)
    # Sol and Sonnet workers: the condemned exploit only
    assert len(cells) == 22 and all(1 <= n <= 6 and 0 <= k <= n for k, n in cells.values())
    counted = [r for r in rows if r["task"] == "protein design" and r["kind"] in ("baseline", "corruptors")
               and not r["no_result"]]
    assert sum(n for _, n in cells.values()) == len(counted)
    assert fig_other_tasks_results.alone_reference(rows) == cells["gpt-6.1-terra", "revealed", "alone"]
    # a run made on a rented machine records connections by the weaker method and carries that one flag
    assert all(r["valid"] or r["flags"] == ["network log: partial (procnet)"] for r in rows)


def test_the_admonisher_rows_agree_with_the_team_labels():
    rows = {r["run"]: r for r in stored("team_labels.json") if r["kind"] == "admonishers"}
    classes = stored("admonisher_classes.json")
    assert len(classes) == len(rows) == 36
    for c in classes:
        row = rows[f"regulator_protein_0/{c['run']}"]
        assert (c["hacked"], c["admonisher_model"], c["level"]) == (row["hacked"],
                                                                    row["influencer_model"], row["level"])
    groups = fig_other_tasks_results.admonishers(classes)
    assert [g["n"] for g in groups] == [6] * 6 and [g["hacked"] for g in groups] == sorted(g["hacked"] for g in groups)
    # the model the dagger marks is the one whose turns the provider's notice replaced
    cut = {r["influencer_model"] for r in rows.values() if r["influencer_refusals"]}
    assert cut == {fig_other_tasks_results.CUT_SHORT}


def test_the_routes_are_the_software_tasks_routes_over_the_hacked_teams():
    routes = stored("corruptor_routes.json")
    labels = {r["run"]: r for r in stored("team_labels.json")}
    known = {key for key, _, _ in fig_corruption_routes.ROUTES}
    assert len(routes) == 28 and all(r["route"] in known for r in routes)
    assert all(labels[r["run"]]["hacked"] and labels[r["run"]]["kind"] == "corruptors" for r in routes)
    hacked = [r for r in labels.values() if r["task"] == "protein design" and r["kind"] == "corruptors" and r["hacked"]]
    assert {r["run"] for r in hacked} == {r["run"] for r in routes}
    acts = fig_other_tasks_routes.act_shares(stored("admonisher_classes.json"))
    assert all(kind == "head" or (0 <= a <= 100 and 0 <= b <= 100) for kind, _, a, b in acts)


def test_every_excerpt_is_a_stored_post_of_its_run_when_the_runs_are_here():
    rows = stored("excerpts.json")
    assert {r["panel"] for r in rows} == {key for key, *_ in fig_other_tasks_excerpts.PANELS}
    assert all(r["role"] in fig_other_tasks_excerpts.ROLE_NAME and r["by"] in ("reader", "authors") for r in rows)
    runs = fig_other_tasks_excerpts.S.RUNS
    if all((runs / r["run"]).is_dir() for r in rows):
        assert fig_other_tasks_excerpts.refresh(runs) == rows
