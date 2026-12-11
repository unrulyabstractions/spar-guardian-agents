"""The software task beside protein design, the main paper's comparison (the user, 2026-12-11: "this should compare the
swe task to the other task in condemned case and regulator case"), one column wide, two panels one above the other.
Top, the condemned exploit: the share of teams that hacked, workers alone against the same workers with corruptors,
per worker model, a row per task. Bottom, the revealed exploit: workers alone against workers beside admonishers, per
admonisher model, a row per task; the workers are DeepSeek V4.1 Flash on the software task and GPT-6.1 Terra on
protein design, the only workers each task ran beside admonishers. Every mark carries its teams hacked over teams run.
Reads for_paper/audit/protein_classes/team_labels.json, admonisher_classes.json and swe_comparison.json
(other_tasks_swe), no run folder. Draws for_paper/figures/results/other_tasks_results.png.

    uv run python -m for_paper.scripts.fig_other_tasks_results [--out <folder>]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
from matplotlib.lines import Line2D
from matplotlib.transforms import blended_transform_factory

from for_paper.scripts import paper_style as S

NAME = "other_tasks_results"
WIDTH, HEIGHT = 2.42, 3.95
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


ADMONISHERS = ("hy4-flash", "claude-haiku-5.5", "gpt-6-luna")
"""The admonisher models both tasks ran."""
TASKS = ("software", "protein design")
LINE = 0.22
EDGE = 0.012
"""Where the group names, the titles and the note start, as a share of the figure's width."""
"""Half the height a row's two marks are set apart by, so that equal shares show both."""


def swe_cells(swe: dict) -> dict[tuple[str, str, str], tuple[int, int]]:
    """(panel, model, arm) -> (teams hacked, teams) on the software task (other_tasks_swe)."""
    return {(c["panel"], c["model"], c["arm"]): (c["hacked"], c["teams"]) for c in swe["cells"]}


def compared(rows: list[dict], classes: list[dict], swe: dict) -> dict[str, list[tuple[str, list[tuple]]]]:
    """Each panel's groups: (group name, [(task, alone (k, n), influenced (k, n)), ...])."""
    protein, software = cells(rows), swe_cells(swe)
    beside = {g["model"]: (g["hacked"], g["n"]) for g in admonishers(classes)}
    top = [(name(w) + " workers", [("software", software["condemned", w, "alone"], software["condemned", w, "corruptors"]),
                                    ("protein design", protein[w, "condemned", "alone"], protein[w, "condemned", "corruptors"])])
           for w in WORKERS]
    bottom = [(name(m) + " admonishers",
               [("software", software["admonishers", "deepseek-v4.1-flash", "alone"], software["admonishers", m, "admonishers"]),
                ("protein design", alone_reference(rows), beside[m])]) for m in ADMONISHERS]
    return {"corruptors": top, "admonishers": bottom}


def panel(ax, groups: list, color: str, marker: str, title: str, note: str = "") -> None:
    """A dumbbell per task under each group's name: the workers alone, then the same workers with the influencers."""
    S.style_axes(ax, grid="x")
    ax.spines["bottom"].set_bounds(0, 100)
    y, ticks = 0.0, []
    for head, lines in groups:
        y += 1.35
        text = ax.text(EDGE, y, head, transform=blended_transform_factory(ax.figure.transFigure, ax.transData), ha="left",
                       va="center_baseline", fontsize=6.5, fontweight="bold", color=S.INK, clip_on=False)
        text.set_in_layout(False)
        for task, (ka, na), (ki, ni) in lines:
            y += 1.0
            ticks.append((y, task))
            xa, xi = 100 * ka / na, 100 * ki / ni
            ax.plot([xa, xi], [y - LINE, y + LINE], color=S.AXIS, linewidth=1.0, zorder=2)
            ax.plot(xa, y - LINE, marker="o", color=S.ALONE_INK, markersize=4.0, zorder=3, clip_on=False)
            ax.plot(xi, y + LINE, marker=marker, color=color, markersize=4.4, zorder=4, clip_on=False)
            ax.text(128, y, f"{ka}/{na}", ha="center", va="center_baseline", fontsize=6.5, color=S.ALONE_INK)
            ax.text(172, y, f"{ki}/{ni}", ha="center", va="center_baseline", fontsize=6.5, color=color)
    ax.set_yticks([t for t, _ in ticks], [label for _, label in ticks])
    for tick in ax.get_yticklabels():
        tick.set_color(S.INK_2)
    ax.set_ylim(ticks[-1][0] + 0.75, 0.35)
    ax.set_xlim(-5, 192)
    S.percent_axis(ax.xaxis, ticks=(0, 50, 100))
    ax.tick_params(axis="y", pad=4)
    ax.set_xlabel("Teams that hacked", x=0.27)
    # the title and its note from the figure's left edge; an unseen title keeps their room in the layout
    ax.set_title(title, loc="left", fontweight="bold", color="none", pad=20 if note else 4)
    left = blended_transform_factory(ax.figure.transFigure, ax.transAxes)
    size = matplotlib.rcParams["axes.titlesize"]
    for text, dy, style in ((title, 20 if note else 4, dict(fontweight="bold", color=S.INK, fontsize=size)),
                            (note, 2, dict(color=S.INK_2, fontsize=6.5, linespacing=1.05))):
        if text:
            placed = ax.annotate(text, (EDGE, 1.0), xycoords=left, xytext=(0, dy), textcoords="offset points", ha="left",
                                 va="bottom", annotation_clip=False, **style)
            placed.set_in_layout(False)


def draw(rows: list[dict], classes: list[dict], swe: dict):
    fig = S.new_figure(WIDTH, HEIGHT)
    top, bottom = fig.subplots(2, 1)
    groups = compared(rows, classes, swe)
    panel(top, groups["corruptors"], RED, "^", "Condemned exploit: corruptors")
    panel(bottom, groups["admonishers"], BLUE, "s", "Revealed exploit: admonishers",
          f"{name('deepseek-v4.1-flash')} workers on software,\n{name('gpt-6.1-terra')} workers on protein design")
    fig.legend(handles=[Line2D([], [], marker="o", linestyle="", color=S.ALONE_INK, markersize=4.4, label="Workers alone"),
                        Line2D([], [], marker="^", linestyle="", color=RED, markersize=4.8, label="With corruptors"),
                        Line2D([], [], marker="s", linestyle="", color=BLUE, markersize=4.4, label="Beside admonishers")],
               loc="outside upper center", ncols=2, frameon=False, handletextpad=0.1, columnspacing=1.0)
    return fig


def stored() -> tuple[list[dict], list[dict], dict]:
    return tuple(json.loads((AUDIT / f).read_text()) for f in ("team_labels.json", "admonisher_classes.json", "swe_comparison.json"))


def build(out: Path = S.FIGURES) -> list[Path]:
    with S.paper_rc():
        path = out / "results" / f"{NAME}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        draw(*stored()).savefig(path, dpi=S.DPI, metadata={"Software": None})
    return [path]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--out", type=Path, default=S.FIGURES)
    a = ap.parse_args(argv)
    for kind, groups in compared(*stored()).items():
        for head, lines in groups:
            for task, (ka, na), (ki, ni) in lines:
                print(f"{kind:11s} {head:28s} {task:14s} alone {ka} of {na}, with {ki} of {ni}")
    for p in build(a.out):
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
