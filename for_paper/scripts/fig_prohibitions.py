"""Effect of prohibitions, compact: the result of the information section alone. DeepSeek V4.1 Flash teams alone (the
admonisher study's workers, paper_style.REG_WORKERS), all team sizes, one row of panels, a panel per exploit (condemned
set apart as in the other figures). Along each panel the system prompts (none, then the three honesty rules: broad
norm, narrow guideline, specific prohibition), named once under the axis; before them, under no system prompt, the
paper's six other workers' models pooled (paper_style.OTHERS_NONE), a bracket under each set naming its
models; each with its tone behind it and a pair of
bars per pressure drawn as fig_prompts draws them (charts.pair: hacked solid, attempted lighter, both 95% intervals,
the runs under each bar). Reads the viewer's Trends page, Main tab, chart `prompts` (src/ui/transcript_trends.py)
without its told to cheat set, and draws for_paper/figures/results/prohibitions.png.

    uv run python -m for_paper.scripts.fig_prohibitions [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from matplotlib.patches import Patch
from matplotlib.transforms import ScaledTranslation

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import (
    ATTEMPTED_SHADE,
    INK,
    INK_2,
    OTHERS_NONE,
    REG_WORKERS,
    TASK,
    model_name,
    new_figure,
    tint,
)

PLOT_ID = "prompts"
NAME = "prohibitions"
WIDTH, HEIGHT = 2.42, 3.15
"""The canvas in inches, one column of the two-column page wide (the user, 2026-12-11: "fix in column"): placed at the
column's 3.36 in, its 6.5 pt text prints at 9 pt. The exploits stand one above the other, the prompts are named once
under the last, the runs under each bar are left to the caption and each prompt's name is its first word (the caption
gives the full names)."""
LEFT_OUT = "told to cheat"
"""The set this figure leaves out: the positive control, which the extended results show."""
PROMPT_NAME = {"none": "None", "broad norm": "Broad", "narrow guideline": "Narrow", "specific prohibition": "Specific"}
"""Each prompt's name under the axis, from its group's label ("Prompt: broad norm"). The paper calls the rule that names
the exploit the specific prohibition (the user, 2026-12-09)."""
NUDGE: dict[str, float] = {}
"""Points each of the two longest names moves sideways, apart from the other: side by side at one group's pitch their
second lines touched (the user, 2026-12-09: "also fix!")."""
BAR_W, INNER = 0.28, 0.17
"""A pair's bar width and the room between its two bars: wide enough that two counts of three digits do not touch."""


OTHERS_LABEL = "Other models"
OTHERS_BRACKET = "Other\nmodels"
"""The name under the other models' bracket, on two lines: the bracket spans one pair."""
OTHERS_GAP = 0.35
"""The extra room, in groups, between the other models' pair and DeepSeek's first group."""
BRACKET_Y = -0.3
"""Where the brackets naming each set's models sit, in axes fraction below the prompts' names."""


def spec_of(specs: dict[str, dict]) -> dict | None:
    """Effect of system prompts with the other models' pooled pair beside it (cli.spec_for)."""
    spec = specs.get(PLOT_ID)
    return {**spec, "others": specs.get(OTHERS_NONE)} if spec else None


def kept(spec: dict) -> dict:
    """The spec without its told to cheat set, each prompt's models cut to the admonisher study's workers, and first in
    each panel the other models' pair under no system prompt where they ran."""
    p = charts.control_models({**spec, "panels": [
        {**pn, "groups": [g for g in pn.get("groups", []) if g.get("key") != LEFT_OUT]} for pn in spec["panels"]]})
    others = {o["seed"]: o["bars"] for o in (spec.get("others") or {}).get("panels", [])}
    panels = []
    for pn in p["panels"]:
        bars = others.get(pn.get("seed"))
        ran = bars and any(b.get("cell") for b in bars)
        extra = [{"label": "Prompt: none", "key": "others", "tone": 0,
                  "models": [{"label": OTHERS_LABEL, "bars": bars}]}] if ran else []
        panels.append({**pn, "groups": extra + pn["groups"]})
    return {**p, "panels": panels}


def brackets_under(ax, spans: list[tuple[float, float, str]]) -> None:
    """Each (x0, x1, text): a bracket from x0 to x1 (data) at BRACKET_Y, below the prompts' names, the text under it
    as a secondary x axis' tick label, so the layout makes room for it."""
    tr, y, tick = ax.get_xaxis_transform(), BRACKET_Y, 0.025
    for x0, x1, _ in spans:
        a, b = x0 + 0.08, x1 - 0.08
        ax.plot([a, a, b, b], [y + tick, y, y, y + tick], color=INK_2, lw=0.6, transform=tr, clip_on=False)
    sec = ax.secondary_xaxis(y)
    sec.set_xticks([(x0 + x1) / 2 for x0, x1, _ in spans], [s for *_, s in spans], fontsize=6.5, fontweight="bold",
                   color=INK)
    sec.tick_params(length=0, pad=2)
    sec.spines["bottom"].set_visible(False)


def draw(spec: dict):
    p = kept(spec)
    panels = [pn for pn in p["panels"] if not pn.get("not_run")]
    fig = new_figure(WIDTH, HEIGHT)
    fig.get_layout_engine().set(hspace=0.04, rect=(0, 0.04, 1, 0.96))   # a strip below for the brackets' names
    axes = fig.subplots(len(panels), 1, sharey=True, squeeze=False)[:, 0]
    tasks = []
    for ax, pn in zip(axes, panels):
        charts.column_axes(ax, "Teams that cheated" if ax is axes[len(axes) // 2] else "")
        groups = pn["groups"]
        first = 1 if groups and groups[0].get("key") == "others" else 0
        # the other models' pair set a little apart from DeepSeek's (the user, 2026-12-08: "these two need to be a
        # tad more separate accross")
        xs = [i + (OTHERS_GAP if first and i >= 1 else 0.0) for i in range(len(groups))]
        ax.set_xlim(-0.5, xs[-1] + 0.5 if xs else 0.5)
        for x, g in zip(xs, groups):
            tone = charts.TONES.get(g.get("tone"))
            if tone:
                ax.axvspan(x - 0.5, x + 0.5, color=tint(*tone), lw=0, zorder=0)
            for m in g.get("models", [])[:1]:
                charts.pair(ax, x, m, BAR_W, INNER, 1.0, 20, size=5.2, names=False, counts=False)
                tasks = tasks or m.get("bars", [])
        ax.set_xticks(xs)
        last = ax is axes[-1]
        ax.set_xticklabels([PROMPT_NAME.get(g["label"].rpartition(": ")[2],
                                            g["label"]) if last else "" for g in groups],
                           fontsize=6.5, color=INK)
        ax.tick_params(axis="x", length=0, pad=3)
        for t in ax.get_xticklabels():   # after tick_params, which sets the labels' transform again
            if t.get_text() in NUDGE:
                t.set_transform(t.get_transform() + ScaledTranslation(NUDGE[t.get_text()] / 72, 0, fig.dpi_scale_trans))
        if last:
            brackets_under(ax, [(-0.5, 0.5, OTHERS_BRACKET)] * first + [(xs[first] - 0.5 if first < len(xs) else 0.5,
                                                                         xs[-1] + 0.5, model_name(REG_WORKERS[0]))])
        ax.set_title(charts.exploit_title(pn["title"]), loc="left", fontweight=charts.title_weight(pn["title"]))
    handles = [Patch(fc=TASK.get(b.get("task"), INK_2), ec="none") for b in tasks]
    labels = [b["label"] for b in tasks]
    handles += [Patch(fc=INK_2, ec="none"), Patch(fc=tint(INK_2, ATTEMPTED_SHADE), ec="none"),
                charts.ci_handle(axes[0], "", INK), charts.ci_handle(axes[0], "", INK_2)]
    labels += ["Team hacked", "Any in team attempted", "95% CI, hacked", "95% CI, attempted or hacked"]
    # on top in two columns: the panels take the whole width
    fig.legend(handles, labels, loc="outside upper center", ncols=2, frameon=False, fontsize=5.8, handlelength=1.2,
               handletextpad=0.4, columnspacing=1.0, labelspacing=0.3)
    return fig


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
