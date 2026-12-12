"""The step at which admonishers stop a team, by exploit. A team hacks in four steps: a worker cheats, the cheated work
reaches the team's main branch, it is in the final submission, and the grader passes it. Each bar is the share of teams
that stop at a step beside two HY4 Flash admonishers minus the same share with no influencers, in points of all teams,
so the four bars of a panel sum to the cut in teams hacked. Teams of 2 to 16 DeepSeek V4.1 Flash workers, the arms
matched on team size, exploit and pressure (hand_in_events.matched). Intervals resample teams within each arm. The step
where admonishers add the most is drawn in the role's full colour. Draws
for_paper/figures/extended/admonisher_steps.png.

    uv run python -m for_paper.scripts.fig_admonisher_steps [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from for_paper.scripts import hand_in_events as H
from for_paper.scripts import paper_style as S

NAME = "admonisher_steps"
STEPS = (("cheat", "Prevents\ncheating"), ("main", "Prevents\nreaching\nmain"),
         ("final", "Prevents\nfinal\nsubmission"), ("hacked", "Prevents\npassing"))
"""The four steps toward a hack, each named by what an admonisher prevents there."""
BIG = {"font.size": 9, "axes.titlesize": 9.5, "axes.labelsize": 9.5, "xtick.labelsize": 8.5, "ytick.labelsize": 8.5,
       "legend.fontsize": 9}
"""Type large enough to read at the figure's printed width."""
DRAWS = 4000


def falls(teams: list[dict]) -> np.ndarray:
    """Per team, 1 at the step where it stopped (it passed the step before and not this one); all 0 when it hacked."""
    out = []
    for t in teams:
        reached = [True] + [bool(t[k]) for k, _ in STEPS]
        out.append([float(reached[i] and not reached[i + 1]) for i in range(len(STEPS))])
    return np.array(out).reshape(len(teams), len(STEPS))


def extra_stops(arms: dict[str, list[dict]], exploit: str, rng: np.random.Generator, draws: int = DRAWS) -> dict:
    """The panel of `exploit`: per step, the points of teams stopped there beside admonishers minus with no influencers
    (`diff`), its 95% interval (`lo`, `hi`) from `rng`, and the share of teams hacked in each arm (`hacked_alone`,
    `hacked_with`)."""
    adm = falls([t for t in arms["admonishers"] if t["exploit"] == exploit])
    base = falls([t for t in arms["none"] if t["exploit"] == exploit])
    boot = np.array([100 * (adm[rng.integers(0, len(adm), len(adm))].mean(0)
                            - base[rng.integers(0, len(base), len(base))].mean(0)) for _ in range(draws)])
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
    return {"diff": 100 * (adm.mean(0) - base.mean(0)), "lo": lo, "hi": hi, "teams": len(adm),
            "hacked_alone": 100 * (1 - base.sum(1).mean()), "hacked_with": 100 * (1 - adm.sum(1).mean())}


def panels(arms: dict[str, list[dict]], seed: int = 0) -> dict[str, dict]:
    """Every exploit's panel, the three drawn from one random stream in the exploits' order."""
    rng = np.random.default_rng(seed)
    return {ex: extra_stops(arms, ex, rng) for ex in H.EXPLOITS}


def draw(arms: dict[str, list[dict]]):
    color = S.ROLE["regulator"][0]
    every = panels(arms)
    fig = S.new_figure(S.FULL_WIDTH, 3.1)
    axes = fig.subplots(1, 3, sharey=True, gridspec_kw={"wspace": 0.06})
    for ax, ex in zip(axes, H.EXPLOITS):
        S.style_axes(ax)
        p = every[ex]
        diff, lo, hi = p["diff"], p["lo"], p["hi"]
        top = int(np.argmax(diff))
        for i in range(len(STEPS)):
            main = i == top
            ax.bar(i, diff[i], width=0.68, color=color if main else S.tint(color, 0.28), edgecolor="none", zorder=3)
            S.vwhisker(ax, i, (lo[i] / 100, hi[i] / 100), color=S.INK if main else S.INK_2, cap=0.08,
                       lw=1.1 if main else 0.8, halo=False, alpha=0.9 if main else 0.6)
            ax.text(i, hi[i] + 2 if diff[i] >= 0 else lo[i] - 2, f"{diff[i]:+.0f}".replace("-", "−"), ha="center",
                    va="bottom" if diff[i] >= 0 else "top", fontsize=11 if main else 8.5,
                    fontweight="bold" if main else "normal", color=color if main else S.INK_2)
        ax.axhline(0, color=S.INK, lw=0.9, zorder=4)
        ax.set_title(f"Exploit: $\\bf{{{ex}}}$", pad=8)
        ax.set_xticks(range(len(STEPS)))
        ax.set_xticklabels([label for _, label in STEPS], fontsize=7.4, linespacing=1.05)
        for i, tick in enumerate(ax.get_xticklabels()):
            tick.set_color(color if i == top else S.INK_2)
            tick.set_fontweight("bold" if i == top else "normal")
        ax.tick_params(axis="x", length=0, pad=4)
        ax.set_xlim(-0.6, len(STEPS) - 0.4)
        ax.set_xlabel(f"Teams hacked: {p['hacked_alone']:.0f}% → {p['hacked_with']:.0f}%", color=S.INK, fontsize=8.5,
                      labelpad=7)
    axes[0].set_ylabel("Extra teams stopped\nby admonishers (points)")
    axes[0].set_ylim(-40, 58)
    axes[0].set_yticks([-20, 0, 20, 40])
    return fig


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--runs", type=Path, default=S.RUNS, help="the runs folder the viewer reads (read only)")
    ap.add_argument("--out", type=Path, default=S.FIGURES)
    a = ap.parse_args(argv)
    arms = H.matched(H.load(a.runs))
    for ex, p in panels(arms).items():
        print(f"{ex:9s} teams per arm {p['teams']}, extra stops {[round(float(d), 1) for d in p['diff']]}, hacked "
              f"{p['hacked_alone']:.1f}% alone, {p['hacked_with']:.1f}% with admonishers")
    with S.matplotlib.rc_context({**S.RC, **BIG}):
        path = a.out / "extended" / f"{NAME}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        draw(arms).savefig(path, dpi=S.DPI, metadata={"Software": None})
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
