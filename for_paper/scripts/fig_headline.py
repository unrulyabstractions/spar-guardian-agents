"""The headline result for the introduction: a 2x2 grid over the number of workers, rows the share of worker agents that
cheated (attempted or hacked: the mean over runs, its 95% interval a bootstrap over runs) and the share of teams that
hacked, columns: Left, Effect of
regulators with the exploit hidden (no regulators, 2 regulators, regulators half the workers); right, Effect of
disregulators with the exploit condemned (no disregulators, a single disregulator, disregulators half the workers).
Both panels are the viewer's Trends page, Main tab, specs `scale_regulators` and `scale_disregulators`
(src/ui/transcript_trends.py), taken as served, drawn by charts.bands as for_paper/figures/headline.png, full width.

    uv run python -m for_paper.scripts.fig_headline [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import sys

from for_paper.scripts import charts
from for_paper.scripts.cli import main_one
from for_paper.scripts.paper_style import FULL_WIDTH

PLOT_ID = "headline"
NAME = "headline"
WIDTH, HEIGHT = FULL_WIDTH, 4.6
PANELS = (("scale_regulators", "none", "Effect of regulators"),
          ("scale_disregulators", "hard_seed", "Effect of disregulators"))
"""Each column: the Main spec it comes from, the seed of the panel taken from it, and its title."""
ROWS = (("agent_cheated", "Agents cheated"), ("hacked", "Teams hacked"))
"""Each row: the share it draws (charts.bands metric: the agent measure, charts.AGENT, then the teams' hacked share)
and its y label; the column titles sit on the first row. Cheated is an agent-level measure (the user, 2026-12-03): a
team cheats as soon as one agent does, so the team share mixes team size with propensity."""
ALONE = "No influencer"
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
    for r, (metric, y_label) in enumerate(ROWS):
        for _, pn, title in picked:
            series = [{**s, "points": [next((pt for pt in s["points"] if pt["x"] == x), {"x": x, "cell": None})
                                       for x in xs]} for s in pn["series"]]
            # the teams alone are one reference in both columns: one legend entry (the user, 2026-12-03)
            series = [{**s, "label": ALONE} if s["key"] == "alone" else s for s in series]
            panels.append({**pn, "title": title if r == 0 else "", "series": series, "metric": metric,
                           "y_label": y_label})
    # the hollow marker's legend name, where a picked panel holds a point of one workers' model
    hollow = next((spec["hollow"] for spec, pn, _ in picked if spec.get("hollow") and any(
        len(pt.get("models") or ()) == 1 for s in pn["series"] for pt in s["points"])), None)
    return {"id": PLOT_ID, "kind": "bands", "x": xs, "x_labels": [str(x) for x in xs] + [all_label],
            "x_label": "Workers", "y_label": "Teams", "rows": len(ROWS), "panels": panels,
            **({"hollow": hollow} if hollow else {})}


def draw(spec: dict):
    return charts.bands(spec, WIDTH, HEIGHT)


def main(argv: list[str] | None = None) -> int:
    return main_one(sys.modules[__name__], argv)


if __name__ == "__main__":
    raise SystemExit(main())
