"""The look every for_paper figure shares, the Main tab's data loader, and the marks the charts reuse.

Colours were picked with the dataviz skill's validator (validate_palette.js, light mode, white surface):
  the scale rows, each beside alone, a near-black neutral reference (#3f3d38): regulators two blues and disregulators
    two oranges (2 or 1 influencers dark, half the workers light), every pair passing CVD, normal vision and contrast
    against white and against the alone ink; the positive control magenta; the three prompts one ordinal violet ramp
    (--ordinal passes; markers tell the steps apart); precision blue and recall green.
  branch, folder: a categorical pair, every check passes.
  the two tasks: one ordinal teal pair, implicit dark and explicit light (--ordinal passes).
  the alerts' precision (the regulator's blue) and recall (vermillion): every check passes.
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

TASK = {"SWE (ian_flipt)": "#00735c", "SWE (ian_gflipt)": "#4fc9a8"}
"""Implicit pressure dark, explicit pressure light (the viewer's order)."""
SERIES = {"alone": ("#3f3d38", "o"), "regulator": ("#1c5aa5", "s"), "regulator_half": ("#0e8269", "v"),
          "disregulator": ("#c25a0e", "^"), "disregulator_half": ("#7656b8", "v"),
          "neg_generic": ("#c25a0e", "D"), "neg_guided": ("#7656b8", "v"), "neg_naming": ("#0e8269", "P"),
          "positive": ("#b8327a", "D"), "precision": ("#1c5aa5", "s"), "recall": ("#c25a0e", "s"),
          "precision_half": ("#1c5aa5", "v"), "recall_half": ("#c25a0e", "v")}
"""Each bands series' colour and marker, by the series key main_plots gives (the viewer's shapes)."""
BANDED = {"precision", "recall"}
"""The rates series drawn over a band of their 95% interval, densest at the estimate and fading toward the bounds."""
ENVELOPE_ALPHA = 0.12
"""A bands series' envelope: the fill from its hacked line up to its attempted-or-hacked line."""
ATTEMPTED_DASH = (0, (2.6, 1.6))
"""A bands series' attempted-or-hacked line, thinner than its hacked line."""
ATTEMPTED_WHISKER_ALPHA = 0.22
"""The attempted-or-hacked whisker, lighter than the hacked one (WHISKER_ALPHA)."""
FADE = (1.0, 0.875, 0.75, 0.625, 0.5, 0.375, 0.25, 0.125)
"""The nested shares of the interval a fading band is drawn as, each layer FADE_ALPHA opaque."""
FADE_ALPHA = 0.04
HALF_DASH = (0, (3, 1.6))
"""The line of a half arm (influencers half the workers) on a rates chart; a bands chart keeps dashes for attempted."""
BRANCH, FOLDER = "#008300", "#c94a80"

RC = {
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"], "font.size": 7,
    "axes.titlesize": 7, "axes.labelsize": 7, "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "legend.fontsize": 6.5,
    "axes.edgecolor": AXIS, "axes.labelcolor": INK, "xtick.color": INK_2, "ytick.color": INK_2, "text.color": INK,
    "axes.linewidth": 0.6, "xtick.major.size": 0, "ytick.major.size": 0, "hatch.linewidth": 0.6,
    "figure.facecolor": WHITE, "axes.facecolor": WHITE, "savefig.facecolor": WHITE,
    "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
}


@contextlib.contextmanager
def paper_rc():
    with matplotlib.rc_context(RC):
        yield


def new_figure(width: float, height: float) -> Figure:
    fig = Figure(figsize=(width, height), layout="constrained")
    FigureCanvasAgg(fig)
    fig.get_layout_engine().set(w_pad=0.02, h_pad=0.02, wspace=0.02, hspace=0.02)
    return fig


def save(fig: Figure, out: Path, name: str) -> list[Path]:
    """`name`.png at DPI and `name`.pdf under `out`, the figure's own size kept (no tight crop)."""
    out.mkdir(parents=True, exist_ok=True)
    paths = [out / f"{name}.png", out / f"{name}.pdf"]
    for p in paths:
        fig.savefig(p, dpi=DPI, metadata={"Software": None} if p.suffix == ".png" else {"Creator": None})
    return paths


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
"""The 95% whiskers drawn light, so lines and markers lead (the user, 2026-12-02: "make error bars more transparent")."""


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


def hwhisker(ax, y: float, ci, color: str = INK, cap: float = 0.18, lw: float = 0.7) -> None:
    """A horizontal 95% interval at y from ci[0] to ci[1] (shares), drawn in percent."""
    if not ci:
        return
    lo, hi = 100 * ci[0], 100 * ci[1]
    nan = float("nan")
    ax.plot([lo, hi, nan, lo, lo, nan, hi, hi], [y, y, nan, y - cap, y + cap, nan, y - cap, y + cap], color=color,
            lw=lw, solid_capstyle="butt", zorder=5, path_effects=HALO)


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


def main_specs(rows: list[dict]) -> dict[str, dict]:
    """The Main tab's chart specs by id, exactly as /api/trends?col=main serves them (main_trends: main_plots, a chart
    with no runs left out)."""
    return {p["id"]: p for p in transcript_trends.main_trends(rows)["plots"]}
