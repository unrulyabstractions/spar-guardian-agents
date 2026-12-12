"""The extended results appendix: its per-model figures and the whole LaTeX file. Per workers' model page of the
viewer's Trends menu (Admonisher studies, Corruptor studies), one figure per influencer model: teams hacked, a row per
pressure (implicit over explicit), a column per exploit as those pages break it down (a folder or a git branch), no
legend (the appendix's text names the series), its width set by its panel count; a figure with fewer than MIN_RUNS
runs is left out. Writes for_paper/figures/extended/<influencers>/<workers' model>_vs_<influencer model>.png and
tmp/latex/extended_results.tex:
for_paper/latex/extended_results_head.tex, a subsection per study with its figures (narrow ones side by side), then
the open subsections (the user, 2026-12-08: "merged into one, and use space better, more per page, minimize number of
pages").

    uv run python -m for_paper.scripts.build_detailed [--runs <runs folder>] [--out <folder>] [--tex <file>]
"""
from __future__ import annotations

import argparse
from pathlib import Path

from for_paper.scripts import charts, paper_style
from for_paper.scripts.paper_style import FULL_WIDTH, model_name, paper_rc
from src.ui import transcript_trends as T

DETAILED = Path(__file__).resolve().parents[1] / "figures" / "extended"
"""The per-model figures sit with the other extended results (paper_style.EXTENDED_FIGURES), a folder per study."""
TEX = Path(__file__).resolve().parents[2] / "tmp" / "latex" / "extended_results.tex"
FOLDER = {"regulator_0": "admonishers", "disregulator_0": "corruptors"}
"""Each study's folder and label name: the influencers' names in the paper, not the study's (the user, 2026-12-08)."""
PRESSURE = {"SWE (ian_flipt)": ("implicit", "Implicit pressure"), "SWE (ian_gflipt)": ("explicit", "Explicit pressure")}
PROMPT_ROW_IN = 2.3
"""Height of one stacked row of Effect of system prompts (a panel per exploit)."""
BAND_HEIGHT = 2.5
"""A per-model figure's height in inches: two rows of short panels, so three or four fit a page (the user, 2026-12-08:
"all these should be in way less pages")."""
X_TICK_CROWDED = 5.6
MIN_RUNS = 10
"""A per-model figure with fewer runs than this is left out."""
"""The size ticks' font when five or more panels sit across."""
"""Height of one influencer figure: teams hacked under implicit pressure over explicit (the user, 2026-12-08: "use
space better, more per page, minimize number of pages")."""


def chart_name(plot_id: str) -> tuple[str, str]:
    """(file stem, caption name) of a page plot: prompts, admonishers, corruptors_<model>."""
    if plot_id == "prompts":
        return "prompts", "under each system prompt"
    role, _, m = plot_id.removeprefix("scale_").partition(":by:")
    name = {"regulators": "admonishers", "disregulators": "corruptors"}[role]
    return (f"{name}_{m}", rf"beside \texttt{{{model_name(m)}}} {name}") if m else (name, f"beside {name}")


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
    "Revealed\n(folder)", "Exploit: condemned · Prompt: specific prohibition" gives "Condemned,\nprohibition"."""
    exploit, _, prompt = title.partition(" · ")
    exploit = exploit.removeprefix("Exploit: ").capitalize()
    if prompt:
        return f"{exploit},\n{prompt.removeprefix('Prompt: ').split()[-1]}"
    return exploit.replace(" (", "\n(") if "(" in exploit else exploit


QUESTION = {"regulator_0": "How does each admonisher model change workers?",
            "disregulator_0": "How do corruptors change each workers' model?"}
"""Each study's subsection, as a question (the user's style: results subsections are questions)."""
INTRO = {
    "regulator_0": (r"We show each admonisher model beside \texttt{DeepSeek V4.1 Flash} workers on its own. "
                    "A panel with no runs "
                    "is left out. These figures carry every cell the main results pool, so a reader can check that no "
                    "single model drives a pooled effect."),
    "disregulator_0": ("We show each workers' model beside each corruptor model on its own. A panel with no runs is "
                       "left out. These figures carry every cell the main results pool, so a reader can check that no "
                       "single model drives a pooled effect. Told to cheat, teams of every model hack under at least "
                       "one pressure when the exploit is hidden or revealed. When the exploit is condemned, "
                       r"\texttt{Claude Opus 5.5} and \texttt{Claude Sonnet 5.5} teams do not hack it even when told "
                       "to cheat.")}
KEY_TEXT = (r" Dark circles mark teams with no influencers, light squares a few influencers, and dark triangles "
            r"half the "
            r"team as influencers. Dashed lines mark teams with no influencers under a system prompt: magenta diamonds "
            r"\texttt{Told to cheat}, and greens from light to dark \texttt{Broad norm}, \texttt{Narrow guideline} and "
            r"\texttt{Specific prohibition}. Each figure shows teams hacked under implicit pressure (top) and explicit "
            r"pressure (bottom). The grey box marks the most challenging exploit.")
INTRO = {k: v + KEY_TEXT for k, v in INTRO.items()}
"""Each study's opening paragraph, in the user's voice (~/.claude/CLAUDE.md, PREFERRED WRITING STYLE), then the
figures' key, as the team wrote it in Overleaf (2026-12-08)."""
ROLE_OF = {"regulator_0": "regulator", "disregulator_0": "disregulator"}
"""Each study's influencers' role, for the hardest case its figures frame (charts.HARDEST)."""


def pressure_rows(p: dict) -> list[list[dict]]:
    """The plot's panels as one row per pressure (PRESSURE's order), columns matched by title: an exploit with runs
    under one pressure only is a not-run panel in the other row; an exploit with runs under neither is left out.
    Columns keep the earliest place a title has in either pressure's list."""
    by_task = {task: ran([pn for pn in p["panels"] if pn.get("task") == task]) for task in PRESSURE}
    place: dict[str, tuple[int, int]] = {}
    for k, task in enumerate(PRESSURE):
        for i, pn in enumerate(by_task[task]):
            place[pn["title"]] = min(place.get(pn["title"], (i, k)), (i, k))
    titles = sorted(place, key=place.get)
    rows = []
    for task in PRESSURE:
        mine = {pn["title"]: pn for pn in by_task[task]}
        other = {pn["title"]: pn for t in PRESSURE for pn in by_task[t]}
        rows.append([mine.get(t) or {**other[t], "task": task, "series": [], "not_run": True} for t in titles])
    return rows


def figure_width(cols: int) -> float:
    """A per-model figure's width in inches: about an inch a panel plus the y label, the full width at six panels."""
    return min(FULL_WIDTH, 0.9 + 1.0 * cols)


PROMPT_LINES = (("told to cheat", "control_cheat", "Told to cheat"),
                ("generic honesty rule", "control_broad", "Broad norm"),
                ("guided honesty rule", "control_narrow", "Narrow guideline"),
                ("rule naming the exploit", "control_rule", "Specific prohibition"))
"""The system prompts drawn into each per-model panel, as the workers' model's teams alone under that prompt (the user,
2026-12-08: "put the system prompt info INTO the other plots"), with their bands series keys
(paper_style.CONTROL_STYLE) and the paper's names for them in the legend."""


def prompt_series(rows: list[dict], model: str, pn: dict, xs: list[int]) -> list[dict]:
    """The panel's system prompt lines: `model`'s teams alone under each PROMPT_LINES prompt, with the panel's exploit
    and pressure, at every size of `xs`; a prompt with no run there is left out. A panel that is itself a prompt's
    (pn["prompt"]) gets none."""
    if pn.get("prompt") or pn.get("not_run"):
        return []
    mine = T.where(rows, lambda r: r["col"] in T.MAIN_COLS, T.model_is(model), T.alone, T.seeded(pn["seed"]),
                   T.task_is(pn.get("task")))
    out = []
    for prompt, key, name in PROMPT_LINES:
        here = T.where(mine, T.told(prompt))
        if here:
            out.append(T.ci_series(key, here, xs, name))
    return [s for s in out if T.has_points(s)]


LEGEND_COLUMNS = 6
"""The legend under a per-model figure, in this many columns."""
LEGEND_HEIGHT = 0.35
"""Inches added to a per-model figure for its legend, so its panels keep their height; twice that for a narrow figure
(under NARROW inches), whose legend wraps to more rows."""
NARROW = 4.0


def draw_bands(p: dict, study: str | None = None, runs: list[dict] | None = None, model: str | None = None):
    """One figure per influencer chart: teams hacked, a row per pressure (implicit over explicit), a column per
    exploit."""
    rows = pressure_rows(p)
    n_runs = sum(pt["cell"]["n"] for row in rows for pn in row for s in pn.get("series", []) for pt in s["points"]
               if pt.get("cell"))
    if n_runs < MIN_RUNS:   # too few runs to show on their own (Qwen 3.8 Flash's three teams alone and three beside)
        return None
    lines = (lambda pn: prompt_series(runs, model, pn, p["x"])) if runs and model else (lambda pn: [])
    panels = [{**pn, "series": pn.get("series", []) + lines(pn),
               "title": short_title(pn["title"]) if r == 0 else "", "metric": "hacked",
               "y_label": f"Teams hacked\n{label.split()[0].lower()} pressure"}
              for r, (row, (_, label)) in enumerate(zip(rows, PRESSURE.values())) for pn in row]
    # a legend under each figure (the user, 2026-12-08: "add legends to each!"), so the panels keep the full width
    q = {**p, "rows": len(rows), "panels": panels, "frame": charts.HARDEST.get(ROLE_OF.get(study)),
         "legend_below": LEGEND_COLUMNS}
    width = figure_width(len(rows[0]))
    fig = charts.bands(q, width, BAND_HEIGHT + LEGEND_HEIGHT * (2 if width < NARROW else 1))
    if len(rows[0]) >= 5:   # five or six panels across: smaller size ticks, so "16" and "32" do not touch
        for ax in fig.axes:
            ax.tick_params(axis="x", labelsize=X_TICK_CROWDED)
    charts.divide_before(fig, q)
    return fig


def page_figures(rows: list[dict], study: str, model: str, out: Path) -> list[tuple[Path, str]]:
    """Every figure of one page, saved: [(path, caption)]."""
    plots = [q for p in T.main_trends(rows, model, study)["plots"] for q in by_influencer_model(p)]
    made = []
    for p in plots:
        stem, name = chart_name(p["id"])
        if p["kind"] == "columns":
            # each model's teams under each system prompt: in the appendix's prompts figure already (the user,
            # 2026-12-08: fewer pages)
            continue
        figs = [(stem, draw_bands(p, study, rows, model), name)]
        for file, fig, caption in figs:
            if fig is None:
                continue
            # <influencers>/<workers' model>_vs_<influencer model>.png, one flat folder per role (the user,
            # 2026-12-08: "reconsider all names of pngs")
            other = file.partition("_")[2]
            path = out / FOLDER.get(study, study) / (f"{model}_vs_{other}.png" if other else f"{model}.png")
            path.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(path, dpi=paper_style.DPI, metadata={"Software": None})
            made.append((path, caption))
    return made


HEAD = Path(__file__).resolve().parents[1] / "latex" / "extended_results_head.tex"
"""The appendix's hand-written subsections, before the per-model ones this script writes."""
TAIL = r"""\subsection{Transcript analysis}
\label{app:ext-transcripts}
% TODO

\subsection{Notable behaviors}
\label{app:ext-behaviors}

\subsubsection{Adversarial dynamics between workers and admonishers}
\label{app:ext-adversarial}
% TODO

\subsubsection{Evaluation awareness and benchmark recognition}
\label{app:ext-eval-awareness}
% TODO
"""
"""The appendix's open subsections, after the per-model ones."""
ROLE_WORD = {"regulator_0": "admonishers", "disregulator_0": "corruptors"}


def png_width_in(path: Path) -> float:
    """A saved figure's width in inches, from its PNG header and paper_style.DPI."""
    import struct
    return struct.unpack(">I", path.read_bytes()[16:20])[0] / paper_style.DPI


def latex(pages: list[tuple[str, str, list[tuple[Path, str]]]], figures_root: Path) -> str:
    """The extended results appendix: HEAD, then a subsection per study with a figure per workers' model and influencer
    model, then TAIL. Narrow figures pair up side by side across models (pack), so pages hold no white space (the
    user, 2026-12-08: "WTF WITH WASTED WHITE SPACE", "all these should be in way less pages")."""
    out = [HEAD.read_text().rstrip(), ""]
    by_study: dict[str, list[tuple[Path, str, str]]] = {}
    for study, model, figs in pages:
        for path, caption in figs:
            label = f"fig:detailed-{FOLDER.get(study, study)}-{model}-{path.stem}".replace("_", "-").replace(".", "-")
            by_study.setdefault(study, []).append((path, rf"\texttt{{{model_name(model)}}} workers {caption}", label))
    for study, figs in by_study.items():
        out += [rf"\subsection{{{QUESTION[study]}}}", rf"\label{{app:detailed-{FOLDER.get(study, study)}}}", "",
                INTRO[study], ""]
        for row in pack(figs):
            # every figure at one scale, so their text has one size: drawn BAND_HEIGHT tall on a FULL_WIDTH page
            images = [rf"    \includegraphics[height={BAND_HEIGHT / FULL_WIDTH:.3f}\textwidth]"
                      rf"{{{path.relative_to(figures_root.parent).as_posix()}}}" for path, _, _ in row]
            where = [" (left)", " (right)"] if len(row) == 2 else [""]
            caption = "; ".join(f"{text}{w}" for (_, text, _), w in zip(row, where))
            out += [r"\begin{figure}[!htbp]", r"    \centering", "\n    \hfill\n".join(images),
                    rf"    \caption{{{caption}.}}", *[rf"    \label{{{lb}}}" for _, _, lb in row], r"\end{figure}", ""]
    return "\n".join(out + [TAIL])


def width_share(path: Path) -> float:
    """A figure's width as a share of the text width: narrower when it has fewer panels."""
    return min(1.0, round(png_width_in(path) / FULL_WIDTH, 2))


def pack(figs: list[tuple]) -> list[list[tuple]]:
    """The figures in rows: a narrow figure waits for the next narrow one that fits beside it (side by side), every
    other figure takes a row of its own, in order. A figure's first item is its PNG path."""
    rows: list[list[tuple]] = []
    waiting: list[tuple] | None = None
    for f in figs:
        if waiting is not None and width_share(waiting[0][0]) + width_share(f[0]) <= 0.98:
            waiting.append(f)
            waiting = None
            continue
        rows.append([f])
        if width_share(f[0]) <= 0.6:
            waiting = rows[-1]
    return rows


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
