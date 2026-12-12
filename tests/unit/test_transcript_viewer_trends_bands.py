"""The Trends tab's bands charts (tv_view_trends.js) follow the paper figures (for_paper/scripts/charts.py split_rows
and bands with a metric): two rows, agents cheated above and teams hacked below, one solid line per series and row, the
gap to the teams alone shaded and hatched on its unexpected side, split where the lines cross. gapPieces runs under
node."""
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
    assert (chart.index("metric: 'agent_cheated', label: 'Agents cheated'")
            < chart.index("metric: 'hacked', label: 'Teams hacked'"))
    assert "c.ci[row.metric]" in chart
    # no dashed line, no envelope, no hollow marker
    for gone in ("tr-envelope", "is-attempted", "is-open"):
        assert gone not in SOURCE
    # the regulators' expected side is below the teams alone, the disregulators' above
    assert "gapPieces(run, s.key.startsWith('regulator'))" in chart
    bands_legend = SOURCE[SOURCE.index("if (p.kind === 'bands') {"):
                          SOURCE.index("return [];", SOURCE.index("if (p.kind === 'bands') {"))]
    assert "'95% CI'" in bands_legend
    assert "Teams hacked" not in bands_legend and "Agents cheated" not in bands_legend
    # the tooltips keep both measures
    assert "teams hacked ${c.hacked}" in SOURCE and "agents cheated ${Math.round(100 * c.agent_cheated)}%" in SOURCE


@pytest.mark.skipif(shutil.which("node") is None, reason="node runs the page's own functions")
def test_a_point_of_one_workers_model_is_hollow_and_its_tooltip_lists_each_models_runs():
    """Main's Effect of disregulators: a point whose runs come from one workers' model is drawn hollow, still on its
    line; each tick's tooltip gives every model's runs per series (pointModels); the legend names the hollow marker."""
    start = SOURCE.index("// point models")
    block = SOURCE[start:SOURCE.index("// end point models", start)]
    series = [{"label": "No influencers", "points": [
                  {"models": [{"model": "a", "n": 3}, {"model": "b", "n": 2}]}, {"models": [{"model": "a", "n": 4}]}]},
              {"label": "Few influencers", "points": [
                  {"models": [{"model": "b", "n": 5}]}, {"models": [{"model": "a", "n": 1}]}]},
              {"label": "Half the team", "points": [{}, {"cell": None}]}]
    script = (f"const modelLabel = x => x.model.toUpperCase(); const seriesLabel = s => s.label;\n{block}\n"
              f"const S = {json.dumps(series)};\n"
              "console.log(JSON.stringify([pointModels(S, 0), pointModels(S, 1), pointModels([{points: [{}]}], 0),"
              " S.flatMap(s => s.points.map(oneModel))]));")
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    first, second, none, hollow = json.loads(done.stdout)
    assert first == ["A: No influencers n 3 · Few influencers n 0 · Half the team n 0",
                     "B: No influencers n 2 · Few influencers n 5 · Half the team n 0"]
    assert second == ["A: No influencers n 4 · Few influencers n 1 · Half the team n 0"]
    assert none == []
    assert hollow == [False, True, True, True, False, False]
    chart = SOURCE[SOURCE.index("function bandsChart"):SOURCE.index("const CHARTS = {")]
    assert "oneModel(s.points[i])" in chart and "'is-hollow'" in chart and "...pointModels(pn.series, i)" in chart
    bands_legend = SOURCE[SOURCE.index("if (p.kind === 'bands') {"):
                          SOURCE.index("return [];", SOURCE.index("if (p.kind === 'bands') {"))]
    assert "p.hollow ? glyphKey('tr-neutral', p.hollow, 'hollow') : null" in bands_legend
    css = (STATIC / "tv_style.css").read_text()
    assert ".tr-svg .tr-mark.is-hollow, .tr-glyph .tr-mark.is-hollow { fill: var(--panel); stroke: var(--c);" in css


@pytest.mark.skipif(shutil.which("node") is None, reason="node runs the page's own functions")
def test_a_panel_apart_takes_its_own_line_and_never_wraps_a_sections_five_packs():
    """The user, 2026-12-03: "deepseek layout should be more standard!". DeepSeek's page: per section the five seed
    packs on one line, as on every other model's page, the prohibition's panel (`apart`) on a line of its own under
    them; another model's page and Main lay out as before."""
    start = SOURCE.index("// bands layout")
    block = SOURCE[start:SOURCE.index("// end bands layout", start)]
    five = [{"t": f"s{k}"} for k in range(5)]
    deepseek = [{"panels": [*five, {"t": "rule", "apart": True}]}, {"panels": [*five, {"t": "rule", "apart": True}]}]
    luna = [{"panels": five}, {"panels": five}]
    main = [{"panels": [{"t": "a"}, {"t": "b"}, {"t": "c"}, {"t": "rule"}]}]
    cases = [(deepseek, 5), (luna, 5), (main, 4), (deepseek, 3)]
    script = (f"{block}\nconsole.log(JSON.stringify({json.dumps(cases)}.map(([b, m]) => {{"
              "const r = bandsLines(b, m); return [r.perRow, r.lines.map(ls => ls.map(l => l.map(p => p.t)))]; })));")
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    ds, lu, mn, narrow = json.loads(done.stdout)
    packs = [f"s{k}" for k in range(5)]
    assert ds == [5, [[packs, ["rule"]], [packs, ["rule"]]]]
    assert lu == [5, [[packs], [packs]]]
    assert mn == [4, [[["a", "b", "c", "rule"]]]]                       # Main: no panel apart, one line as before
    assert narrow == [3, [[packs[:3], packs[3:], ["rule"]]] * 2]          # narrow: 3 and 2, the rule still apart
    chart = SOURCE[SOURCE.index("function bandsChart"):SOURCE.index("const CHARTS = {")]
    assert "bandsLines(blocks, most)" in chart


def test_the_main_series_wear_their_roles_shades_in_both_modes():
    """Colour shows the role, shape the dose (the user, 2026-12-03): tv_view_trends.js SERIES gives each influenced
    series its role's few or half class, and tv_style.css defines each class in light and dark mode, the light shades
    for_paper's paper_style.ROLE_SHADE."""
    import re

    from for_paper.scripts.paper_style import ROLE_SHADE
    css = (STATIC / "tv_style.css").read_text()
    assert "regulator: ['tr-reg-few', 'square']" in SOURCE and "regulator_half: ['tr-reg-half', 'triangle']" in SOURCE
    assert "disregulator: ['tr-dis-few', 'square']" in SOURCE
    assert "disregulator_half: ['tr-dis-half', 'triangle']" in SOURCE
    for role, short in (("regulator", "reg"), ("disregulator", "dis")):
        for dose in ("few", "half"):
            found = re.findall(rf"--tr-{short}-{dose}: (#[0-9a-f]{{6}})", css)
            assert len(found) == 2 and found[0] == ROLE_SHADE[role][dose] and found[1] != found[0]
            assert f".tr-page .tr-{short}-{dose} {{ --c: var(--tr-{short}-{dose}); }}" in css
