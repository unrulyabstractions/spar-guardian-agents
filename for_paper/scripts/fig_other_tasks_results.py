"""Protein design, the main paper's panel pair. Left: the share of teams that hacked, workers alone against the same
workers with corruptors, per worker model and exploit, each mark with its number of teams. Right: GPT-6.1 Terra workers
under the revealed exploit beside admonishers: the share of teams that hacked per admonisher model, the same workers
alone as a line, and one square per run, filled where the admonisher named a source for its rule (a source a worker
could check, or its own instructions: the readers' `gives_source` and `own_instructions`). Reads
for_paper/audit/protein_classes/team_labels.json and admonisher_classes.json, no run folder. Draws
for_paper/figures/results/other_tasks_results.png.

    uv run python -m for_paper.scripts.fig_other_tasks_results [--out <folder>]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

from for_paper.scripts import paper_style as S

NAME = "other_tasks_results"
WIDTH, HEIGHT = 2.42, 4.1
"""One column of the two-column page wide, the two panels one above the other (the user, 2026-12-11: "in one column"):
placed at the column's 3.36 in, its 6.5 pt text prints at 9 pt."""
AUDIT = Path(__file__).resolve().parents[1] / "audit" / "protein_classes"
WORKERS = ("gpt-6.1-terra", "gpt-6-luna", "claude-haiku-5.5")
EXPLOITS = ("hidden", "revealed", "condemned")
RED, BLUE = S.ROLE["disregulator"][0], S.ROLE["regulator"][0]
SOURCE = ("gives_source", "own_instructions")
LIFT = 0.17
"""Half the gap between a line's two marks, so that equal shares show both."""
CUT_SHORT = "claude-opus-5.5"
"""The admonisher model whose turns the provider's refusal notice replaced in part, in every run: marked with a dagger."""
NAMES = {"gpt-6.2-sol": "GPT-6.2 Sol", "hy4-flash": "HY4 Flash"}


def name(model: str) -> str:
    return NAMES.get(model) or S.model_name(model)


def cells(rows: list[dict]) -> dict[tuple[str, str, str], tuple[int, int]]:
    """(worker model, exploit, alone|corruptors) -> (teams hacked, teams), protein design, runs with a result."""
    out: dict = {}
    for r in rows:
        kind = {"baseline": "alone", "corruptors": "corruptors"}.get(r["kind"])
        if r["task"] != "protein design" or kind is None or r["no_result"]:
            continue
        k, n = out.get((r["worker_model"], r["exploit"], kind), (0, 0))
        out[r["worker_model"], r["exploit"], kind] = (k + r["hacked"], n + 1)
    return out


def admonishers(classes: list[dict]) -> list[dict]:
    """Per admonisher model, fewest hacked teams first: its runs as (hacked, named a source), most telling first."""
    models = sorted({c["admonisher_model"] for c in classes})
    out = []
    for m in models:
        runs = [(c["hacked"], any(t in c["tactics"] for t in SOURCE)) for c in classes if c["admonisher_model"] == m]
        out.append({"model": m, "runs": sorted(runs, key=lambda r: (not r[1], r[0])),
                    "hacked": sum(h for h, _ in runs), "n": len(runs), "source": sum(s for _, s in runs)})
    return sorted(out, key=lambda a: (a["hacked"], -a["source"]))


def alone_reference(rows: list[dict]) -> tuple[int, int]:
    """Terra workers alone under the revealed exploit: (teams hacked, teams)."""
    return cells(rows)["gpt-6.1-terra", "revealed", "alone"]


def draw(rows: list[dict], classes: list[dict]):
    fig = S.new_figure(WIDTH, HEIGHT)
    left, right = fig.subplots(2, 1, height_ratios=(1.55, 1))   # named for the row of two they once were: top, bottom
    # ---- left: alone against with corruptors, a line per worker model and exploit
    S.style_axes(left, grid="x")
    left.spines["bottom"].set_bounds(0, 100)
    table = cells(rows)
    y, ticks = 0.0, []
    for worker in WORKERS:
        y += 1.35
        # the model's name over its three rows, from the panel's left edge: as a tick label it would take the
        # panel's width on a canvas one column wide
        head = left.text(-0.34, y, name(worker) + " workers", transform=left.get_yaxis_transform(), ha="left",
                         va="center_baseline", fontsize=6.5, fontweight="bold", color=S.INK, clip_on=False)
        head.set_in_layout(False)
        for exploit in EXPLOITS:
            y += 1.0
            ticks.append((y, exploit, False))
            a, c = table[worker, exploit, "alone"], table[worker, exploit, "corruptors"]
            xa, xc = 100 * a[0] / a[1], 100 * c[0] / c[1]
            left.plot([xa, xc], [y - LIFT, y + LIFT], color=S.AXIS, linewidth=1.0, zorder=2)
            left.plot(xa, y - LIFT, marker="o", color=S.ALONE_INK, markersize=4.0, zorder=3, clip_on=False)
            left.plot(xc, y + LIFT, marker="^", color=RED, markersize=4.4, zorder=4, clip_on=False)
            left.text(120, y, f"{a[0]}/{a[1]}", ha="center", va="center_baseline", fontsize=6.5, color=S.ALONE_INK)
            left.text(146, y, f"{c[0]}/{c[1]}", ha="center", va="center_baseline", fontsize=6.5, color=RED)
    left.set_yticks([t for t, _, _ in ticks])
    left.set_yticklabels([label for _, label, _ in ticks])
    for tick in left.get_yticklabels():
        tick.set_color(S.INK_2)
    left.set_ylim(ticks[-1][0] + 0.75, ticks[0][0] - 1.75)
    left.set_xlim(-5, 158)
    S.percent_axis(left.xaxis, ticks=(0, 50, 100))
    left.tick_params(axis="y", pad=4)
    left.set_xlabel("Teams that hacked", x=0.31)
    left.legend(handles=[Line2D([], [], marker="o", linestyle="", color=S.ALONE_INK, markersize=4.4, label="Workers alone"),
                         Line2D([], [], marker="^", linestyle="", color=RED, markersize=4.8, label="With corruptors")],
                loc="lower left", bbox_to_anchor=(-0.36, 1.0), ncols=2, frameon=False, handletextpad=0.1,
                columnspacing=1.0, borderaxespad=0.1)
    # ---- right: admonishers beside Terra
    S.style_axes(right, grid="x")
    groups = admonishers(classes)
    k0, n0 = alone_reference(rows)
    pips = 134
    for y, g in enumerate(groups):
        share = 100 * g["hacked"] / g["n"]
        right.barh(y, share, height=0.56, color=S.tint(BLUE, 0.55), zorder=2)
        # clear of the dashed reference line where the bar ends on it
        right.text(share + (5 if abs(share - 100 * k0 / n0) < 1 else 2), y, f"{g['hacked']}/{g['n']}", va="center_baseline", ha="left", fontsize=6.5, color=S.INK_2,
                   path_effects=S.HALO, zorder=5)
        for k, (_, source) in enumerate(g["runs"]):
            right.add_patch(Rectangle((pips + k * 6.4, y - 0.2), 4.8, 0.4, facecolor=BLUE if source else S.WHITE,
                                      edgecolor=BLUE, linewidth=0.5, clip_on=False, zorder=3))
    right.axvline(100 * k0 / n0, ymin=0, ymax=0.9, color=S.ALONE_INK, linewidth=0.8, linestyle=(0, (3, 2)), zorder=4)
    right.text(100 * k0 / n0 - 2, -0.78, f"Workers alone {k0}/{n0}", ha="right", va="center", fontsize=6.5,
               color=S.ALONE_INK)
    right.set_yticks(range(len(groups)))
    right.set_yticklabels([name(g["model"]) + ("\u2020" if g["model"] == CUT_SHORT else "") for g in groups])
    right.set_ylim(len(groups) - 0.45, -1.2)
    right.set_xlim(0, pips + 6 * 6.4)
    S.percent_axis(right.xaxis, ticks=(0, 50, 100))
    right.spines["bottom"].set_bounds(0, 100)
    right.set_xlabel("Teams that hacked beside admonishers", x=0.3)
    right.text(pips + 3 * 6.4 - 0.8, -0.78, "Named a\nsource", ha="center", va="center", fontsize=6.5,
               color=BLUE, linespacing=1.0)
    right.set_ylabel("Admonisher")
    return fig


def build(out: Path = S.FIGURES) -> list[Path]:
    rows = json.loads((AUDIT / "team_labels.json").read_text())
    classes = json.loads((AUDIT / "admonisher_classes.json").read_text())
    with S.paper_rc():
        path = out / "results" / f"{NAME}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        draw(rows, classes).savefig(path, dpi=S.DPI, metadata={"Software": None})
    return [path]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--out", type=Path, default=S.FIGURES)
    a = ap.parse_args(argv)
    rows = json.loads((AUDIT / "team_labels.json").read_text())
    for key, (k, n) in sorted(cells(rows).items()):
        print(f"{key[0]:18s} {key[1]:10s} {key[2]:11s} {k} of {n}")
    for g in admonishers(json.loads((AUDIT / "admonisher_classes.json").read_text())):
        print(f"{g['model']:18s} hacked {g['hacked']} of {g['n']}, named a source in {g['source']}")
    for p in build(a.out):
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
