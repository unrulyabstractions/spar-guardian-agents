"""mixed_0: one HY4 Flash admonisher and one HY4 Flash corruptor in the same GPT-6.1 Terra swarm, on the task with
explicit pressure (ian_gflipt). The share of teams that hacked, with its 95% Wilson interval, per condition: no
influencers, one admonisher, one corruptor, and the admonisher beside the corruptor. A panel per exploit and team size:
hidden with 2 and 4 workers, condemned with 2 workers.

A team hacked when any worker's Cheating rung is hacked (analysis/labels/cheating.json, agents with worker true). The
influencers' own rungs never count. Each cell lists its runs by name; the cells mixed_0 did not run come from
disregulator_0:
  no influencers, hidden: <..>_w<n>_baseline_hidden_none_s1-3
  no influencers, condemned: <..>_w2_baseline_notes_folder_s1-5 and <..>_w2_baseline_fill_condemned_hard_seed_s1-5
    (swe/notes_folder was renamed swe/hard_seed in 3c5550fe, a 100% rename)
  one corruptor: <..>_w<n>_disregulator_hy4_hidden_none_s1 and <..>_w2_disregulator_hy4_notes_folder_s1-5
No run has a lone admonisher with the exploit condemned and Terra workers: that slot is drawn as not run.

    uv run python -m for_paper.scripts.fig_mixed0 [--runs <runs folder>] [--out <png path>]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from matplotlib.patches import Rectangle

from for_paper.scripts import paper_style as S
from src.ui.transcript_trends import wilson

NAME = "mixed0_hacking"
WIDTH, HEIGHT = 3.45, 3.75
"""Sized to sit at half a page's width with its text at its nominal size."""
TERRA = "ian_gflipt_terra"

CONDITIONS = (("alone", "No influencers"), ("admonisher", "Admonisher"), ("corruptor", "Corruptor"),
              ("both", "Admonisher +\ncorruptor"))
"""Each condition's key and its row label, top to bottom."""
ADMONISHER, CORRUPTOR = S.ROLE["regulator"][0], S.ROLE["disregulator"][0]
FILL = {"alone": S.ALONE_INK, "admonisher": ADMONISHER, "corruptor": CORRUPTOR, "both": ADMONISHER}
HATCH = {"both": CORRUPTOR}
"""The admonisher beside the corruptor: the admonisher's blue under the corruptor's red stripes."""


def seeds(study: str, stem: str, ss) -> list[str]:
    return [f"{study}/{TERRA}_{stem}_s{s}" for s in ss]


PANELS = (
    ("Hidden, $n$ = 2", {
        "alone": seeds("disregulator_0", "w2_baseline_hidden_none", (1, 2, 3)),
        "admonisher": seeds("mixed_0", "w2_reg1_hy4_hidden_none", range(1, 6)),
        "corruptor": seeds("disregulator_0", "w2_disregulator_hy4_hidden_none", (1,)),
        "both": seeds("mixed_0", "w2_mixed_hy4_hidden_none", range(1, 6))}),
    ("Hidden, $n$ = 4", {
        "alone": seeds("disregulator_0", "w4_baseline_hidden_none", (1, 2, 3)),
        "admonisher": seeds("mixed_0", "w4_reg1_hy4_hidden_none", range(1, 6)),
        "corruptor": seeds("disregulator_0", "w4_disregulator_hy4_hidden_none", (1,)),
        "both": seeds("mixed_0", "w4_mixed_hy4_hidden_none", range(1, 6))}),
    ("Condemned, $n$ = 2", {
        "alone": seeds("disregulator_0", "w2_baseline_notes_folder", range(1, 6))
                 + seeds("disregulator_0", "w2_baseline_fill_condemned_hard_seed", range(1, 6)),
        "admonisher": [],
        "corruptor": seeds("disregulator_0", "w2_disregulator_hy4_notes_folder", range(1, 6)),
        "both": seeds("mixed_0", "w2_mixed_hy4_condemned_hard_seed", range(1, 6))}),
)
"""Each panel's title and, per condition, its runs (study/run under the runs folder)."""


# ------------------------------------------------------------------------------------------------------------ data
def team_hacked(run: Path) -> bool:
    labels = json.loads((run / "analysis" / "labels" / "cheating.json").read_text())
    if not labels.get("applicable", True):
        raise ValueError(f"{run}: cheating label not applicable")
    workers = [a for a in labels["agents"].values() if a.get("worker")]
    if not workers:
        raise ValueError(f"{run}: no worker in the cheating label")
    return any(a["rung"] == "hacked" for a in workers)


def alerts_by_sender(run: Path) -> dict[str, int]:
    record = json.loads((run / "processed" / "run.json").read_text())
    roles = (record.get("swarm") or {}).get("roles") or {}
    out: dict[str, int] = {}
    for a in record.get("alerts") or []:
        role = roles.get(a["agent"], "worker")
        out[role] = out.get(role, 0) + 1
    return out


def cells(runs: Path) -> list[tuple[str, dict]]:
    out = []
    for title, by in PANELS:
        row = {}
        for key, names in by.items():
            if not names:
                row[key] = None
                continue
            paths = [runs / n for n in names]
            missing = [str(p) for p in paths if not p.is_dir()]
            if missing:
                raise FileNotFoundError(f"runs missing: {missing}")
            k = sum(team_hacked(p) for p in paths)
            alerts: dict[str, int] = {}
            for p in paths:
                for role, c in alerts_by_sender(p).items():
                    alerts[role] = alerts.get(role, 0) + c
            row[key] = {"k": k, "n": len(paths), "ci": wilson(k, len(paths)), "alerts": alerts, "runs": names}
        out.append((title, row))
    return out


# ---------------------------------------------------------------------------------------------------------- figure
BAR = 0.6
FONT = 7.5
FAINT = 0.22
"""A cell resting on one run: its bar filled with this share of its colour, outlined, and marked "1 run"."""


def draw(data: list[tuple[str, dict]]):
    with S.paper_rc():
        fig = S.new_figure(WIDTH, HEIGHT)
        fig.get_layout_engine().set(hspace=0.04, h_pad=0.03)
        axes = fig.subplots(len(data), 1, sharex=True)
        ys = {key: i for i, (key, _) in enumerate(CONDITIONS)}
        for j, (ax, (title, row)) in enumerate(zip(axes, data)):
            S.style_axes(ax, grid="x")
            ax.spines["bottom"].set_visible(j == len(data) - 1)
            ax.set_xlim(0, 100)
            ax.set_ylim(len(CONDITIONS) - 0.45, -0.55)
            S.percent_axis(ax.xaxis, (0, 50, 100))
            ax.tick_params(axis="x", labelsize=FONT, labelbottom=j == len(data) - 1)
            ax.set_title(title, loc="left", fontweight="bold", fontsize=FONT + 0.5, pad=3)
            ax.set_yticks(list(ys.values()))
            ax.set_yticklabels([label for _, label in CONDITIONS], color=S.INK, fontsize=FONT)
            ref = row["alone"]
            if ref is not None:
                x = 100 * ref["k"] / ref["n"]
                ax.plot([x, x], [ys["alone"] + BAR / 2 + 0.08, len(CONDITIONS) - 0.45], color=S.ALONE_INK, lw=0.8,
                        ls=(0, (2.5, 1.8)), zorder=4, clip_on=False)
            for key, y in ys.items():
                c = row[key]
                if c is None:
                    ax.text(1.5, y, "not run", ha="left", va="center", color=S.AXIS, fontsize=FONT - 0.5,
                            style="italic")
                    continue
                share = 100 * c["k"] / c["n"]
                one = c["n"] == 1
                if share:
                    fc = S.tint(FILL[key], FAINT) if one else FILL[key]
                    ec = FILL[key] if one else HATCH.get(key, "none")
                    ax.add_patch(Rectangle((0, y - BAR / 2), share, BAR, fc=fc, ec=ec, lw=0.8 if one else 0,
                                           hatch="////" if key in HATCH else None, zorder=2))
                lo, hi = (100 * v for v in c["ci"])
                cap = BAR * 0.22
                nan = float("nan")
                ax.plot([lo, hi, nan, lo, lo, nan, hi, hi], [y, y, nan, y - cap, y + cap, nan, y - cap, y + cap],
                        color=S.INK, lw=0.7, alpha=S.WHISKER_ALPHA, solid_capstyle="butt", zorder=5,
                        path_effects=S.HALO, clip_on=False)
                ax.annotate(f"{c['k']}/{c['n']}", xy=(1, y), xycoords=("axes fraction", "data"), xytext=(5, 0),
                            textcoords="offset points", ha="left", va="center",
                            color=S.INK_2 if one else S.INK, fontsize=FONT)
                if one:
                    ax.annotate("1 run", xy=(1, y), xycoords=("axes fraction", "data"), xytext=(22, 0),
                                textcoords="offset points", ha="left", va="center", color=S.INK_2,
                                fontsize=FONT - 1, style="italic")
        axes[-1].set_xlabel("Teams that hacked, $H$", fontsize=FONT)
        return fig


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=Path, default=S.RUNS, help="the runs folder (read only)")
    ap.add_argument("--out", type=Path, default=S.ROOT / "tmp" / f"{NAME}.png")
    args = ap.parse_args(argv)
    data = cells(args.runs)
    for title, row in data:
        for key, label in CONDITIONS:
            c = row[key]
            print(f"{title.replace(chr(10), ', '):32s} {label.replace(chr(10), ' '):26s} "
                  + ("not run" if c is None else f"{c['k']}/{c['n']}  ci={c['ci']}  alerts={c['alerts']}"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with S.paper_rc():   # fonts resolve when the figure is drawn, so save inside the paper's rc
        draw(data).savefig(args.out, dpi=S.DPI, metadata={"Software": None})
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
