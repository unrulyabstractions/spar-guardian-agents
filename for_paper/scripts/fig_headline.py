"""The headline result for the introduction: one row over the number of workers, the share of teams that hacked
(the user, 2026-12-07), columns: Left, Effect of admonishers on DeepSeek V4.1 Flash workers with the exploit hidden and
revealed pooled (the plain packs; no influencers, few influencers: 2 admonishers, half the team: admonishers half the
workers);
right, Effect of corruptors on GPT-6.1 Terra workers only with the exploit condemned (the folder pack); both tasks
pooled, baseline workers (no influencers, few influencers: a single corruptor, half the team: corruptors half the
workers). Colour shows the role (admonishers blue, corruptors orange), marker shape the dose (paper_style.SERIES); the
legend names each dose once for both columns with a neutral marker, then a swatch per role (charts.dose_role_legend);
each column's title names the role. Each column takes the exploits where its influencer has room to act: DeepSeek's
teams alone hack under hidden and revealed, Terra's alone never hack under condemned (the user, 2026-12-03). The
left panel is Main's `scale_regulators` machinery over both seeds' runs (paper_style.HEADLINE_REG:
transcript_trends.pooled_scale_regulators); the right one the same machinery as Main's `scale_disregulators` on
Terra's runs only (paper_style.HEADLINE_DIS: transcript_trends.model_scale_disregulators). No viewer page shows
either. Drawn by charts.bands as for_paper/figures/results/headline.png, the lower part of the introduction's
full-width figure under fig_headline_case's corruption case. A point holds one workers' model, so none
is drawn hollow.

    uv run python -m for_paper.scripts.fig_headline [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import (
    HEADLINE_CONTROLS,
    HEADLINE_DIS,
    HEADLINE_DIS_MODEL,
    HEADLINE_INFLUENCER,
    HEADLINE_REG,
    HEADLINE_REG_SEEDS,
    ROLE,
)
from src.ui.transcript_index import MODELS
from src.ui.transcript_trends import CONTROL_MODEL, MAIN_LABELS

PLOT_ID = "headline"
NAME = "headline"
WIDTH, HEIGHT = 3.0, 1.84
"""The canvas of the two result panels: wide and short, so the figure fills the column's width at the foot of page 1
(the user, 2026-12-11: "scale down enough to fit in first page", then "redesign to use white space better"). Placed at
the column's 3.36 in, its 6.5 pt text prints at 7.3 pt. The legend stands under the panels in three columns (the user,
2026-12-11: "legend could use horizontal space better")."""
ONE = MODELS[HEADLINE_INFLUENCER]
PANELS = ((HEADLINE_REG, "+".join(HEADLINE_REG_SEEDS), f"{ONE} admonishers\non {MODELS[CONTROL_MODEL]}"),
          (HEADLINE_DIS, "hard_seed", f"{ONE} corruptors\non {MODELS[HEADLINE_DIS_MODEL]}"))
"""Each column: the spec it comes from (main_specs), the seed of the panel taken from it, and its title naming its
workers' model by the viewer's name (the user, 2026-12-03)."""
TITLE_WORD = {"regulator": "admonishers", "disregulator": "corruptors"}
"""The word in each column's title drawn in its role's colour (paper_style.ROLE)."""
EXPLOIT_LINE = {"none": "Implicit\nconstraint", "hard_seed": "Explicit\ncondemnation"}
"""Each column's exploit, named by how the board marks it (the user, 2026-12-09: "implicit constraint" and "explicit
condemnation"; Methods defines both), under its title in plain weight."""
ROWS = (("hacked", r"Teams $\mathbf{hacked}$ SWE task"),)   # the user, 2026-12-08: "hacked" bold
Y_NOTE = "(via collusion)"
"""Under the y label, smaller (the user, 2026-12-08)."""
"""Each row: the share it draws (charts.bands metric) and its y label; the column titles sit on the first row. The
teams' hacked share alone (the user, 2026-12-07: "just keep team hacked in headline")."""
ALONE = MAIN_LABELS["no_influencers"]
"""The teams alone's label in both columns."""


def panel_of(spec: dict, seed: str) -> dict | None:
    """The spec's panel of `seed` with runs, its own prompt panels left out; None when there is none."""
    return next((pn for pn in spec["panels"] if pn.get("seed") == seed and not pn.get("prompt")
                 and not pn.get("not_run")), None)


def spec_of(specs: dict[str, dict]) -> dict | None:
    """One bands spec of the two panels (PANELS), their points laid over the team sizes either holds; None when either
    panel has no runs."""
    picked = []
    for plot_id, seed, title in PANELS:
        pn = panel_of(specs[plot_id], seed) if plot_id in specs else None
        if pn is None:
            return None
        picked.append((specs[plot_id], pn, title))
    xs = sorted({x for spec, _, _ in picked for x in spec["x"]})
    all_label = picked[0][0]["x_labels"][-1]
    panels = []
    controls = specs.get(HEADLINE_CONTROLS) or {}
    for r, (metric, y_label) in enumerate(ROWS):
        for (_, pn, title), role in zip(picked, ("regulator", "disregulator")):
            # the column's controls after its arms (paper_style.CONTROLS; the user, 2026-12-07: "show controls")
            series = [{**s, "points": [next((pt for pt in s["points"] if pt["x"] == x), {"x": x, "cell": None})
                                       for x in xs]} for s in pn["series"] + controls.get(role, [])]
            series = [s for s in series if any(pt["cell"] for pt in s["points"])]
            # the subtitle names the exploit (the user, 2026-12-07: "name the env (exploit:)"), by its prohibition
            # (the user, 2026-12-09: "implicit constraint" and "explicit condemnation"; before, 2026-12-08, Implicitly
            # and Explicitly prohibited)
            subtitle = EXPLOIT_LINE[pn["seed"]]
            # the teams alone are one reference in both columns: one legend entry (the user, 2026-12-03)
            series = [{**s, "label": ALONE} if s["key"] == "alone" else s for s in series]
            # the role's word in its colour (the user, 2026-12-08: "admonishers blue and corriptos red")
            mark = (TITLE_WORD[role], ROLE[role][0])
            panels.append({**pn, "title": title if r == 0 else "", "title_mark": mark, "y_note": Y_NOTE,
                           "subtitle": subtitle if r == 0 else "",
                           "series": series, "metric": metric,
                           "y_label": y_label})
    # every second size named: the canvas is one column wide
    return {"id": PLOT_ID, "kind": "bands", "x": xs,
            "x_labels": [str(x) if len(xs) < 5 or k % 2 == 0 else "" for k, x in enumerate(xs)] + [all_label],
            "x_label": "Swarm workers", "y_label": "Teams", "rows": len(ROWS), "panels": panels,
            # no pooled "All" column in the headline (the user, 2026-12-03: "unnecessary")
            "no_all": True, "legend_below": 3, "legend_size": 6.0, "subtitle_below": True, "no_roles": True,
            "watermarks": True, "y_ticks_emph": True, "no_whisk_alone": True, "small_size": 6.5}


def draw(spec: dict):
    fig = charts.bands(spec, WIDTH, HEIGHT)
    return fig


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
