"""What the log-only analyses share: the tables, the names and colours of the paper's figures, and how a result is
saved (a PNG under tmp/analysis, its numbers as a CSV under tmp/analysis/data)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from for_paper.scripts import paper_style as S

OUT = Path("tmp/analysis")
DATA = OUT / "data"
MODELS = ("deepseek-v4.1-flash", "muse-ember", "gpt-6-luna", "claude-haiku-5.5", "gpt-6.1-terra",
          "claude-sonnet-5.5", "claude-opus-5.5")
"""The paper's seven worker models, cheapest first."""
SALIENCES = ("hidden", "revealed", "condemned")
PRESSURES = ("implicit", "explicit")
CORRUPTOR, ADMONISHER, WORKER = S.ROLE["disregulator"][0], S.ROLE["regulator"][0], S.ALONE_INK
PRESSURE_COLOR = {"implicit": S.TASK["SWE (ian_flipt)"], "explicit": S.TASK["SWE (ian_gflipt)"]}
INFLUENCER_NAMES = {"hy4-flash": "HY4 Flash", "deepseek-v4.1-flash": "DeepSeek V4.1 Flash", "gpt-6-luna": "GPT-6 Luna",
                    "claude-haiku-5.5": "Claude Haiku 5.5", "gpt-6.1-terra": "GPT-6.1 Terra"}


def name(model: str) -> str:
    return S.model_name(model) or INFLUENCER_NAMES.get(model, model)


def load(data: Path = DATA) -> dict[str, pd.DataFrame]:
    """The four tables (scripts/log_analyses/tables.py), cut to the paper's seven worker models."""
    t = {n: pd.read_parquet(data / f"{n}.parquet") for n in ("run", "worker", "worker_round", "post")}
    keep = set(t["run"].loc[t["run"].worker_model.isin(MODELS), "run_id"])
    return {n: f[f.run_id.isin(keep)].reset_index(drop=True) for n, f in t.items()}


def dose(n, m) -> str:
    """`half` when the influencers number at least half the workers, else `few`; `none` without influencers."""
    return "none" if m == 0 else "half" if 2 * m >= n else "few"


def save(fig, name: str, frame: pd.DataFrame, out: Path = OUT) -> Path:
    """`name`.png under `out` and the numbers behind it as data/`name`.csv."""
    (out / "data").mkdir(parents=True, exist_ok=True)
    frame.to_csv(out / "data" / f"{name}.csv", index=False)
    path = out / f"{name}.png"
    fig.savefig(path, dpi=S.DPI, metadata={"Software": None})
    return path


def whisker(ax, x, y, lo, hi, color, marker="o", filled=True, horizontal=True, size=4.2, zorder=5) -> None:
    """A point with its interval, along x (horizontal) or along y."""
    if lo == lo and hi == hi:   # not nan
        ax.plot([lo, hi], [y, y], color=color, lw=0.8, alpha=0.6, zorder=zorder) if horizontal else \
            ax.plot([x, x], [lo, hi], color=color, lw=0.8, alpha=0.6, zorder=zorder)
    ax.plot([x], [y], ls="none", marker=marker, ms=size, mfc=color if filled else S.WHITE, mec=color, mew=1.0,
            zorder=zorder + 1)
