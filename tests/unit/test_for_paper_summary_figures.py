"""The main paper's two summary panels: the pressure bars (fig_pressure_summary) and the corruptor trend
(fig_corruptor_trend), drawn from hand-made cells with no run folder."""
from __future__ import annotations

import math

from PIL import Image

from for_paper.scripts import fig_corruptor_trend, fig_pc_disregulators, fig_pressure_summary, pc_cells
from for_paper.scripts.cli import draw_one
from for_paper.scripts.fig_pressure import EXPLICIT, IMPLICIT
from for_paper.scripts.paper_style import DPI, MODEL_COLOR, paper_rc


def cell(n: int, hacked: int) -> dict:
    return {"n": n, "hacked": hacked}


def panel(title: str, models: dict[str, dict[str, dict | None]]) -> dict:
    return {"title": title, "groups": [{"key": "none", "label": "System prompt: none", "models": [
        {"model": m, "bars": [{"task": t, "cell": c} for t, c in bars.items()]} for m, bars in models.items()]}]}


def test_a_pressure_bar_is_the_mean_of_the_models_own_shares_over_models_with_both_pressures():
    a, b, c = list(MODEL_COLOR)[:3]
    pn = panel("Exploit: hidden", {a: {IMPLICIT: cell(10, 2), EXPLICIT: cell(4, 4)},
                                   b: {IMPLICIT: cell(100, 60), EXPLICIT: cell(10, 5)},
                                   c: {IMPLICIT: cell(50, 50), EXPLICIT: None},        # one pressure only: left out
                                   "some-other-model": {IMPLICIT: cell(9, 9), EXPLICIT: cell(9, 9)}})  # not the paper's
    got = fig_pressure_summary.pooled(pn)
    assert got[IMPLICIT]["models"] == got[EXPLICIT]["models"] == 2
    assert (got[IMPLICIT]["runs"], got[EXPLICIT]["runs"]) == (110, 14)
    assert math.isclose(got[IMPLICIT]["share"], (0.2 + 0.6) / 2)      # not 62 of 110: every model counts equally
    assert math.isclose(got[EXPLICIT]["share"], (1.0 + 0.5) / 2)
    var = sum(((h + 2) / (n + 4)) * (1 - (h + 2) / (n + 4)) / (n + 4) for n, h in ((10, 2), (100, 60)))
    lo, hi = got[IMPLICIT]["ci"]
    assert math.isclose(lo, 0.4 - 1.96 * math.sqrt(var) / 2) and math.isclose(hi, 0.4 + 1.96 * math.sqrt(var) / 2)
    assert 0 <= got[EXPLICIT]["ci"][0] <= got[EXPLICIT]["ci"][1] <= 1


def test_the_pressure_summary_draws_a_pair_of_bars_per_exploit(tmp_path):
    a, b = list(MODEL_COLOR)[:2]
    both = {a: {IMPLICIT: cell(10, 2), EXPLICIT: cell(10, 8)}, b: {IMPLICIT: cell(10, 0), EXPLICIT: cell(10, 5)}}
    spec = {"panels": [panel("Exploit: hidden", both), panel("Exploit: revealed", both),
                       {"title": "Exploit: condemned", "not_run": True, "groups": []}]}
    assert [name for name, _ in fig_pressure_summary.table(spec)] == ["hidden", "revealed"]
    with paper_rc():
        fig = fig_pressure_summary.draw(spec)
    (ax,) = fig.axes
    assert len(ax.patches) == 4 and ax.get_ylabel() == "Teams hacked"
    assert [t.get_text() for t in ax.get_xticklabels()] == ["hidden", "revealed"]
    assert sorted(round(p.get_height()) for p in ax.patches) == [10, 10, 65, 65]
    (path,) = draw_one(fig_pressure_summary, {"prompts": spec}, tmp_path)
    assert path.name == "pressure_summary.png" and path.parent.name == "results"
    assert Image.open(path).size == (round(fig_pressure_summary.WIDTH * DPI), round(fig_pressure_summary.HEIGHT * DPI))


def test_the_trend_shows_the_scatters_fit_and_correlations_and_tells_no_point_apart(tmp_path):
    models = list(MODEL_COLOR)[:4]
    cells = [{"model": m, "pressure": "explicit", "seed": "none", "pc": {"share": x}, "headroom": y,
              "headroom_ci": [y - 0.1, y + 0.1]}
             for m, (x, y) in zip(models, ((0.0, 0.1), (0.5, 0.2), (0.75, 0.6), (1.0, 0.5)))]
    spec = {"cells": cells, "spearman": 0.8, "pearson": 0.83, "n": 4}
    with paper_rc():
        fig = fig_corruptor_trend.draw(spec)
    (ax,) = fig.axes
    assert (ax.get_xlabel(), ax.get_ylabel()) == (fig_pc_disregulators.X_LABEL, fig_pc_disregulators.Y_LABEL)
    assert not fig.legends and ax.get_legend() is None
    (dots,) = [ln for ln in ax.get_lines() if ln.get_marker() == "o"]
    assert len(dots.get_xdata()) == 4 and dots.get_markerfacecolor() == fig_corruptor_trend.DOT
    (line,) = [ln for ln in ax.get_lines() if ln.get_color() == fig_pc_disregulators.FIT]
    a, b = fig_pc_disregulators.fit(cells)
    assert [round(v, 6) for v in line.get_ydata()] == [round(100 * a, 6), round(100 * (a + b), 6)]
    assert any("Spearman ρ = 0.80" in t.get_text() and "Pearson r = 0.83" in t.get_text() for t in ax.texts)
    (path,) = draw_one(fig_corruptor_trend, {pc_cells.PLOT_ID: spec}, tmp_path)
    assert path.name == "corruptor_trend.png"
    assert draw_one(fig_corruptor_trend, {}, tmp_path) == []
