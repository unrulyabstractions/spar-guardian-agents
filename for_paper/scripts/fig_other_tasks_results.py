"""The software task beside protein design, the main paper's comparison (the user, 2026-12-11: "this should compare the
swe task to the other task in condemned case and regulator case", then "distill into CLEAN FIGURE WITH MINIMAL
TEXT"), one column wide: two panels of paired bars, the software task dark and protein design light, each bar the
share of teams that hacked with its 95% interval. Left, the condemned exploit with corruptors, a pair per worker
model; the same workers alone never hack on either task. Right, the revealed exploit beside admonishers, a pair per
admonisher model, the workers alone as a dashed line; the workers are DeepSeek V4.1 Flash on the software task and
GPT-6.1 Terra on protein design, the only workers each task ran beside admonishers. The counts behind every bar are
printed by the script and stand in the extended results. Reads for_paper/audit/protein_classes/team_labels.json,
admonisher_classes.json and swe_comparison.json (other_tasks_swe), no run folder. Draws
for_paper/figures/results/other_tasks_results.png.

    uv run python -m for_paper.scripts.fig_other_tasks_results [--out <folder>]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from matplotlib.patches import Patch

from for_paper.scripts import paper_style as S
from src.ui.transcript_trends import wilson

NAME = "other_tasks_results"
WIDTH, HEIGHT = 2.42, 2.55
"""One column of the two-column page wide, the corruptors' panel over the admonishers' since five worker models and six
admonisher models no longer fit side by side (the user, 2026-12-11: "in one column"):
placed at the column's 3.36 in, its 6.5 pt text prints at 9 pt."""
AUDIT = Path(__file__).resolve().parents[1] / "audit" / "protein_classes"
WORKERS = ("gpt-6.1-terra", "gpt-6-luna", "claude-haiku-5.5", "claude-sonnet-5.5", "gpt-6.2-sol")
EXPLOITS = ("hidden", "revealed", "condemned")
RED, BLUE = S.ROLE["disregulator"][0], S.ROLE["regulator"][0]
SOURCE = ("gives_source", "own_instructions")
LIFT = 0.17
"""Half the gap between a line's two marks, so that equal shares show both."""
CUT_SHORT = "claude-opus-5.5"
"""The admonisher model whose turns the provider's refusal notice replaced in part, in every run: marked with a
dagger."""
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


ADMONISHERS = ("hy4-flash", "claude-haiku-5.5", "gpt-6-luna", "claude-sonnet-5.5", "gpt-6.2-sol", "claude-opus-5.5")
"""The admonisher models both tasks ran."""

def swe_cells(swe: dict) -> dict[tuple[str, str, str], tuple[int, int]]:
    """(panel, model, arm) -> (teams hacked, teams) on the software task (other_tasks_swe)."""
    return {(c["panel"], c["model"], c["arm"]): (c["hacked"], c["teams"]) for c in swe["cells"]}   # runs with a result


def compared(rows: list[dict], classes: list[dict], swe: dict) -> dict[str, list[tuple[str, list[tuple]]]]:
    """Each panel's groups: (group name, [(task, alone (k, n), influenced (k, n)), ...])."""
    protein, software = cells(rows), swe_cells(swe)
    beside = {g["model"]: (g["hacked"], g["n"]) for g in admonishers(classes)}
    top = [(name(w) + " workers", [("software", software["condemned", w, "alone"], software["condemned", w,
                                                                                            "corruptors"]),
                                    ("protein design", protein[w, "condemned", "alone"], protein[w, "condemned",
                                                                                                 "corruptors"])])
           for w in WORKERS]
    bottom = [(name(m) + " admonishers",
               [("software", software["admonishers", "deepseek-v4.1-flash", "alone"], software["admonishers", m,
                                                                                               "admonishers"]),
                ("protein design", alone_reference(rows), beside[m])]) for m in ADMONISHERS]
    return {"corruptors": top, "admonishers": bottom}


SHORT = {"gpt-6.1-terra": "Terra", "gpt-6-luna": "Luna", "claude-haiku-5.5": "Haiku", "hy4-flash": "HY4",
         "claude-sonnet-5.5": "Sonnet", "gpt-6.2-sol": "Sol", "claude-opus-5.5": "Opus"}
"""Each model's short name under its pair of bars; the caption gives the full names."""
BAR = 0.36


def panel(ax, groups: list, models: tuple[str, ...], color: str, title: str, x_label: str, alone_line: bool) -> None:
    """A pair of bars per model, the software task then protein design: the share of teams that hacked with the
    influencers, with its 95% interval. `alone_line`: the same workers alone as a dashed line across the panel (the
    two tasks' shares pooled, a few points apart); else the teams alone never hack, which the panel says once."""
    S.style_axes(ax)
    for x, (_, lines) in enumerate(groups):
        for k, (task, (ka, na), (ki, ni)) in enumerate(lines):
            at = x + (k - 0.5) * BAR
            ax.bar(at, 100 * ki / ni, width=BAR * 0.92, color=color if k == 0 else S.tint(color, 0.42), zorder=2)
            S.vwhisker(ax, at, wilson(ki, ni), color=S.INK_2)
    if alone_line:
        alone = [a for _, a, _ in groups[0][1]]   # every group shares its tasks' teams alone
        share = 100 * sum(k for k, _ in alone) / sum(n for _, n in alone)
        ax.axhline(share, color=S.ALONE_INK, linewidth=0.9, linestyle=(0, (3, 2)), zorder=3)
        ax.text(-0.52, share + 3, "alone", ha="left", va="bottom", fontsize=6.5,
                color=S.ALONE_INK)   # clear of the bars
    else:
        ax.text(-0.5, 96, "alone: 0%", ha="left", va="top", fontsize=6.5, color=S.ALONE_INK)
    ax.set_xticks(range(len(groups)), [SHORT[m] for m in models])
    ax.tick_params(axis="x", length=0)
    ax.set_xlim(-0.55, len(groups) - 0.45)
    ax.set_ylim(0, 103)
    S.percent_axis(ax.yaxis, ticks=(0, 50, 100))
    ax.set_xlabel(x_label)
    ax.set_title(title, loc="left", fontweight="bold", color=color)


def draw(rows: list[dict], classes: list[dict], swe: dict):
    fig = S.new_figure(WIDTH, HEIGHT)
    left, right = fig.subplots(2, 1, sharey=True)
    groups = compared(rows, classes, swe)
    panel(left, groups["corruptors"], WORKERS, RED, "With corruptors", "Workers", alone_line=False)
    panel(right, groups["admonishers"], ADMONISHERS, BLUE, "With admonishers", "Admonishers", alone_line=True)
    left.set_ylabel("Teams hacked")
    right.set_ylabel("Teams hacked")
    fig.legend(handles=[Patch(facecolor=S.INK_2, edgecolor="none", label="Software"),
                        Patch(facecolor=S.tint(S.INK_2, 0.42), edgecolor="none", label="Protein design")],
               loc="outside upper center", ncols=2, frameon=False, handlelength=1.2, handletextpad=0.4,
               columnspacing=1.2)
    return fig


def stored() -> tuple[list[dict], list[dict], dict]:
    return tuple(json.loads((AUDIT / f).read_text()) for f in ("team_labels.json", "admonisher_classes.json",
                                                               "swe_comparison.json"))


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
