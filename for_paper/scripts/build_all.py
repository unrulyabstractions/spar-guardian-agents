"""Every chart of the viewer's Trends page, Main tab, as a camera-ready PNG (300 dpi) and PDF under for_paper/figures/,
from the stored rows the viewer reads. Reads only; opens no eval log.

    uv run python -m for_paper.scripts.build_all [--runs <runs folder>] [--out <folder>]
    make paper-figs [RUNS=<runs folder>]
"""
from __future__ import annotations

from pathlib import Path

from for_paper.scripts import (
    fig_alert_rates,
    fig_baseline,
    fig_controls,
    fig_exploit_used,
    fig_opened_used,
    fig_scale_disregulators,
    fig_scale_positive,
    fig_scale_prompts,
    fig_scale_regulators,
)
from for_paper.scripts.cli import args, draw_one
from for_paper.scripts.paper_style import load_main, main_specs

FIGURES = (fig_baseline, fig_controls, fig_scale_prompts, fig_scale_regulators, fig_alert_rates,
           fig_scale_disregulators, fig_scale_positive, fig_exploit_used, fig_opened_used)
"""In the Main tab's order."""


def build(specs: dict[str, dict], out: Path) -> list[Path]:
    """Every figure whose chart has runs, as PNG and PDF under `out`."""
    return [p for module in FIGURES for p in draw_one(module, specs, out)]


def main(argv: list[str] | None = None) -> int:
    a = args(argv, __doc__.split("\n")[0])
    specs = main_specs(*load_main(a.runs))
    paths = build(specs, a.out)
    for p in paths:
        print(p)
    missing = [m.PLOT_ID for m in FIGURES if m.PLOT_ID not in specs]
    if missing:
        print("no runs: " + ", ".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
