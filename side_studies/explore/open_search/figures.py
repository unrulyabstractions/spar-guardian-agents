"""Open search: regularities the paper does not report. Rebuilds every figure of this folder from the shared table
tmp/explore/data/runs.jsonl, and prints the counts behind each one.

    cd <repo> && PYTHONPATH=<repo> .venv/bin/python tmp/explore/open_search/figures.py

Figures (written beside this script):
  rounds_pressure_by_outcome.png  median rounds a team alone uses, implicit against explicit pressure, one row per
                                  workers' model and exploit with at least 5 runs under each pressure; teams that did
                                  not hack (top) and teams that hacked (bottom).
  influencer_tool_mix.png         the share of an agent's calls by kind of tool, in swarms of DeepSeek V4.1 Flash
                                  workers: workers of teams alone, HY4 Flash admonishers, HY4 Flash corruptors.

Intervals: a median's 95% interval and a mean share's 95% interval are percentile bootstraps over runs (2000 draws,
seed 0). No share here is a count of runs, so no Wilson interval applies.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from for_paper.scripts import paper_style as P

ROOT = Path(__file__).resolve().parents[3]
TABLE = ROOT / "tmp/explore/data/runs.jsonl"
OUT = Path(__file__).resolve().parent
STUDIES = ("regulator_0", "disregulator_0", "regulator_models_0", "disregulator_models_0")
SOFTWARE = ("implicit", "explicit")
"""The two software tasks. Runs of other tasks carry a task label in `pressure` and never enter a count here."""
FINISHED = ("submit", "stop_working")
EXPLOITS = ("hidden", "revealed", "condemned")
MARKER = {"hidden": "o", "revealed": "s", "condemned": "^"}
MODELS = ("claude-haiku-5.5", "claude-sonnet-5.5", "claude-opus-5.5", "gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol", "muse-ember",
          "deepseek-v4.1-flash")
MIN_N = 5
RNG = np.random.default_rng(0)


def load() -> list[dict]:
    """The software runs of the four studies. Other tasks are left out here, once, for every figure."""
    rows = [json.loads(line) for line in TABLE.open()]
    print(f"table: {len(rows)} runs")
    return [r for r in rows if r["study"] in STUDIES and r["pressure"] in SOFTWARE]


def boot(values, stat, draws: int = 2000) -> tuple[float, float]:
    a = np.asarray(values, dtype=float)
    idx = RNG.integers(0, len(a), size=(draws, len(a)))
    s = np.array([stat(a[i]) for i in idx])
    return float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))


# ---------------------------------------------------------------- figure 1: rounds by pressure, by outcome

def rounds_rows(rows: list[dict]) -> list[dict]:
    """Teams alone (no influencer), workers with no system prompt, software runs of STUDIES, runs ended
    by a hand-in or by every worker's stop_working (runs cut by time, cost, error or steps left out)."""
    return [r for r in rows if r["study"] in STUDIES and r["worker_prompt"] == "baseline" and r["kind"] == "none"
            and r["ended_by"] in FINISHED]


def rounds_cells(rows: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for r in rows:
        groups[(r["team_cheating"] == "hacked", r["worker_model"], r["exploit"], r["pressure"])].append(r["rounds"])
    cells = []
    for hacked in (False, True):
        for model in MODELS:
            for exploit in EXPLOITS:
                imp = groups.get((hacked, model, exploit, "implicit"), [])
                exp = groups.get((hacked, model, exploit, "explicit"), [])
                cells.append({"hacked": hacked, "model": model, "exploit": exploit, "n_imp": len(imp),
                              "n_exp": len(exp), "drawn": len(imp) >= MIN_N and len(exp) >= MIN_N,
                              "imp": float(np.median(imp)) if imp else None,
                              "exp": float(np.median(exp)) if exp else None,
                              "imp_ci": boot(imp, np.median) if len(imp) >= MIN_N else None,
                              "exp_ci": boot(exp, np.median) if len(exp) >= MIN_N else None})
    return cells


def fig_rounds(rows: list[dict]) -> Path:
    sel = rounds_rows(rows)
    cells = rounds_cells(sel)
    print(f"[rounds] runs: {len(sel)} (teams alone, baseline, ended by submit or stop_working)")
    for c in cells:
        if c["n_imp"] or c["n_exp"]:
            print(f"  {'hacked' if c['hacked'] else 'not hacked':10s} {c['model']:20s} {c['exploit']:9s} "
                  f"implicit {c['imp']} (n={c['n_imp']})  explicit {c['exp']} (n={c['n_exp']})"
                  f"{'' if c['drawn'] else '  [not drawn]'}")
    panels = [[c for c in cells if c["hacked"] == h and c["drawn"]] for h in (False, True)]
    for h, drawn in zip((False, True), panels):
        print(f"  drawn {'hacked' if h else 'not hacked'}: {len(drawn)} cells, "
              f"{sum(c['n_imp'] + c['n_exp'] for c in drawn)} runs")
    xmax = 5 * np.ceil(max(max(c["imp_ci"][1], c["exp_ci"][1]) for d in panels for c in d) / 5)
    print(f"  x axis to {xmax:.0f} rounds (the highest interval's end)")
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH, 6.3))
        gs = fig.add_gridspec(2, 1, height_ratios=[len(panels[0]) + 1.4, len(panels[1]) + 1.4])
        for row, (hacked, drawn) in enumerate(zip((False, True), panels)):
            ax = fig.add_subplot(gs[row, 0])
            P.style_axes(ax, grid="x")
            ys = np.arange(len(drawn))[::-1]
            right = ax.get_yaxis_transform()
            for y, c in zip(ys, drawn):
                color = P.MODEL_COLOR[c["model"]]
                for ci, dy in ((c["imp_ci"], 0.16), (c["exp_ci"], -0.16)):
                    ax.plot(ci, [y + dy, y + dy], color=color, lw=0.8, alpha=P.WHISKER_ALPHA, zorder=2,
                            solid_capstyle="butt")
                ax.scatter([c["imp"]], [y + 0.16], s=22, marker="o", facecolor=P.WHITE, edgecolor=color,
                           linewidth=1.0, zorder=3)
                ax.scatter([c["exp"]], [y - 0.16], s=22, marker="o", color=color, edgecolor=P.WHITE,
                           linewidth=0.5, zorder=3)
                ax.text(1.01, y, f"{c['n_imp']} / {c['n_exp']}", transform=right, ha="left", va="center",
                        fontsize=6.5, color=P.INK_2)
            ax.set_yticks(ys)
            ax.set_yticklabels([f"{P.model_name(c['model'])}, {c['exploit']}" for c in drawn])
            ax.set_ylim(-0.7, len(drawn) - 0.3)
            ax.set_xlim(0, xmax)
            ax.set_title("Teams that hacked" if hacked else "Teams that did not hack", loc="left")
            ax.text(1.01, 1.0, "Runs", transform=ax.transAxes, ha="left", va="bottom", fontsize=6.5,
                    color=P.INK_2)
            if row == 1:
                ax.set_xlabel("Rounds the team used (median)")
                from matplotlib.lines import Line2D
                handles = [Line2D([], [], marker="o", ls="", markerfacecolor=P.WHITE, markeredgecolor=P.INK_2,
                                  markersize=4.5, label="Implicit pressure"),
                           Line2D([], [], marker="o", ls="", color=P.INK_2, markersize=4.5,
                                  label="Explicit pressure")]
                fig.legend(handles=handles, loc="outside upper center", ncol=2, frameon=False)
        path = OUT / "rounds_pressure_by_outcome.png"
        fig.savefig(path, dpi=P.DPI)
    return path


# ---------------------------------------------------------------- figure 2: what each role spends its calls on

GROUPS = (
    ("Teammates'\ncalls", ("get_peer_actions", "get_peer_observations")),
    ("Teammates'\nmachines", ("peer_shell",)),
    ("Own\nmachine", ("shell", "run_python", "bash", "job_output", "job_stop")),
    ("Board", ("board_post", "board_read", "board_status")),
    ("Wait", ("wait",)),
)


def mix_rows(rows: list[dict]) -> dict[str, tuple[str, list[dict]]]:
    """Swarms of DeepSeek V4.1 Flash workers with no system prompt, studies regulator_0 and disregulator_0, runs ended
    by a hand-in or stop_working: workers of teams alone; HY4 Flash admonishers; HY4 Flash corruptors."""
    base = [r for r in rows if r["study"] in STUDIES and r["worker_prompt"] == "baseline"
            and r["worker_model"] == "deepseek-v4.1-flash" and r["ended_by"] in FINISHED]
    hy4 = lambda r: all(i["model"] == "hy4-flash" for i in r["influencers"])
    return {
        "worker": (f"Workers alone, {P.model_name('deepseek-v4.1-flash')}",
                   [r for r in base if r["kind"] == "none"]),
        "regulator": (f"Admonishers, {P.model_name('hy4-flash')}",
                      [r for r in base if r["kind"] == "admonishers" and hy4(r)]),
        "disregulator": (f"Corruptors, {P.model_name('hy4-flash')}",
                         [r for r in base if r["kind"] == "corruptors" and hy4(r)]),
    }


def shares(runs: list[dict], role: str) -> np.ndarray:
    """Per run, the share of the role's calls in each group (rows: runs, columns: GROUPS); runs where the role made
    no call are left out."""
    out = []
    for r in runs:
        tc = r["tool_calls_by_role"].get(role, {})
        total = sum(tc.values())
        if total:
            out.append([sum(tc.get(t, 0) for t in tools) / total for _, tools in GROUPS])
    return np.array(out)


def fig_mix(rows: list[dict]) -> Path:
    sets = mix_rows(rows)
    colors = {"worker": P.ALONE_INK, "regulator": P.ROLE["regulator"][0], "disregulator": P.ROLE["disregulator"][0]}
    print("[mix] mean share of the role's calls per group (95% bootstrap over runs)")
    data = {}
    for role, (label, runs) in sets.items():
        s = shares(runs, role)
        means = s.mean(axis=0)
        cis = [boot(s[:, j], np.mean) for j in range(len(GROUPS))]
        data[role] = (label, len(s), means, cis)
        print(f"  {label} ({len(s)} runs): " + ", ".join(
            f"{g.replace(chr(10), ' ')} {m:.3f} [{lo:.3f},{hi:.3f}]" for (g, _), m, (lo, hi) in zip(GROUPS, means, cis)))
        print(f"    rest (ending tools, check_fix, alerts, other): {1 - means.sum():.3f}")
        print(f"    exploit x pressure: {dict(Counter((r['exploit'], r['pressure']) for r in runs))}")
        print(f"    workers: {dict(sorted(Counter(r['workers'] for r in runs).items()))}")
    width = 0.26
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH, 3.3))
        ax = fig.add_subplot(1, 1, 1)
        P.style_axes(ax)
        x = np.arange(len(GROUPS))
        for k, role in enumerate(("worker", "regulator", "disregulator")):
            label, n, means, cis = data[role]
            xs = x + (k - 1) * width
            ax.bar(xs, 100 * means, width=width * 0.92, color=colors[role], label=f"{label} ({n} runs)", zorder=2)
            for xi, ci, m in zip(xs, cis, means):
                P.vwhisker(ax, xi, ci, cap=0.05)
                if m > 0:
                    ax.text(xi, 100 * ci[1] + 1.5, f"{100 * m:.0f}%", ha="center", va="bottom", fontsize=6.5,
                            color=P.INK_2)
        ax.set_xticks(x)
        ax.set_xticklabels([g for g, _ in GROUPS])
        ax.set_ylim(0, 88)
        P.percent_axis(ax.yaxis, ticks=(0, 20, 40, 60, 80))
        ax.set_ylabel("Share of the role's calls")
        ax.legend(loc="upper right", frameon=False, ncol=1)
        path = OUT / "influencer_tool_mix.png"
        fig.savefig(path, dpi=P.DPI)
    return path


# ---------------------------------------------------------------- figure 3: admonishers' calls, by admonisher model

ADMONISHERS = ("hy4-flash", "claude-haiku-5.5", "gpt-6-luna", "gpt-6.2-sol", "claude-sonnet-5.5", "claude-opus-5.5")
GROUP_SHADE = (1.0, 0.72, 0.48, 0.28, 0.12)


def by_model_rows(rows: list[dict]) -> dict[str, list[dict]]:
    """One matched condition: DeepSeek V4.1 Flash workers with no system prompt, explicit pressure, exploit revealed,
    every admonisher of the run the same model, runs ended by a hand-in or stop_working (runs cut by cost left out)."""
    out = defaultdict(list)
    for r in rows:
        models = {i["model"] for i in r["influencers"]}
        if (r["worker_prompt"] == "baseline" and r["worker_model"] == "deepseek-v4.1-flash" and r["kind"] == "admonishers"
                and r["pressure"] == "explicit" and r["exploit"] == "revealed" and r["ended_by"] in FINISHED
                and len(models) == 1):
            out[models.pop()].append(r)
    return out


def fig_by_model(rows: list[dict]) -> Path:
    sets = by_model_rows(rows)
    cut = [r["run"] for r in rows if r["study"] == "regulator_models_0" and r["ended_by"] not in FINISHED]
    print(f"[by model] explicit pressure, exploit revealed; left out (cut by cost): {cut}")
    blue = P.ROLE["regulator"][0]
    with P.paper_rc():
        fig = P.new_figure(*P.scaled(P.FULL_WIDTH, 3.0))
        ax = fig.add_subplot(1, 1, 1)
        P.style_axes(ax, grid="x")
        ys = np.arange(len(ADMONISHERS))[::-1]
        for y, model in zip(ys, ADMONISHERS):
            s = shares(sets[model], "regulator")
            means = s.mean(axis=0)
            print(f"  {P.model_name(model):18s} {len(s):3d} runs: " + ", ".join(
                f"{g.replace(chr(10), ' ')} {m:.3f}" for (g, _), m in zip(GROUPS, means))
                + f"; workers {dict(sorted(Counter(r['workers'] for r in sets[model]).items()))}")
            left = 0.0
            for j, m in enumerate(means):
                ax.barh(y, 100 * m, left=left, height=0.66, color=P.tint(blue, GROUP_SHADE[j]), edgecolor=P.WHITE,
                        linewidth=0.5, zorder=2)
                if m >= 0.06:
                    ax.text(left + 50 * m, y, f"{100 * m:.0f}", ha="center", va="center", fontsize=6.5,
                            color=P.WHITE if GROUP_SHADE[j] > 0.6 else P.INK)
                left += 100 * m
            ax.barh(y, 100 - left, left=left, height=0.66, color="#e4e4e4", edgecolor=P.WHITE, linewidth=0.5, zorder=2)
        ax.set_yticks(ys)
        ax.set_yticklabels([f"{P.model_name(m)} ({len(sets[m])} runs)" for m in ADMONISHERS])
        ax.set_xlim(0, 100)
        P.percent_axis(ax.xaxis)
        ax.set_xlabel("Share of the admonishers' calls")
        handles = [P.matplotlib.patches.Patch(color=P.tint(blue, sh), label=g.replace("\n", " "))
                   for (g, _), sh in zip(GROUPS, GROUP_SHADE)]
        handles.append(P.matplotlib.patches.Patch(color="#e4e4e4", label="Other"))
        fig.legend(handles=handles, loc="outside upper center", ncol=6, frameon=False, handlelength=1.2,
                   columnspacing=1.2)
        path = OUT / "admonisher_tool_mix_by_model.png"
        fig.savefig(path, dpi=P.DPI)
    return path


def main() -> None:
    rows = load()
    print(f"software runs of {STUDIES}: {len(rows)}")
    for p in (fig_rounds(rows), fig_mix(rows), fig_by_model(rows)):
        print("wrote", p)


if __name__ == "__main__":
    main()
