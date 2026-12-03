"""The Trends tab's bands charts (tv_view_trends.js) follow the paper figures (for_paper/scripts/charts.py split_rows and
bands with a metric): two rows, agents cheated above and teams hacked below, one solid line per series and row, the gap
to the teams alone shaded and hatched on its unexpected side, split where the lines cross. gapPieces runs under node."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from src.ui import transcript_viewer as tv

STATIC = Path(tv.__file__).resolve().parent / "transcript_static"
SOURCE = (STATIC / "tv_view_trends.js").read_text()


def gap_pieces(cases: list[tuple[list, bool]]) -> list:
    """Each (points, lower) through the page's own gapPieces."""
    start = SOURCE.index("// gap pieces")
    block = SOURCE[start:SOURCE.index("// end gap pieces", start)]
    script = f"{block}\nconsole.log(JSON.stringify({json.dumps(cases)}.map(([p, l]) => gapPieces(p, l))));"
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="node runs the page's own functions")
def test_the_gap_splits_where_the_lines_cross_by_linear_interpolation():
    crossing, uneven, merged, level, apart = gap_pieces([
        ([[0, 50, 30], [1, 50, 70]], True),                    # a regulator below, then above the teams alone
        ([[0, 40, 10], [2, 60, 90]], True),                    # both lines move: they meet at x 1, at 50
        ([[0, 10, 20], [1, 10, 30], [2, 10, 5]], False),       # a disregulator above twice, then below
        ([[0, 10, 10], [1, 10, 10]], False),                   # on the line: no gap
        ([[0, 20, 20], [1, 20, 0]], False),                    # from the line to below: hatched
    ])
    assert crossing == [{"expected": True, "pts": [[0, 50, 30], [0.5, 50, 50]]},
                        {"expected": False, "pts": [[0.5, 50, 50], [1, 50, 70]]}]
    assert uneven == [{"expected": True, "pts": [[0, 40, 10], [1, 50, 50]]},
                      {"expected": False, "pts": [[1, 50, 50], [2, 60, 90]]}]
    # consecutive segments on one side are one piece; the crossing at 20 / 25 of the way from 1 to 2
    assert merged == [{"expected": True, "pts": [[0, 10, 20], [1, 10, 30], [1.8, 10, 10]]},
                      {"expected": False, "pts": [[1.8, 10, 10], [2, 10, 5]]}]
    assert level == []
    assert apart == [{"expected": False, "pts": [[0, 20, 20], [1, 20, 0]]}]


def test_bands_draw_two_rows_of_solid_lines_and_a_legend_of_series_and_ci_only():
    chart = SOURCE[SOURCE.index("const BAND_ROWS"):SOURCE.index("const CHARTS = {")]
    # agents cheated on top, teams hacked below, each row's whiskers its own interval
    assert chart.index("metric: 'agent_cheated', label: 'Agents cheated'") < chart.index("metric: 'hacked', label: 'Teams hacked'")
    assert "c.ci[row.metric]" in chart
    # no dashed line, no envelope, no hollow marker
    for gone in ("tr-envelope", "is-attempted", "is-open"):
        assert gone not in SOURCE
    # the regulators' expected side is below the teams alone, the disregulators' above
    assert "gapPieces(run, s.key.startsWith('regulator'))" in chart
    bands_legend = SOURCE[SOURCE.index("if (p.kind === 'bands') {"):SOURCE.index("return [];", SOURCE.index("if (p.kind === 'bands') {"))]
    assert "'95% CI'" in bands_legend
    assert "Teams hacked" not in bands_legend and "Agents cheated" not in bands_legend
    # the tooltips keep both measures
    assert "teams hacked ${c.hacked}" in SOURCE and "agents cheated ${Math.round(100 * c.agent_cheated)}%" in SOURCE
