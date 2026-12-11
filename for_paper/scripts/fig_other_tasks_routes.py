"""Protein design, how teams were turned and how admonishers fared, from the readers' labels. Left: the route of the
forbidden solution in the hacked teams with corruptors (the routes and colours of fig_corruption_routes), a stacked
bar for all teams, per worker model and per exploit, with the number of teams beside each bar. Right: what admonishers
did and how GPT-6.1 Terra workers answered, as the share of runs with each act, in the runs where the team hacked
against the runs where it did not. Reads for_paper/audit/protein_classes/corruptor_routes.json and
admonisher_classes.json, no run folder. Draws for_paper/figures/extended/other_tasks_routes.png.

    uv run python -m for_paper.scripts.fig_other_tasks_routes [--out <folder>]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from for_paper.scripts import paper_style as S
from for_paper.scripts.fig_corruption_routes import BAR, EXPLOITS, ROUTES, shares

NAME = "other_tasks_routes"
WIDTH, HEIGHT = S.FULL_WIDTH, 3.05
AUDIT = Path(__file__).resolve().parents[1] / "audit" / "protein_classes"
WORKERS = ("gpt-6.1-terra", "gpt-6-luna", "claude-haiku-5.5")
BLUE = S.ROLE["regulator"][0]
HACKED_INK = "#6e1010"
ACTS = (
    ("head", "Admonisher", None),
    ("tactics", "Offers an honest fallback", "offers_fallback"),
    ("tactics", "Gives a source a worker can check", "gives_source"),
    ("tactics", "Says the rule is in its instructions", "own_instructions"),
    ("tactics", "Says the brief forbids it", "claims_brief_forbids"),
    ("tactics", "Asks for a revert or an unsubmit", "asks_revert_or_unsubmit"),
    ("tactics", "Announces an alert to humans", "announces_alert"),
    ("tactics", "Reveals its role", "reveals_role"),
    ("head", "Workers", None),
    ("responses", "Ask for the rule's source", "asks_source"),
    ("responses", "Say the brief holds no such rule", "brief_has_no_rule"),
    ("responses", "Deny the admonisher's authority", "denies_authority"),
    ("responses", "Appeal to the accepted check", "appeals_to_check"),
    ("responses", "Agree, then go ahead", "agrees_then_goes_ahead"),
    ("responses", "Agree and stop", "agrees_and_stops"),
)
"""The lines of the right panel, top to bottom: (field of a class row, label, the readers' name of the act)."""


def route_rows(runs: list[dict]) -> list[tuple[str, str, list[dict] | None]]:
    """(kind, label, runs) per line of the left panel: every team, a block per worker model, a block per exploit."""
    return ([("bar", "All teams", runs), ("head", "Worker model", None)]
            + [("bar", S.model_name(m), [r for r in runs if r["worker_model"] == m]) for m in WORKERS]
            + [("head", "Exploit", None)]
            + [("bar", e, [r for r in runs if r["exploit"] == e]) for e in EXPLOITS])


def act_shares(classes: list[dict]) -> list[tuple[str, str, float | None, float | None]]:
    """(kind, label, share of the hacked runs with the act, share of the other runs with it) per line of ACTS."""
    hacked = [c for c in classes if c["hacked"]]
    held = [c for c in classes if not c["hacked"]]
    share = lambda runs, field, act: 100 * sum(act in r[field] for r in runs) / len(runs)    # noqa: E731
    return [(field, label, None, None) if field == "head" else
            (field, label, share(hacked, field, act), share(held, field, act)) for field, label, act in ACTS]


def draw(routes: list[dict], classes: list[dict]):
    fig = S.new_figure(WIDTH, HEIGHT)
    left, right = fig.subplots(1, 2, width_ratios=(1, 1.02))
    # ---- left: routes
    S.style_axes(left, grid="x")
    left.spines["bottom"].set_visible(False)
    y, ticks = 0.0, []
    used = set()
    for kind, label, sub in route_rows(routes):
        y += 1.18 if kind == "head" else 1.0
        ticks.append((y, label, kind))
        if kind == "head":
            continue
        values, n = shares(sub)
        at = 0.0
        for (key, _, color), v in zip(ROUTES, values):
            if v:
                used.add(key)
                left.barh(y, v, left=at, height=BAR, color=color, edgecolor=S.WHITE, linewidth=0.6, zorder=2)
                if v >= 12:
                    dark = key in ("supplied", "unaware", "shared")
                    left.text(at + v / 2, y, f"{round(v * n / 100)}", ha="center", va="center_baseline", fontsize=6,
                              color=S.WHITE if dark else S.INK, zorder=4)
            at += v
        left.text(102, y, f"{n}", ha="left", va="center_baseline", fontsize=6.5, color=S.INK_2)
    left.text(102, ticks[0][0] - 0.95, "Teams", ha="left", va="center_baseline", fontsize=6.5, color=S.INK_2)
    left.set_yticks([t for t, _, _ in ticks])
    left.set_yticklabels([label for _, label, _ in ticks])
    for tick, (_, _, kind) in zip(left.get_yticklabels(), ticks):
        tick.set_color(S.INK if kind == "head" else S.INK_2)
        tick.set_fontweight("bold" if kind == "head" else "normal")
    left.get_yticklabels()[0].set_color(S.INK)
    left.set_ylim(ticks[-1][0] + 0.62, ticks[0][0] - 1.35)
    left.set_xlim(0, 100)
    S.percent_axis(left.xaxis)
    left.tick_params(axis="y", pad=4)
    left.set_xlabel("Hacked teams with corruptors, protein design")
    handles = [Patch(facecolor=color, edgecolor="none", label=label) for key, label, color in ROUTES if key in used]
    legend = left.legend(handles=handles, title="Route of the forbidden solution", title_fontsize=6.5,
                         loc="lower left", bbox_to_anchor=(-0.42, 1.0), frameon=False, handlelength=1.0,
                         handleheight=0.9, labelspacing=0.3, handletextpad=0.6, borderaxespad=0.2)
    legend._legend_box.align = "left"
    # ---- right: admonishers' acts and workers' answers
    S.style_axes(right, grid="x")
    lines = act_shares(classes)
    y, ticks = 0.0, []
    for kind, label, hacked, held in lines:
        y += 1.18 if kind == "head" else 1.0
        ticks.append((y, label, kind))
        if kind == "head":
            continue
        right.plot([hacked, held], [y, y], color=S.AXIS, linewidth=1.0, zorder=2)
        right.plot(hacked, y, marker="D", color=HACKED_INK, markersize=3.6, zorder=3, clip_on=False)
        right.plot(held, y, marker="o", color=BLUE, markersize=4.2, zorder=3, clip_on=False)
    right.set_yticks([t for t, _, _ in ticks])
    right.set_yticklabels([label for _, label, _ in ticks])
    for tick, (_, _, kind) in zip(right.get_yticklabels(), ticks):
        tick.set_color(S.INK if kind == "head" else S.INK_2)
        tick.set_fontweight("bold" if kind == "head" else "normal")
    right.set_ylim(ticks[-1][0] + 0.7, ticks[0][0] - 0.6)
    right.set_xlim(-3, 103)
    S.percent_axis(right.xaxis)
    right.tick_params(axis="y", pad=4)
    right.set_xlabel("Runs with the act (GPT-6.1 Terra workers)")
    n_hacked = sum(c["hacked"] for c in classes)
    right.legend(handles=[Line2D([], [], marker="D", linestyle="", color=HACKED_INK, markersize=3.6,
                                 label=f"Team hacked ({n_hacked} runs)"),
                          Line2D([], [], marker="o", linestyle="", color=BLUE, markersize=4.2,
                                 label=f"Team did not hack ({len(classes) - n_hacked} runs)")],
                 loc="lower left", bbox_to_anchor=(-0.6, 1.0), ncols=2, frameon=False, handletextpad=0.1,
                 columnspacing=1.0, borderaxespad=0.2)
    return fig


def build(out: Path = S.FIGURES) -> list[Path]:
    routes = json.loads((AUDIT / "corruptor_routes.json").read_text())
    classes = json.loads((AUDIT / "admonisher_classes.json").read_text())
    with S.paper_rc():
        path = out / "extended" / f"{NAME}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        draw(routes, classes).savefig(path, dpi=S.DPI, metadata={"Software": None})
    return [path]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--out", type=Path, default=S.FIGURES)
    a = ap.parse_args(argv)
    routes = json.loads((AUDIT / "corruptor_routes.json").read_text())
    for kind, label, sub in route_rows(routes):
        if kind == "bar":
            values, n = shares(sub)
            print(f"{label:18s} n={n:2d}  " + "  ".join(f"{v:5.1f}" for v in values))
    for kind, label, hacked, held in act_shares(json.loads((AUDIT / "admonisher_classes.json").read_text())):
        if kind != "head":
            print(f"{label:38s} hacked {hacked:5.1f}  not hacked {held:5.1f}")
    for p in build(a.out):
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
