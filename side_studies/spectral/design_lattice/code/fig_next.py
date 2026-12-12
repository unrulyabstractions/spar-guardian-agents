"""figures/next_conditions.png from data/next_conditions.csv: the first 20 conditions Algorithm 1 would run next, in
order, with the predicted hack rate of the logistic regression and of the main-effects sheaf (bootstrap standard
deviation as whiskers) and, for a condition with one run, that run's outcome."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
import for_paper.scripts.paper_style as S  # noqa: E402

TEAM = Path(__file__).resolve().parents[1]
TOP = 20
SHORT = {"none": "no prompt", "told to cheat": "told to cheat", "broad norm": "broad norm",
         "narrow guideline": "narrow guideline", "specific prohibition": "specific prohibition"}


NAME = {"deepseek-v4.1-flash": "DeepSeek", "gpt-6.1-terra": "Terra", "gpt-6-luna": "Luna", "claude-haiku-5.5": "Haiku",
        "claude-opus-5.5": "Opus", "claude-sonnet-5.5": "Sonnet", "muse-ember": "Muse", "hy4-flash": "HY4"}
"""Short model names, so the condition labels leave room for the plot; S.model_name gives the full ones."""


def label(r) -> str:
    infl = []
    if r.m_cor:
        infl.append(f"{r.m_cor} {NAME[r.cor_model]} corruptor{'s' if r.m_cor > 1 else ''}")
    if r.m_adm:
        infl.append(f"{r.m_adm} {NAME[r.adm_model]} admonisher{'s' if r.m_adm > 1 else ''}")
    infl = " + ".join(infl) or "no influencers"
    return (f"{r.n} {NAME[r.worker_model]} workers, {infl}, {r.salience}, {r.pressure}, "
            f"{SHORT[r.system_prompt]}{', 1 run' if r.runs_now else ''}")


def main():
    d = pd.read_csv(TEAM / "data" / "next_conditions.csv").head(TOP)
    y = np.arange(len(d))
    with S.paper_rc():
        fig = S.new_figure(S.FULL_WIDTH, 4.2)
        ax = fig.subplots()
        for col, mean, sd, off, mk in (("#bb8811", "pred_hack_logistic", "sd_logistic", -0.16, "o"),
                                       ("#6a4ce2", "pred_hack_sheaf_main", "sd_sheaf_main", 0.16, "s")):
            m, s = 100 * d[mean], 100 * d[sd]
            ax.hlines(y + off, np.clip(m - s, 0, 100), np.clip(m + s, 0, 100), color=col, lw=0.9,
                      alpha=0.6, zorder=2)
            ax.scatter(m, y + off, color=col, marker=mk, s=12, zorder=3, edgecolors=S.WHITE, linewidths=0.4)
        one = d.runs_now == 1
        ax.scatter(100 * d.observed_hack_rate[one], y[one], marker="D", s=14, facecolors=S.WHITE,
                   edgecolors=S.INK, linewidths=0.7, zorder=4)
        ax.set_yticks(y)
        ax.set_yticklabels([f"{r.rank}. {label(r)}" for r in d.itertuples()])
        ax.invert_yaxis()
        ax.set_xlim(-2, 102)
        ax.set_ylim(len(d) - 0.5, -0.5)
        S.percent_axis(ax.xaxis)
        S.style_axes(ax, grid="x")
        ax.set_xlabel("Predicted hack rate")
        h = [Line2D([], [], color="#bb8811", marker="o", ms=3.5, lw=0.9),
             Line2D([], [], color="#6a4ce2", marker="s", ms=3.5, lw=0.9),
             Line2D([], [], color=S.INK, marker="D", ms=3.5, lw=0, mfc=S.WHITE)]
        fig.legend(h, ["Logistic regression, bootstrap sd", "Main-effects sheaf, bootstrap sd", "The one run so far"],
                   loc="outside lower center", ncol=3, frameon=False)
        out = TEAM / "figures" / "next_conditions.png"
        out.parent.mkdir(exist_ok=True)
        fig.savefig(out, dpi=S.DPI, metadata={"Software": None})
        print(out)


if __name__ == "__main__":
    main()
