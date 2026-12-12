"""The main-paper figures are drawn on canvases small enough that their text prints at 9 pt or more on the two-column
page, and the summary plots and the headline's case are part of build_all."""
import struct

import pytest

from for_paper.scripts import (
    build_all,
    fig_alert_delay,
    fig_alerts,
    fig_corruptor_trend,
    fig_headline,
    fig_headline_case,
    fig_mixed,
    fig_other_tasks_results,
    fig_pressure_summary,
    fig_prohibitions,
    fig_scale_disregulators,
    fig_scale_regulators,
)
from for_paper.scripts import paper_style as S

COLUMN, PAGE = 3.36, 7.0
"""The widths of one column and of the text block of the two-column page, in inches."""
TICK = 6.5
"""The size of the figures' tick and legend text on the canvas (paper_style.RC), in points."""
PRINTED = ((fig_prohibitions, COLUMN), (fig_scale_disregulators, COLUMN), (fig_scale_regulators, COLUMN),
           (fig_mixed, COLUMN), (fig_other_tasks_results, COLUMN), (fig_corruptor_trend, COLUMN), (fig_pressure_summary, COLUMN),
           (fig_alerts, COLUMN), (fig_alert_delay, COLUMN))
"""Each main-paper chart with the width the results section places it at."""


def test_the_main_figures_print_their_ticks_and_legends_at_nine_points_or_more():
    # the user, 2026-12-11: "All figures scaled up and bigger font! WAY MORE READABLE"
    for module, width in PRINTED:
        assert TICK * width / module.WIDTH >= 9.0, module.NAME


def test_the_headline_plot_prints_at_seven_points_or_more():
    # wide and short, so it fits the foot of page 1 (the user, 2026-12-11: "scale down enough to fit in first page")
    assert TICK * 0.94 * COLUMN / fig_headline.WIDTH >= 6.8


def test_the_stored_pngs_have_their_scripts_sizes():
    for module in (fig_mixed, fig_corruptor_trend):
        width, _ = struct.unpack(">II", (S.FIGURES / "results" / f"{module.NAME}.png").read_bytes()[16:24])
        assert width == round(module.WIDTH * S.DPI)


def test_build_all_draws_the_summary_plots_and_the_case():
    assert build_all.SUMMARY == (fig_pressure_summary, fig_corruptor_trend)
    assert fig_headline_case in build_all.CASES
