"""The main-paper figures redrawn for the two-column page are drawn at the width they print at, and the summary plots
and the headline's case are part of build_all."""
import struct

import pytest

from for_paper.scripts import build_all, fig_corruptor_trend, fig_headline_case, fig_mixed, fig_pressure_summary
from for_paper.scripts import paper_style as S

COLUMN = 3.36
"""The width of one column of the two-column page, in inches."""


def test_the_mixed_figure_is_drawn_one_column_wide():
    assert fig_mixed.WIDTH == pytest.approx(COLUMN, abs=0.01)


def test_the_trend_plot_fits_beside_the_corruptors_panel():
    from for_paper.scripts import fig_scale_disregulators
    assert fig_scale_disregulators.WIDTH + fig_corruptor_trend.WIDTH <= 7.0


def test_the_stored_pngs_have_their_scripts_sizes():
    for module in (fig_mixed, fig_corruptor_trend):
        width, _ = struct.unpack(">II", (S.FIGURES / "results" / f"{module.NAME}.png").read_bytes()[16:24])
        assert width == round(module.WIDTH * S.DPI)


def test_build_all_draws_the_summary_plots_and_the_case():
    assert build_all.SUMMARY == (fig_pressure_summary, fig_corruptor_trend)
    assert fig_headline_case in build_all.CASES
