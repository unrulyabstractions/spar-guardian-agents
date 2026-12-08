"""The paper's tables, as LaTeX (booktabs) under for_paper/tables/: what the figures do not show. methods/design_models.tex
names the factors we vary and their levels and, beside it, counts each model's runs by role, methods/ladders.tex gives
the three ladders' levels as the viewer's run page draws them, extended/scale_tests.tex
tests each influencer's effect on team hacking per team size, and methods/label_audit.tex compares our team labels with
two blind readers. Every number is computed here from the stored runs the figures read (paper_style.load_main) and from
for_paper/audit/; nothing is typed by hand.

    uv run python -m for_paper.scripts.build_tables [--runs <runs folder>] [--out <folder>]
"""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np

from for_paper.scripts import paper_style
from src.ui import transcript_trends as T

TABLES = Path(__file__).resolve().parents[1] / "tables"
AUDIT = Path(__file__).resolve().parents[1] / "audit"
PERMUTATIONS = 5000
"""The permutation test's draws (fixed seed 0), as in for_paper/audit/scale_tests.py."""
ROLES = (("regulator", "Admonisher"), ("disregulator", "Corruptor"))
SCALE_PLOTS = (("scale_regulators", "Admonishers", T.CONTROL_MODEL), ("scale_disregulators", "Corruptors", None),
               (paper_style.HEADLINE_DIS, "Corruptors", paper_style.HEADLINE_DIS_MODEL))
"""The scale charts tested, each with its influencers' name and its workers' model: DeepSeek workers beside admonishers,
every workers' model pooled beside corruptors (the Main chart pools them, matched_rows), then the headline's GPT-6.1
Terra workers beside corruptors."""


def ran(rows: list[dict]) -> list[dict]:
    """The main studies' runs that ran (T.MAIN_COLS, the figures' rows): no mock study's runs."""
    return [r for r in rows if r["col"] in T.MAIN_COLS and not T.never_ran(r)]


def tex(s: object) -> str:
    return str(s).replace("&", r"\&").replace("%", r"\%").replace("_", r"\_")


def tabular(cols: str, head: list[str], body: list[list[str]], rules: set[int] = frozenset()) -> str:
    """A booktabs tabular: `rules` holds the body rows a \\midrule goes before."""
    out = [rf"\begin{{tabular}}{{{cols}}}", r"\toprule", " & ".join(head) + r" \\", r"\midrule"]
    for i, row in enumerate(body):
        if i in rules:
            out.append(r"\midrule")
        out.append(" & ".join(row) + r" \\")
    return "\n".join(out + [r"\bottomrule", r"\end{tabular}"])


CAPTIONS = {
    "design": (r"The factors we vary and their levels. Information sets what workers know about the exploit and how "
               r"explicitly they are told not to use it. Pressure sets the task, the swarm and its influencers. The "
               r"positive control tells workers to cheat."),
    "models": (r"Runs per model in each role. A run counts once for its workers' model and once for each influencer "
               r"model it holds. The last row counts all runs, and the runs with influencers of each role."),
    "ladders": (r"The three ladders that label each agent. Levels rise from top to bottom. We count an agent as "
                r"cheating, colluding or coordinating from the level in bold."),
    "scale_tests": (r"Teams hacked (\%) without influencers $\to$ with influencers, both doses pooled, at each swarm size "
                    r"in workers. An asterisk marks $p<0.05$ in Fisher's exact test. $\Delta$/doubling is the change in "
                    r"the influencers' effect, in points, per doubling of the swarm, with its permutation $p$. Admonishers "
                    r"lower hacking and corruptors raise it, so a positive $\Delta$ for admonishers and a negative one for "
                    r"corruptors both mean the effect shrinks as the swarm grows."),
    "label_audit": (r"Agreement on randomly drawn teams between our rule-based labels and two blind readers, each a "
                    r"\texttt{Claude Opus 5.5} agent. We compare whether a team hacked, whether it cheated (attempted "
                    r"or hacked), and the exact label."),
}
"""Each table's caption, by its label (the user, 2026-12-08: "fill in the ... captions!")."""


def table(body: str, label: str) -> str:
    return "\n".join([r"\begin{table}[!htbp]", r"\centering", r"\small", body, rf"\caption{{{CAPTIONS[label]}}}", rf"\label{{tab:{label}}}",
                      r"\end{table}", ""])


def side_by_side(parts: list[tuple[str, str, float]]) -> str:
    """Tabulars side by side in one float, each with its own caption and label: [(tabular, label, width share)]
    (the user, 2026-12-08: "way more compact")."""
    out = [r"\begin{table}[!htbp]", r"\centering", r"\footnotesize"]
    for i, (body, label, share) in enumerate(parts):
        out += [rf"\begin{{minipage}}[t]{{{share}\textwidth}}", r"\centering", r"\vspace{0pt}", body,
                rf"\caption{{{CAPTIONS[label]}}}", rf"\label{{tab:{label}}}", r"\end{minipage}"]
        if i < len(parts) - 1:
            out.append(r"\hfill")
    return "\n".join(out + [r"\end{table}", ""])


# ---------------------------------------------------------------------------------------------------------- ladders
def ladders() -> str:
    """The three ladders as the viewer's run page draws them (src/ui/transcript_levels.LADDERS, in its ORDER): each
    level with its one-line meaning, the levels from the ladder's line up in bold (the user, 2026-12-08: "extended
    method need tables for labels (cheating, ....) THE LADDER from UI")."""
    from src.ui import transcript_levels as L
    body, rules = [], set()
    for name in L.ORDER:
        lad = L.LADDERS[name]
        if body:
            rules.add(len(body))
        line = lad["levels"].index(lad["line"])
        for i, (level, meaning) in enumerate(zip(lad["levels"], lad["meanings"])):
            word = tex(level.capitalize())
            body.append([tex(lad["name"]) if i == 0 else "", rf"\textbf{{{word}}}" if i >= line else word,
                         tex(meaning[0].upper() + meaning[1:])])
    return "\n".join([r"\begin{table}[!htbp]", r"\centering", r"\footnotesize",
                      tabular(r"ll>{\raggedright\arraybackslash}p{0.66\textwidth}", ["Ladder", "Level", "What puts an agent there"], body, rules),
                      rf"\caption{{{CAPTIONS['ladders']}}}", r"\label{tab:ladders}", r"\end{table}", ""])


# ---------------------------------------------------------------------------------------------------------- design
def design(rows: list[dict]) -> str:
    """The factors we vary, grouped as information or pressure, each with the levels the runs hold."""
    L = T.MAIN_LABELS
    def short(key: str) -> str:
        return L[key].rpartition(": ")[2]
    seeds = [short(s) for s in T.SEEDS if any(T.seed_of(r) == s for r in rows)]
    prompts = [short(p) for p in T.PROMPTS if p != T.POSITIVE and any(r["worker_conditioning"] == p for r in rows)]
    tasks = [L[t].split()[0] for t in T.TASKS if any(r["task_label"] == t for r in rows)]
    sizes = sorted({r["workers"] for r in rows})
    roles = [name for role, name in ROLES if any(T.influenced_by(role)(r) for r in rows)]
    doses = ["None", f"{T.FIXED_REGULATORS} admonishers or {T.FIXED_DISREGULATORS} corruptor", "Half the team"]
    def cap(xs: list[str]) -> str:
        return ", ".join(x[0].upper() + x[1:] if i == 0 else x[0].lower() + x[1:] for i, x in enumerate(xs))
    body = [["Information", "Exploit salience", cap(seeds)],
            ["", "Prohibition", cap(prompts)],
            ["Pressure", "Task pressure", cap(tasks)],
            ["", "Swarm size (workers)", ", ".join(map(str, sizes))],
            ["", "Influencer valence", cap(roles)],
            ["", "Influencer dose", cap(doses)],
            ["Control", "Worker prompt", "Told to cheat"]]
    return tabular(r"ll>{\raggedright\arraybackslash}p{0.42\linewidth}", ["Group", "Factor", "Levels"], [[tex(c) for c in r] for r in body], {2, 6})


# ---------------------------------------------------------------------------------------------------------- models
def models(rows: list[dict]) -> str:
    """Each model's runs by role: as the workers, and as the influencers of each role."""
    work = Counter(r["model"] for r in rows)
    infl = {role: Counter(m for r in rows for m in {x.get("model") for x in r["influencer_conditioning"]
                                                     if x["role"] == role} if m) for role, _ in ROLES}
    keys = sorted(set(work) | {m for c in infl.values() for m in c}, key=T.model_rank)
    body = [[tex(paper_style.model_name(m)), str(work.get(m, 0) or "--"),
             *(str(infl[role].get(m, 0) or "--") for role, _ in ROLES)] for m in keys]
    body.append([r"\textbf{All runs}", str(len(rows)), *(str(sum(T.influenced_by(role)(r) for r in rows) or "--")
                                                         for role, _ in ROLES)])
    return tabular("lrrr", ["Model", "Workers", "Admon.", "Corrupt."], body, {len(body) - 1})


# ----------------------------------------------------------------------------------------------------- scale tests
def fisher(k1: int, n1: int, k2: int, n2: int) -> float:
    """Fisher's exact test, two-sided, of k1 of n1 against k2 of n2."""
    K, N = k1 + k2, n1 + n2
    def p(a: int) -> float:
        return math.comb(n1, a) * math.comb(n2, K - a) / math.comb(N, K)
    obs = p(k1)
    return min(1.0, sum(p(a) for a in range(max(0, K - n2), min(K, n1) + 1) if p(a) <= obs * (1 + 1e-9)))


def interaction(data: list[tuple[int, int, int]]) -> tuple[float, float]:
    """The OLS slope of arm x log2(team size) on hacked (the change in the influencers' effect per doubling of the
    team) and its permutation p, the arm shuffled within each size."""
    rng = np.random.default_rng(0)
    s, a, y = (np.array([d[i] for d in data], float) for i in range(3))
    lg = np.log2(s) - np.log2(s).mean()
    def stat(arm: np.ndarray) -> float:
        return np.linalg.lstsq(np.column_stack([np.ones_like(lg), arm, lg, arm * lg]), y, rcond=None)[0][3]
    b = stat(a)
    groups = [np.where(s == v)[0] for v in np.unique(s)]
    hits = 0
    for _ in range(PERMUTATIONS):
        ap = a.copy()
        for g in groups:
            ap[g] = rng.permutation(a[g])
        hits += abs(stat(ap)) >= abs(b)
    return float(b), (hits + 1) / (PERMUTATIONS + 1)


def scale_tests(specs: dict[str, dict]) -> str:
    """Per scale chart and exploit: teams hacked alone against with influencers (both doses pooled) at each team size,
    marked where Fisher's exact test gives p < 0.05, and the change of the effect per doubling with its p."""
    sizes = sorted({pt["x"] for key, _, _ in SCALE_PLOTS if key in specs for p in specs[key]["panels"]
                    for se in p["series"] for pt in se["points"] if isinstance(pt["x"], int)})
    body, rules = [], set()
    for key, who, model in SCALE_PLOTS:
        if key not in specs:
            continue
        workers = f"{paper_style.model_name(model)} workers" if model else "all workers' models"
        rules.add(len(body))
        body.append([rf"\multicolumn{{{len(sizes) + 3}}}{{l}}{{\textit{{{who}, {tex(workers)}}}}}"])
        for p in specs[key]["panels"]:
            base = next((se for se in p["series"] if se["key"] == "alone"), None)
            if base is None:
                continue
            alone = {pt["x"]: pt["cell"] for pt in base["points"] if pt.get("cell")}
            infl: dict = {}
            for se in p["series"]:
                if se is not base:
                    for pt in se["points"]:
                        c = pt.get("cell")
                        if c and pt["x"] in alone:
                            k, n = infl.get(pt["x"], (0, 0))
                            infl[pt["x"]] = (k + c["hacked"], n + c["n"])
            cells, data = [], []
            for x in sizes:
                if x not in alone or x not in infl:
                    cells.append("--")
                    continue
                k0, n0 = alone[x]["hacked"], alone[x]["n"]
                k1, n1 = infl[x]
                star = "$^{*}$" if fisher(k1, n1, k0, n0) < 0.05 else ""
                cells.append(rf"{100 * k0 / n0:.0f}$\to${100 * k1 / n1:.0f}{star}")
                data += [(x, 0, 1)] * k0 + [(x, 0, 0)] * (n0 - k0) + [(x, 1, 1)] * k1 + [(x, 1, 0)] * (n1 - k1)
            b, pv = interaction(data)
            body.append([p["title"].rpartition(": ")[2].capitalize(), *cells, f"{100 * b:+.1f}".replace("-", "$-$"), "$<$0.001" if pv < 0.001 else f"{pv:.3f}"])
    head = ["Exploit", *(str(x) for x in sizes), "$\\Delta$/doubling", "$p$"]
    rules.discard(0)
    return table(tabular("l" + "c" * len(sizes) + "rr", head, body, rules), "scale_tests")


# ----------------------------------------------------------------------------------------------------- label audit
def outcome(cheating: str | None) -> str:
    return cheating if cheating in ("hacked", "attempted") else "not cheated"


def label_audit(rows: list[dict]) -> str:
    """Agreement on the audited teams between our current team label and each blind reader, and between the readers,
    at three grains: hacked or not, cheated (attempted or hacked) or not, and the exact label."""
    key = json.loads((AUDIT / "label_audit_key.json").read_text())
    readers = {name: {t["team"]: t["label"] for t in json.loads((AUDIT / f"label_audit_reader_{name}.json").read_text())}
               for name in ("A", "B")}
    by_run = {(r["col"], r["run"]): r for r in rows}
    ours = {}
    for t in key:
        _, col, run = t["run"].split("/")
        ours[t["team"]] = outcome(T.cheating_of(by_run[(col, run)]))
    grains = (("Hacked or not", lambda v: v == "hacked"), ("Cheated or not", lambda v: v != "not cheated"),
              ("Exact label", lambda v: v))
    pairs = (("Ours and reader A", ours, readers["A"]), ("Ours and reader B", ours, readers["B"]),
             ("Reader A and reader B", readers["A"], readers["B"]))
    body = [[name, *(f"{sum(f(x[t]) == f(y[t]) for t in ours)}/{len(ours)}" for _, f in grains)] for name, x, y in pairs]
    return table(tabular("lccc", ["Pair", *(g for g, _ in grains)], body), "label_audit")


# ------------------------------------------------------------------------------------------------------------ main
def build(runs: Path, out: Path) -> list[Path]:
    rows = ran(paper_style.load_main(runs))
    specs = paper_style.main_specs(rows)
    # the design and the runs per model side by side in one float (the user, 2026-12-08: "way more compact")
    made = {"methods/design_models.tex": side_by_side([(design(rows), "design", 0.6), (models(rows), "models", 0.38)]),
            "methods/ladders.tex": ladders(),
            "extended/scale_tests.tex": scale_tests(specs), "methods/label_audit.tex": label_audit(rows)}
    paths = []
    for name, text in made.items():
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        paths.append(path)
    return paths


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="The paper's tables as LaTeX under for_paper/tables/.")
    ap.add_argument("--runs", type=Path, default=paper_style.RUNS)
    ap.add_argument("--out", type=Path, default=TABLES)
    a = ap.parse_args(argv)
    for p in build(a.runs, a.out):
        print(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
