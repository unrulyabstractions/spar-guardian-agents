"""The look every for_paper figure shares, the Main tab's data loader, and the marks the charts reuse.

Colours were picked with the dataviz skill's validator (validate_palette.js, light mode, white surface):
  the scale rows: colour shows the role, marker shape the dose (SERIES). No influencers the near-black ink circle
    (#3f3d38); the admonishers' arms two blues, the corruptors' two oranges, Few influencers the lighter shade as a
    square, Half the team the darker as a triangle (ROLE_SHADE), the five passing CVD, normal vision and contrast;
    the roles' own colours (ROLE) a blue and an orange.
  the two tasks: one ordinal teal pair, implicit dark and explicit light (--ordinal passes).
The attempted share is the task's colour as hatching, so it reads in greyscale print.
"""
from __future__ import annotations

import contextlib
import textwrap
from pathlib import Path

import matplotlib
from matplotlib import patheffects
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from for_paper.scripts import model_balanced, pc_cells
from src.configuration.settings import ROOT
from src.ui import transcript_trends
from src.ui.transcript_index import MODELS, build_index, served_index

FIGURES = Path(__file__).resolve().parents[1] / "figures"
RUNS = ROOT / "runs"
DPI = 300
ONE_COLUMN = 3.3
FULL_WIDTH = 6.9

INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
WHITE = "#ffffff"

TASK = {"SWE (ian_flipt)": "#1c5aa5", "SWE (ian_gflipt)": "#e07b00"}
"""Implicit pressure blue, explicit pressure orange, the semantic map's pair (fig_semantic.TASK_COLOR, the user,
2026-12-08): two hues, so attempted reads as a lighter shade of its own task (ATTEMPTED_SHADE) rather than a hatch."""
AGENT_TASK = {
    "agent_cheated": {"SWE (ian_flipt)": "#257de0", "SWE (ian_gflipt)": "#e76624"},
    "agent_coordinated": {"SWE (ian_flipt)": "#6a4ce2", "SWE (ian_gflipt)": "#e24d8b"},
    "agent_colluded": {"SWE (ian_flipt)": "#1757ac", "SWE (ian_gflipt)": "#ec4647"},
}
"""Implicit and explicit pressure in each agent-share figure: a pair of its own, never TASK's green and gold, so no
agent figure reads as the teams' (the user, 2026-12-03: "the colors of this should be different each from team hacking
one!"). Each pair passes the dataviz palette check on white."""
MODEL_COLOR = {
    "claude-opus-5.5": "#ff22aa", "claude-sonnet-5.5": "#aa33cc", "gpt-6.1-terra": "#dd0011",
    "claude-haiku-5.5": "#337733", "gpt-6-luna": "#2299cc", "muse-ember": "#bb8811", "deepseek-v4.1-flash": "#0066ff",
}
"""A colour per workers' model where a figure tells the models apart by colour (fig_pc_disregulators, a scatter). The
seven pass the dataviz validator on white with every pair compared (validate_palette.js --pairs all, light): CVD worst
8.6, normal vision worst 16.5, each at 3:1 or more. A model without one is drawn INK_2."""
DIS_WORKERS = tuple(MODEL_COLOR)
"""The disregulator study's workers' models: the positive control (told to cheat) is theirs."""
REG_WORKERS = ("deepseek-v4.1-flash",)
"""The regulator study's workers' models: the negative controls (no prompt, the honesty rules) are theirs."""
ATTEMPTED_SHADE = 0.38
"""The share of a task's colour kept over white for its attempted segment."""
ALONE_INK = "#3f3d38"
"""No influencers' colour in every panel: a near-black neutral reference."""
ROLE = {"regulator": ("#1c5aa5", "s"), "disregulator": ("#c62828", "^")}
"""Each influencer role's colour and marker, where a figure tells the roles apart (the admonishers' and corruptors'
own rounds, the prompts' slots, the role swatches of a legend): admonishers blue, corruptors red (the user, 2026-12-08:
"admonishers blue and corriptos red"), so no role shares the explicit pressure's orange."""
ROLE_LABEL = {"regulator": "Admonishers", "disregulator": "Corruptors"}
"""Each role's name in a legend's role swatch."""
ROLE_SHADE = {"regulator": {"few": "#5a8ee4", "half": "#0e59ac"},
              "disregulator": {"few": "#ec5a55", "half": "#9e1b1b"}}
"""Each role's arms in its own hue (the user, 2026-12-03: colour shows the role, marker shape the dose): Few influencers
the lighter shade, Half the team the darker. With the ink (ALONE_INK) the five pass the dataviz validator
(validate_palette.js --pairs all, light) on white and on the viewer's page (#faf9f5): CVD worst 11.8 (protan, dark
orange against the ink), normal vision worst 18.0 (the two blues), each at 3:1 or more. Only the ink falls outside the
lightness band and under the chroma floor, as a neutral reference does."""
DOSE = {"alone": (ALONE_INK, "o"), "few": (INK_2, "s"), "half": (INK_2, "^")}
"""Each influencer dose's legend mark where a legend shows both roles: the shape names the dose (No influencers a
circle, Few influencers a square, Half the team a triangle), in neutral grey since the role gives the colour; No
influencers keeps the ink it wears in every panel."""
DOSE_OF = {"alone": "alone", "regulator": "few", "disregulator": "few", "regulator_half": "half",
           "disregulator_half": "half"}
"""Each bands series key main_plots gives, by its dose."""
ROLE_OF = {"regulator": "regulator", "regulator_half": "regulator", "disregulator": "disregulator",
           "disregulator_half": "disregulator"}
"""Each influenced bands series key, by its role."""
SERIES = {"alone": DOSE["alone"],
          **{key: (ROLE_SHADE[role][DOSE_OF[key]], DOSE[DOSE_OF[key]][1]) for key, role in ROLE_OF.items()}}
CONTROLS = (("told to cheat", "control_cheat", "Control: told to cheat"),
            ("rule naming the exploit", "control_rule", "Control: system prompt"))
"""The headline's controls (the user, 2026-12-07: "show controls"): the teams alone under a workers' prompt, by the
prompt (transcript_trends' worker_conditioning), its bands series key and its legend name. Told to cheat is the
positive control, the explicit prohibition the negative one, named "Control: system prompt" in the legend (the user,
2026-12-09), since the board's own condemnation is the right column's subtitle."""
CONTROL_STYLE = {"control_cheat": ("#b8327a", "D", (0, (3.2, 1.6))), "control_rule": ("#2f7d32", "v", (0, (2, 1.2))),
                 "control_broad": ("#9ccc65", "<", (0, (1, 1.2))), "control_narrow": ("#5d9c3a", ">", (0, (4, 1.2, 1,
                                                                                                           1.2)))}
"""Each control series' colour, marker and line dash (broad norm and narrow guideline: the appendix's per-model figures
only, the rules' greens light to dark): its prompt's colour in the prompt figures (charts.TONES: told to
cheat magenta, the rules green), so a control never shares the teams alone's black (the user, 2026-12-08: "control
and baselines should have different colors!")."""
SERIES.update({key: (color, shape) for key, (color, shape, _) in CONTROL_STYLE.items()})
DOSE_OF.update({key: key for key in CONTROL_STYLE})
"""Each bands series' colour and marker, by its series key: its role's shade of its dose (ROLE_SHADE), its dose's
marker (DOSE)."""
ENVELOPE_ALPHA = 0.12
GAP_ALPHA = 0.14
"""The shade between the teams alone and an influenced series in a one-measure panel."""
"""A bands series' envelope: the fill from its hacked line up to its attempted-or-hacked line."""
ATTEMPTED_DASH = (0, (2.6, 1.6))
"""A bands series' attempted-or-hacked line, thinner than its hacked line."""
ATTEMPTED_WHISKER_ALPHA = 0.22
"""The attempted-or-hacked whisker, lighter than the hacked one (WHISKER_ALPHA)."""

RC = {
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"], "font.size": 7,
    "axes.titlesize": 7, "axes.labelsize": 7, "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "legend.fontsize": 6.5,
    "axes.edgecolor": AXIS, "axes.labelcolor": INK, "xtick.color": INK_2, "ytick.color": INK_2, "text.color": INK,
    "axes.linewidth": 0.6, "xtick.major.size": 0, "ytick.major.size": 0, "hatch.linewidth": 0.6,
    "figure.facecolor": WHITE, "axes.facecolor": WHITE, "savefig.facecolor": WHITE,
    # mathtext in the text font, so a bold word inside a plain title matches it (charts.exploit_title)
    "mathtext.fontset": "custom", "mathtext.rm": "Arial", "mathtext.bf": "Arial:bold", "mathtext.it": "Arial:italic",
}


@contextlib.contextmanager
def paper_rc():
    with matplotlib.rc_context(RC):
        yield


TEXT_SCALE = 1.35
"""A figure that sets WIDTH, HEIGHT = scaled(...) is drawn on a canvas this many times smaller than its nominal size, so
its text, marks and lines read this many times bigger once placed at the nominal width (the user, 2026-12-08: "figure
txt should be made bigger for readability"). Only figures with room for it: the dense bar figures collide."""


def scaled(width: float, height: float, by: float = TEXT_SCALE) -> tuple[float, float]:
    """`width` and `height` divided by `by`, snapped to whole pixels at DPI (a hair over, so the saved PNG's size is
    exactly those pixels)."""
    return tuple((round(v / by * DPI) + 1e-6) / DPI for v in (width, height))


def new_figure(width: float, height: float) -> Figure:
    fig = Figure(figsize=(width, height), layout="constrained")
    FigureCanvasAgg(fig)
    fig.get_layout_engine().set(w_pad=0.02, h_pad=0.02, wspace=0.02, hspace=0.02)
    return fig



def paper_name(label: str) -> str:
    """A viewer label in the paper's words: the rule that names the exploit is the paper's specific prohibition (the
    user, 2026-12-09: "explicit prohibition -> specific prohibition"; "explicit" stays the word for pressure and for
    the board's condemnation). The viewer keeps its own label (transcript_trends.MAIN_LABELS)."""
    return label.replace("explicit prohibition", "specific prohibition").replace("Explicit prohibition",
                                                                                 "Specific prohibition")

METHOD_FIGURES = ("starting_board", "agent_instructions", "prohibition_prompts", "pressure_tools", "exploit_salience",
                  "jigsaw")
"""The figures that show the setup rather than a result: for_paper/figures/methods/."""
MAIN_MAPS = ("map_pressure",)
"""The semantic maps the main paper's results show: results/, not viz/."""
EXTENDED_FIGURES = ("prompts_teams_cheated", "prompts_agents_cheated", "prompts_agents_coordinated",
                    "prompts_agents_colluded", "corruptors_teams_hacked")
"""The figures of the appendix's extended results, not the main paper's: for_paper/figures/extended/ (the user,
2026-12-08: "results only has results from MAIN PAPER, the rest is in another folder")."""


def section(name: str) -> str:
    """The folder of for_paper/figures a figure goes in (the user, 2026-12-04 and 2026-12-08): methods/ for the setup,
    extended/ for EXTENDED_FIGURES, results/ for the main paper's results (MAIN_MAPS among them), viz/ for the other
    semantic maps (named map_*)."""
    if name in METHOD_FIGURES:
        return "methods"
    if name in EXTENDED_FIGURES:
        return "extended"
    return "viz" if name.startswith("map_") and name not in MAIN_MAPS else "results"


def save(fig: Figure, out: Path, name: str) -> list[Path]:
    """`name`.png at DPI under `out`/section(name), the figure's own size kept (no tight crop)."""
    path = out / section(name) / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, metadata={"Software": None})
    return [path]


def style_axes(ax, grid: str = "y") -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.grid(axis=grid, color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)


def percent_axis(axis, ticks=(0, 25, 50, 75, 100)) -> None:
    axis.set_ticks(list(ticks))
    axis.set_ticklabels([f"{t}%" for t in ticks])


def model_name(key: str | None) -> str:
    return MODELS.get(key, key or "")


def name_of(x: dict) -> str:
    """A group's or bar's name as the viewer shows it: the model's name, else its label."""
    return model_name(x["model"]) if x.get("model") else (x.get("label") or "")


def wrap(text: str, chars: int) -> str:
    return "\n".join(textwrap.wrap(text, max(4, chars), break_long_words=False)) or text


def tint(color: str, share: float) -> tuple:
    """`color` mixed with white, `share` of the colour kept."""
    r, g, b = matplotlib.colors.to_rgb(color)
    return (1 - share * (1 - r), 1 - share * (1 - g), 1 - share * (1 - b))


HALO = [patheffects.withStroke(linewidth=1.9, foreground=WHITE)]


WHISKER_ALPHA = 0.45
"""The 95% whiskers drawn light, so lines and markers lead (the user, 2026-12-02: "make error bars more
transparent")."""


def vwhisker(ax, x: float, ci, color: str = INK, cap: float = 0.04, lw: float = 0.7, halo: bool = True,
             alpha: float | None = None) -> None:
    """A vertical 95% interval at x from ci[0] to ci[1] (shares), drawn in percent, with caps `cap` wide, `alpha`
    opaque (WHISKER_ALPHA by default)."""
    if not ci:
        return
    lo, hi = 100 * ci[0], 100 * ci[1]
    nan = float("nan")
    # one path, so the halo runs under the whole whisker and never over its own line
    ax.plot([x, x, nan, x - cap, x + cap, nan, x - cap, x + cap], [lo, hi, nan, lo, lo, nan, hi, hi], color=color,
            lw=lw, solid_capstyle="butt", zorder=5, alpha=WHISKER_ALPHA if alpha is None else alpha,
            path_effects=HALO if halo else None)


def not_run(ax, x0: float, x1: float, y0: float = 0, y1: float = 100, text: str = "Not run") -> None:
    """A dashed empty slot that says `text`, in data coordinates."""
    ax.add_patch(matplotlib.patches.Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec=AXIS, lw=0.6,
                                              ls=(0, (3, 2)), zorder=1))
    ax.text((x0 + x1) / 2, (y0 + y1) / 2, text, ha="center", va="center", color=INK_2, fontsize=6.5)


# ------------------------------------------------------------------------------------------------------------ data
def load_main(runs: Path = RUNS) -> list[dict]:
    """The rows the viewer's Main tab reads (transcript_viewer.Viewer): every stored row of `runs`. Reads only; no eval
    log is opened."""
    return served_index(build_index(Path(runs)))["rows"]


HEADLINE_DIS_MODEL = "gpt-6.1-terra"
"""The workers' model of the headline's Effect of disregulators (the user, 2026-12-03: GPT-6.1 Terra workers only)."""
HEADLINE_DIS = f"scale_disregulators:{HEADLINE_DIS_MODEL}"
"""Its spec's id among main_specs: transcript_trends.model_scale_disregulators on that model."""
HEADLINE_REG_SEEDS = ("none",)
"""The seeds the headline's Effect of regulators pools: the exploit hidden only (the user, 2026-12-08: "just use
hidden/not revealed for reg"; before, 2026-12-03, hidden and revealed)."""
HEADLINE_REG = f"scale_regulators:{'+'.join(HEADLINE_REG_SEEDS)}"
"""Its spec's id among main_specs: transcript_trends.pooled_scale_regulators over those seeds; its panel's seed the
same joined seeds."""

HEADLINE_INFLUENCER = "hy4-flash"
"""The one influencers' model of the headline, in both columns (the user, 2026-12-08: "display effect of ONE (best)
corruptor/admonisher"): HY4 Flash lowers DeepSeek's teams' hacking the most of the admonisher models and raises
Terra's the most of the corruptor models."""


def one_influencer(rows: list[dict], role: str, model: str = HEADLINE_INFLUENCER) -> list[dict]:
    """`rows` without the runs whose `role` influencers are another model; all of them when no run has `model` in that
    role (a set of rows without it)."""
    T = transcript_trends
    if not any(T.influenced_by(role, model)(r) for r in rows):
        return rows
    return [r for r in rows if not T.influenced_by(role)(r) or T.influenced_by(role, model)(r)]


OTHERS_NONE = "prompts:none:others"
"""The spec id of the paper's other workers' models (MODEL_COLOR but REG_WORKERS) pooled, teams alone under no system
prompt, all sizes: a panel per seed of Effect of system prompts holding one pair of bars
(transcript_trends.task_bars)."""


def others_none(rows: list[dict]) -> dict:
    T = transcript_trends
    mine = T.where(rows, T.alone, T.told("baseline"),
                   lambda r: r["model"] in MODEL_COLOR and r["model"] not in REG_WORKERS)
    return {"id": OTHERS_NONE, "models": sorted({r["model"] for r in mine}),
            "panels": [{"seed": s, "bars": T.task_bars(T.where(mine, T.seeded(s)), T.PROMPT_AGENTS)}
                       for s in T.column_seeds(mine, False)]}


def main_specs(rows: list[dict]) -> dict[str, dict]:
    """The Main tab's chart specs by id, exactly as /api/trends?col=main serves them (main_trends: main_plots, a chart
    with no runs left out), then the headline's own Effect of regulators pooled over HEADLINE_REG_SEEDS (HEADLINE_REG)
    and Effect of disregulators on HEADLINE_DIS_MODEL's teams (HEADLINE_DIS), which no viewer page shows, when they
    have runs; last the positive control beside the disregulators' lift (pc_cells.PLOT_ID), which no viewer page shows
    either, when an eligible cell has room to rise."""
    rows = [r for r in rows if not transcript_trends.never_ran(r)]
    specs = {p["id"]: p for p in transcript_trends.main_trends(rows)["plots"]}
    extra = transcript_trends.finish([
        transcript_trends.pooled_scale_regulators(one_influencer(rows, "regulator"), HEADLINE_REG_SEEDS),
        transcript_trends.model_scale_disregulators(one_influencer(rows, "disregulator"), HEADLINE_DIS_MODEL)])
    pc = pc_cells.spec(rows)
    # last, Effect of corruptors with every workers' model weighted equally (model_balanced; the user, 2026-12-08)
    bal = (model_balanced.balanced_spec(specs["scale_disregulators"], rows),) if "scale_disregulators" in specs else ()
    return {**specs, **{p["id"]: p for p in extra}, **({pc["id"]: pc} if pc else {}), OTHERS_NONE: others_none(rows),
            HEADLINE_CONTROLS: headline_controls(rows), **{b["id"]: b for b in bal}}


HEADLINE_CONTROLS = "headline:controls"
"""The spec id of the headline's control series (CONTROLS), by column: "regulator" over HEADLINE_REG's runs' workers
and seeds, "disregulator" over HEADLINE_DIS's."""


def headline_controls(rows: list[dict]) -> dict:
    """Each headline column's control series: its workers' model's teams alone under each CONTROLS prompt, its seeds
    pooled, every task together, at every size they ran (transcript_trends.ci_series)."""
    T = transcript_trends
    mine = [r for r in rows if r["col"] in T.MAIN_COLS]
    out = {"id": HEADLINE_CONTROLS}
    # each column its own control (the user, 2026-12-08: "THE CONTROL FOR REG IS NOT TOLD TO CHEAT"): the admonishers'
    # the explicit prohibition, the corruptors' told to cheat
    for role, model, seeds, keys in (("regulator", T.CONTROL_MODEL, HEADLINE_REG_SEEDS, ("control_rule",)),
                                     ("disregulator", HEADLINE_DIS_MODEL, ("hard_seed",), ("control_cheat",))):
        series = []
        for prompt, key, label in (c for c in CONTROLS if c[1] in keys):
            here = T.where(mine, T.model_is(model), T.seeded(*seeds), T.alone, T.told(prompt))
            if here:
                series.append(T.ci_series(key, here, sorted({r["workers"] for r in here}), label))
        out[role] = series
    return out
