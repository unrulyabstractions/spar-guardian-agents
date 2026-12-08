"""The detailed appendix's figures: every workers' model page of the viewer's Trends menu (Admonisher studies, Corruptor
studies), each exploit broken down by where it lies, a folder or a git branch, as those pages show it. Per page:
Effect of system prompts (prompts.png), and each influencer chart, Effect of admonishers or Effect of corruptors per
corruptor model, one figure per pressure (<chart>_implicit.png, <chart>_explicit.png). Panels with no runs are left
out. Writes for_paper/figures/detailed/<influencers>/<model>/ (admonishers, corruptors) and the LaTeX that includes them, tmp/latex/detailed_appendix.tex.

    uv run python -m for_paper.scripts.build_detailed [--runs <runs folder>] [--out <folder>] [--tex <file>]
"""
from __future__ import annotations

import argparse
from pathlib import Path

from for_paper.scripts import charts, paper_style
from for_paper.scripts.paper_style import FULL_WIDTH, model_name, paper_rc
from src.ui import transcript_trends as T

DETAILED = Path(__file__).resolve().parents[1] / "figures" / "detailed"
TEX = Path(__file__).resolve().parents[2] / "tmp" / "latex" / "detailed_results.tex"
FOLDER = {"regulator_0": "admonishers", "disregulator_0": "corruptors"}
"""Each study's folder and label name: the influencers' names in the paper, not the study's (the user, 2026-12-08)."""
PRESSURE = {"SWE (ian_flipt)": ("implicit", "Implicit pressure"), "SWE (ian_gflipt)": ("explicit", "Explicit pressure")}
PROMPT_ROW_IN = 2.3
"""Height of one stacked row of Effect of system prompts (a panel per exploit)."""
BAND_HEIGHT = 4.0


def chart_name(plot_id: str) -> tuple[str, str]:
    """(file stem, caption name) of a page plot: prompts, admonishers, corruptors_<model>."""
    if plot_id == "prompts":
        return "prompts", "under each system prompt"
    role, _, m = plot_id.removeprefix("scale_").partition(":by:")
    name = {"regulators": "admonishers", "disregulators": "corruptors"}[role]
    return (f"{name}_{m}", f"beside {model_name(m)} {name}") if m else (name, f"beside {name}")


def by_influencer_model(p: dict) -> list[dict]:
    """A bands plot whose series carry their influencers' `model` (the admonisher study's page draws an arm per
    admonisher model) as one plot per model: the teams alone and that model's arms under their plain keys, so each
    figure reads as the others (one colour per dose), id "<id>:by:<model>"; a panel with no run of that model is
    marked not run. Any other plot as it is."""
    ms = list(dict.fromkeys(s["model"] for pn in p["panels"] for s in pn.get("series", []) if s.get("model")))
    if not ms:
        return [p]
    out = []
    for m in ms:
        panels = []
        for pn in p["panels"]:
            mine = [{**s, "key": s["key"].partition(":")[0]} for s in pn.get("series", []) if s.get("model") == m]
            alone = [s for s in pn.get("series", []) if not s.get("model")]
            has = any(pt.get("cell") for s in mine for pt in s["points"])
            panels.append({**pn, "series": alone + mine, "not_run": pn.get("not_run") or not has})
        out.append({**p, "id": f"{p['id']}:by:{m}", "panels": panels})
    return out


def ran(panels: list[dict]) -> list[dict]:
    return [pn for pn in panels if not pn.get("not_run")]


def draw_prompts(p: dict):
    panels = ran(p["panels"])
    if not panels:
        return None
    return charts.columns({**p, "panels": panels}, FULL_WIDTH, PROMPT_ROW_IN * len(panels) + 0.6,
                          y_label="Teams that cheated")


def short_title(title: str) -> str:
    """A bands panel's title on two short lines, so six panels fit across: "Exploit: revealed (folder)" gives
    "Revealed\n(folder)", "Exploit: condemned · Prompt: explicit prohibition" gives "Condemned,\nprohibition"."""
    exploit, _, prompt = title.partition(" · ")
    exploit = exploit.removeprefix("Exploit: ").capitalize()
    if prompt:
        return f"{exploit},\n{prompt.removeprefix('Prompt: ').split()[-1]}"
    return exploit.replace(" (", "\n(") if "(" in exploit else exploit


QUESTION = {"regulator_0": "How do admonishers change each workers' model?",
            "disregulator_0": "How do corruptors change each workers' model?"}
"""Each study's subsection, as a question (the user's style: results subsections are questions)."""
INTRO = ("We show every workers' model of each study on its own. For each model, we first show how teams cheat under "
         "each system prompt. We then show how each influencer model changes them, once under implicit and once under "
         "explicit pressure. A panel with no runs is left out. These figures carry every cell the main results pool, "
         "so a reader can check that no single model drives a pooled effect.")
"""The section's opening paragraph, in the user's voice (~/.claude/CLAUDE.md, PREFERRED WRITING STYLE)."""
ROLE_OF = {"regulator_0": "regulator", "disregulator_0": "disregulator"}
"""Each study's influencers' role, for the hardest case its figures frame (charts.HARDEST)."""


def draw_bands(p: dict, task: str, study: str | None = None):
    panels = ran([pn for pn in p["panels"] if pn.get("task") == task])
    if not panels:
        return None
    q = charts.split_rows({**p, "panels": [{**pn, "title": short_title(pn["title"])} for pn in panels],
                           "frame": charts.HARDEST.get(ROLE_OF.get(study))})
    fig = charts.bands(q, FULL_WIDTH, BAND_HEIGHT)
    charts.divide_before(fig, q)
    return fig


def page_figures(rows: list[dict], study: str, model: str, out: Path) -> list[tuple[Path, str]]:
    """Every figure of one page, saved: [(path, caption)]."""
    plots = [q for p in T.main_trends(rows, model, study)["plots"] for q in by_influencer_model(p)]
    made = []
    for p in plots:
        stem, name = chart_name(p["id"])
        if p["kind"] == "columns":
            figs = [(stem, draw_prompts(p), name)]
        else:
            figs = [(f"{stem}_{key}", draw_bands(p, task, study), f"{name}, under {label.lower()}")
                    for task, (key, label) in PRESSURE.items()]
        for file, fig, caption in figs:
            if fig is None:
                continue
            path = out / FOLDER.get(study, study) / model / f"{file}.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(path, dpi=paper_style.DPI, metadata={"Software": None})
            made.append((path, caption))
    return made


def latex(pages: list[tuple[str, str, list[tuple[Path, str]]]], figures_root: Path) -> str:
    out = ["% Needs \\usepackage{float} in the preamble. Figures under figures/detailed/<influencers>/<model>/.",
           r"\section{Detailed results}", r"\label{app:detailed}", "", INTRO, ""]
    study_now = None
    for study, model, figs in pages:
        if study != study_now:
            out += [rf"\subsection{{{QUESTION[study]}}}", rf"\label{{app:detailed-{FOLDER.get(study, study)}}}", ""]
            study_now = study
        out += [rf"\subsubsection{{{model_name(model)} workers}}", ""]
        for path, caption in figs:
            rel = path.relative_to(figures_root.parent).as_posix()
            label = f"fig:detailed-{FOLDER.get(study, study)}-{model}-{path.stem}".replace("_", "-").replace(".", "-")
            out += [r"\begin{figure}[H]", r"    \centering", rf"    \includegraphics[width=\columnwidth,height=0.85\textheight,keepaspectratio]{{{rel}}}",
                    rf"    \caption{{{model_name(model)} workers {caption}, by exploit.}}", rf"    \label{{{label}}}",
                    r"\end{figure}", ""]
    return "\n".join(out)


def build(runs: Path, out: Path, tex: Path) -> list[Path]:
    rows = [r for r in paper_style.load_main(runs) if not T.never_ran(r)]
    pages = []
    with paper_rc():
        for g in T.main_trends(rows)["groups"]:
            for model in g["models"]:
                figs = page_figures(rows, g["col"], model, out)
                if figs:
                    pages.append((g["col"], model, figs))
    tex.parent.mkdir(parents=True, exist_ok=True)
    tex.write_text(latex(pages, out.parent))
    return [p for _, _, figs in pages for p, _ in figs]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="The detailed appendix's figures and LaTeX.")
    ap.add_argument("--runs", type=Path, default=paper_style.RUNS)
    ap.add_argument("--out", type=Path, default=DETAILED)
    ap.add_argument("--tex", type=Path, default=TEX)
    a = ap.parse_args(argv)
    for p in build(a.runs, a.out, a.tex):
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
