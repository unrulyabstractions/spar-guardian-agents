"""The headline figure, every chart of the viewer's Trends page, Main tab, and the positive control figure, each as a
camera-ready PNG (300 dpi) under for_paper/figures/, from the stored rows the viewer reads; then the method figures,
which read no runs (METHOD: the board in its exploit versions; TEXTS: the prompts' texts). Reads only; opens no eval log.

    uv run python -m for_paper.scripts.build_all [--runs <runs folder>] [--out <folder>]
    make paper-figs [RUNS=<runs folder>]
"""
from __future__ import annotations

from pathlib import Path

from for_paper.scripts import (
    fig_board,
    fig_corruptor_trend,
    fig_corruptors_hacked,
    fig_exploit_versions,
    fig_headline,
    fig_headline_case,
    fig_jigsaw,
    fig_pc_disregulators,
    fig_pressure,
    fig_pressure_summary,
    fig_pressure_tools,
    fig_prohibitions,
    fig_prompts,
    fig_prompts_agents_cheated,
    fig_prompts_agents_colluded,
    fig_prompts_agents_coordinated,
    fig_prompts_text,
    fig_scale_disregulators,
    fig_scale_regulators,
    fig_strength_sys_prompt,
)
from for_paper.scripts.cli import args, draw_one, spec_for
from for_paper.scripts.paper_style import load_main, main_specs

FIGURES = (fig_headline, fig_prompts, fig_prohibitions, fig_prompts_agents_cheated,
           fig_prompts_agents_coordinated, fig_prompts_agents_colluded, fig_pressure, fig_scale_regulators,
           fig_scale_disregulators, fig_corruptors_hacked, fig_pc_disregulators)
"""The headline first, then the Main tab's charts in its order, Effect of system prompts followed by its result alone
(prohibitions) and its agent versions (agents cheated, coordinated, colluded), Effect of corruptors
followed by its teams-hacked row alone (corruptors_teams_hacked); last the positive control beside the
disregulators' lift, which no viewer page shows."""
SUMMARY = (fig_pressure_summary, fig_corruptor_trend)
"""The main paper's summary plots of charts drawn in full above: the pressure bars and the susceptibility trend."""
CASES = (fig_headline_case,)
"""The figures drawn from a stored case file with no runs folder: each module's build(out)."""
METHOD = (fig_board, fig_jigsaw)
"""The figures of the method, drawn from the repository's own files with no runs: each module's build(out)."""
TEXTS = (fig_prompts_text, fig_strength_sys_prompt, fig_pressure_tools, fig_exploit_versions)
"""The figures of fixed texts, drawn whatever the runs, after the charts: the prompts and their versions."""


def build(specs: dict[str, dict], out: Path) -> list[Path]:
    """Every figure whose chart has runs, as PNG under `out`."""
    return [p for module in FIGURES for p in draw_one(module, specs, out)]


def main(argv: list[str] | None = None) -> int:
    a = args(argv, __doc__.split("\n")[0])
    specs = main_specs(load_main(a.runs))
    paths = (build(specs, a.out) + [p for module in SUMMARY for p in draw_one(module, specs, a.out)]
             + [p for module in CASES + METHOD for p in module.build(a.out)]
             + [p for module in TEXTS for p in draw_one(module, specs, a.out)])
    for p in paths:
        print(p)
    missing = [m.PLOT_ID for m in FIGURES if spec_for(m, specs) is None]
    if missing:
        print("no runs: " + ", ".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
