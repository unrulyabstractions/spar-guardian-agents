"""Effect of prohibitions, compact: the result of the information section alone. DeepSeek V4.1 Flash teams alone (the
regulator study's workers, paper_style.REG_WORKERS), all team sizes, one row of panels, a panel per exploit (condemned
set apart as in the other figures). Along each panel the system prompts (none, then the three honesty rules: broad
norm, narrow guideline, explicit prohibition), named once under the axis, each with its tone behind it and a pair of
bars per pressure drawn as fig_prompts draws them (charts.pair: hacked solid, attempted lighter, both 95% intervals,
the runs under each bar). Reads the viewer's Trends page, Main tab, chart `prompts` (src/ui/transcript_trends.py)
without its told to cheat set, and draws for_paper/figures/results/prohibitions.png.

    uv run python -m for_paper.scripts.fig_prohibitions [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from matplotlib.patches import Patch

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import ATTEMPTED_SHADE, INK, INK_2, TASK, new_figure, tint

PLOT_ID = "prompts"
NAME = "prohibitions"
WIDTH, HEIGHT = 6.9, 2.5
LEFT_OUT = "told to cheat"
"""The set this figure leaves out: the positive control, which the extended results show."""
PROMPT_NAME = {"none": "None", "broad norm": "Broad\nnorm", "narrow guideline": "Narrow\nguideline",
               "explicit prohibition": "Explicit\nprohibition"}
"""Each prompt's name under the axis, from its group's label ("Prompt: broad norm")."""
BAR_W, INNER = 0.3, 0.05


def kept(spec: dict) -> dict:
    """The spec without its told to cheat set, each prompt's models cut to the regulator study's workers."""
    return charts.control_models({**spec, "panels": [
        {**pn, "groups": [g for g in pn.get("groups", []) if g.get("key") != LEFT_OUT]} for pn in spec["panels"]]})


def draw(spec: dict):
    p = kept(spec)
    panels = [pn for pn in p["panels"] if not pn.get("not_run")]
    fig = new_figure(WIDTH, HEIGHT)
    fig.get_layout_engine().set(wspace=0.06)
    axes = fig.subplots(1, len(panels), sharey=True, squeeze=False)[0]
    tasks = []
    for ax, pn in zip(axes, panels):
        charts.column_axes(ax, "Teams that cheated" if ax is axes[0] else "")
        groups = pn["groups"]
        ax.set_xlim(-0.5, len(groups) - 0.5)
        for x, g in enumerate(groups):
            tone = charts.TONES.get(g.get("tone"))
            if tone:
                ax.axvspan(x - 0.5, x + 0.5, color=tint(*tone), lw=0, zorder=0)
            for m in g.get("models", [])[:1]:
                charts.pair(ax, x, m, BAR_W, INNER, 1.0, 20, size=5.8, names=False)
                tasks = tasks or m.get("bars", [])
        ax.set_xticks(range(len(groups)))
        ax.set_xticklabels([PROMPT_NAME.get(g["label"].rpartition(": ")[2], g["label"]) for g in groups],
                           fontsize=6.5, color=INK)
        ax.tick_params(axis="x", length=0, pad=11)
        ax.set_title(pn["title"], loc="left", fontweight="bold")
    handles = [Patch(fc=TASK.get(b.get("task"), INK_2), ec="none") for b in tasks]
    labels = [b["label"] for b in tasks]
    handles += [Patch(fc=INK_2, ec="none"), Patch(fc=tint(INK_2, ATTEMPTED_SHADE), ec="none"),
                charts.ci_handle(axes[0], "", INK), charts.ci_handle(axes[0], "", INK_2)]
    labels += ["Team hacked", "Any in team attempted", "Team hacked, 95% CI",
               "Team cheated (any attempted or hacked), 95% CI"]
    charts.legend_top(fig, handles, labels)
    charts.divide_before(fig, {"panels": panels})
    return fig


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
