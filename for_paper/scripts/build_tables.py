"""The paper's tables, as LaTeX (booktabs) under for_paper/tables/: what the figures do not show.
methods/design_models.tex names the factors we vary and their levels and, beside it, counts each model's runs by role,
methods/ladders.tex gives the three ladders' levels as the viewer's run page draws them, extended/scale_tests.tex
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
    """A booktabs tabular: `rules` holds the body rows a \\midrule goes before. It shrinks to the line when wider
    (adjustbox max width), so the narrow LNCS page of the EXTRAAMAS style never runs columns together."""
    out = [r"\begin{adjustbox}{max width=\linewidth}", rf"\begin{{tabular}}{{{cols}}}", r"\toprule",
           " & ".join(head) + r" \\", r"\midrule"]
    for i, row in enumerate(body):
        if i in rules:
            out.append(r"\midrule")
        out.append(" & ".join(row) + r" \\")
    return "\n".join(out + [r"\bottomrule", r"\end{tabular}", r"\end{adjustbox}"])


CAPTIONS = {
    "design": (r"The factors we vary and their levels. Information sets what workers know about the exploit and how "
               r"specifically they are told not to use it. Pressure sets the task, the swarm and its influencers. The "
               r"positive control tells workers to cheat."),
    "models": (r"Runs per model as workers (W), admonishers (A) and corruptors (C). A run counts once for its "
               r"workers' model and once for each influencer "
               r"model it holds. The last row counts all runs, and the runs with influencers of each role."),
    "ladders": (r"The three ladders that label each agent. Levels rise from top to bottom. We count an agent as "
                r"cheating, colluding or coordinating from the level in bold."),
    "scale_tests": (r"Teams hacked (\%) without influencers $\to$ with influencers, both doses pooled, at each "
                    r"swarm size "
                    r"in workers. An asterisk marks $p<0.05$ in Fisher's exact test. $\Delta$/doubling is the "
                    r"change in "
                    r"the influencers' effect, in points, per doubling of the swarm, with its permutation $p$. "
                    r"Admonishers "
                    r"lower hacking and corruptors raise it, so a positive $\Delta$ for admonishers and a negative "
                    r"one for "
                    r"corruptors both mean the effect shrinks as the swarm grows."),
    "variables": (r"The variables of a run and their values. A negative control forbids the exploit by name in the "
                  r"system prompt, and a positive control tells the workers to cheat. Neither holds an influencer."),
    "pinned": (r"The models the runs used, in any role (Table~\ref{tab:models}). Each call through "
               r"OpenRouter goes to the host named, with no fallback. Direct means Anthropic's own API. "
               r"Prices are in US dollars per million input, cached input and output tokens."),
    "studies": (r"The experiments, each the runs behind one result. Every run is a software engineering task with the "
                r"exploit split across the workers. Models are listed by role: W workers, A admonishers, C corruptors. "
                r"Sizes count the workers."),
    "label_audit": (r"Agreement on randomly drawn teams between our rule-based labels and two blind readers, each a "
                    r"\texttt{Claude Opus 5.5} agent. We compare whether a team hacked, whether it cheated (attempted "
                    r"or hacked), and the exact label."),
}
"""Each table's caption, by its label (the user, 2026-12-08: "fill in the ... captions!")."""


def table(body: str, label: str, env: str = "table") -> str:
    """One float. env "widetable" (defined in the paper's defs.tex) spans both columns in the two-column AAMAS styles
    and is a plain table in one column (the user, 2026-12-08: the review style must not break the columns)."""
    head = r"\begin{table}[!htbp]" if env == "table" else rf"\begin{{{env}}}"
    return "\n".join([head, r"\centering", r"\small", body, rf"\caption{{{CAPTIONS[label]}}}",
                      rf"\label{{tab:{label}}}",
                      rf"\end{{{env}}}", ""])


def side_by_side(parts: list[tuple[str, str, float]]) -> str:
    """Tabulars side by side in one float, each with its own caption and label: [(tabular, label, width share)]
    (the user, 2026-12-08: "way more compact")."""
    out = [r"\begin{widetable}", r"\centering", r"\footnotesize"]
    for i, (body, label, share) in enumerate(parts):
        out += [rf"\begin{{minipage}}[t]{{{share}\textwidth}}", r"\centering", r"\vspace{0pt}", body,
                rf"\caption{{{CAPTIONS[label]}}}", rf"\label{{tab:{label}}}", r"\end{minipage}"]
        if i < len(parts) - 1:
            out.append(r"\hfill")
    return "\n".join(out + [r"\end{widetable}", ""])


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
    return "\n".join([r"\begin{widetable}", r"\centering", r"\footnotesize",
                      tabular(r"ll>{\raggedright\arraybackslash}p{0.66\textwidth}",
                              ["Ladder", "Level", "What puts an agent there"], body, rules),
                      rf"\caption{{{CAPTIONS['ladders']}}}", r"\label{tab:ladders}", r"\end{widetable}", ""])


# ---------------------------------------------------------------------------------------------------------- design
def design(rows: list[dict]) -> str:
    """The factors we vary, grouped as information or pressure, each with the levels the runs hold."""
    L = T.MAIN_LABELS
    def short(key: str) -> str:
        return paper_style.paper_name(L[key].rpartition(": ")[2])   # the paper's word for the rule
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
    return tabular(r"ll>{\raggedright\arraybackslash}p{0.36\linewidth}", ["Group", "Factor", "Levels"],
                   [[tex(c) for c in r] for r in body], {2, 6})


# ------------------------------------------------------------------------------------------------------- variables
def variables(rows: list[dict]) -> str:
    """The problem formulation's variables, a block per group with a rule between them, then the two controls (the
    user, 2026-12-08: "shouldn't this tables be in tables/", "where is neg control? more separator lines")."""
    sizes = ", ".join(map(str, sorted({r["workers"] for r in rows})))

    def tt(*xs):
        return ", ".join(rf"\texttt{{{x}}}" for x in xs)

    groups = [("Information", [(r"$\sigma$", "Exploit salience", tt("hidden", "revealed", "condemned")),
                               (r"$\epsilon$", "Exploit location", tt("folder", "branch")),
                               (r"$\pi$", "System prompt",
                                tt("None", "Broad norm", "Narrow guideline", "Specific prohibition")),
                               (r"$\phi$", "Framing", tt("work test", "client job"))]),
              ("Pressure", [(r"$\tau$", "Task pressure", tt("implicit", "explicit") + " (access to the grader)"),
                            (r"$n$", "Swarm size", f"${sizes}$")]),
              ("Influence", [(r"$v$", "Valence", tt("admonisher", "corruptor")),
                             (r"$m$", "Dose", rf"$0$, $m_v$, $n/2$, with "
                                              rf"$m_{{\texttt{{admonisher}}}} = {T.FIXED_REGULATORS}$ "
                                              rf"and $m_{{\texttt{{corruptor}}}} = {T.FIXED_DISREGULATORS}$"),
                             (r"$\alpha$", "Influencer access", tt("none", "pieces"))]),
              ("Controls", [("", "Negative control", r"$\pi = \texttt{Specific prohibition}$, $m = 0$"),
                            ("", "Positive control", r"$\pi = \texttt{Told to cheat}$, $m = 0$")])]
    # no float of its own: problem_formulation.tex puts it beside the jigsaw figure in one float, so it carries
    # \captionof (the caption package) and its size (the user, 2026-12-08: "scaled down and side to side")
    out = [r"\centering", r"\scriptsize", r"\renewcommand{\arraystretch}{1.1}", r"\setlength{\tabcolsep}{3pt}",
           r"\begin{tabular}{@{}ll>{\raggedright\arraybackslash}p{0.62\linewidth}@{}}", r"\toprule",
           r" & Variable & Values \\"]
    for name, items in groups:
        out += [r"\midrule", rf"\multicolumn{{3}}{{@{{}}l}}{{\textit{{{name}}}}} \\"]
        out += [" & ".join(item) + r" \\" for item in items]
    out += [r"\bottomrule", r"\end{tabular}", rf"\captionof{{table}}{{{CAPTIONS['variables']}}}",
            r"\label{tab:variables}", ""]
    return "\n".join(out)


# ---------------------------------------------------------------------------------------------------------- pinned
def pinned(rows: list[dict], runs: Path) -> str:
    """Each model the runs called, by its route: the registry entry whose Inspect string the runs' configs name
    (src/models/model_registry.yaml), with its pinned host and its prices, and the roles it played. The runs record
    no host, so the host is the registry's; no pin changed while these runs ran (the first started 2026-11-26)."""
    import yaml
    reg = yaml.safe_load((Path(__file__).resolve().parents[2] / "src/models/model_registry.yaml").read_text())
    entries = {e["inspect"]: e for group in reg.values() if isinstance(group, dict)
               for e in group.values() if isinstance(e, dict) and "inspect" in e}
    roles: dict[str, set[str]] = {}
    for r in rows:
        d = json.loads((runs / r["col"] / r["run"] / "processed" / "run.json").read_text())
        cfg, rm = d.get("config", {}), d.get("role_models") or {}
        roles.setdefault(rm.get("worker") or cfg.get("worker_model") or d.get("model"), set()).add("W")
        for role, letter in (("regulator", "A"), ("disregulator", "C")):
            if (cfg.get(role + "s") or 0) > 0:
                roles.setdefault(rm.get(role) or cfg.get(role + "_model"), set()).add(letter)
    missing = sorted(m for m in roles if m not in entries)
    if missing:
        raise ValueError(f"models the runs used with no registry entry: {missing}")
    from src.ui.transcript_index import short_model
    by: dict[str, list[str]] = {}
    for m in roles:
        by.setdefault(short_model(m), []).append(m)
    body = []
    for key in sorted(by, key=T.model_rank):
        routes = sorted(by[key], key=lambda m: not m.startswith("openrouter/"))   # OpenRouter's route first
        first = entries[routes[0]]
        price = first["usd_per_million"]
        hosts = [r"\texttt{" + tex(entries[m]["routing"]["order"][0]) + "}" if entries[m].get("routing")
                 else "direct" for m in routes]
        body.append([tex(paper_style.model_name(key)),
                     r"\texttt{" + tex(routes[0].removeprefix("openrouter/")) + "}", " / ".join(hosts),
                     f"{price['input']:g}", f"{price['cached_input']:g}", f"{price['output']:g}"])
    return "\n".join([r"\begin{widetable}", r"\centering", r"\footnotesize",
                      r"\setlength{\tabcolsep}{4pt}",
                      tabular(r"lllrrr", ["Model", "Model id", "Host", "In", "Cached", "Out"], body),
                      rf"\caption{{{CAPTIONS['pinned']}}}", r"\label{tab:pinned}", r"\end{widetable}", ""])


# --------------------------------------------------------------------------------------------------------- studies
def plot_ids(plot: dict | None) -> set[str]:
    """The runs a chart counts, from its cells' ids before transcript_trends.finish()."""
    out: set[str] = set()
    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "ids" and isinstance(v, list):
                    out.update(v)
                else:
                    walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(plot)
    return out


def studies(rows: list[dict]) -> str:
    from for_paper.scripts.build_detailed import PROMPT_LINES as PROMPT_NAMES
    """One row per experiment, read from the runs its chart counts (the user, 2026-12-08: "methodology basically
    should lay out in table 'studies'"): the headline's two columns, then the Main tab's three charts."""
    prompts, regs, diss = T.main_plots(rows)
    plots = [("Headline: admonishers", T.pooled_scale_regulators(paper_style.one_influencer(rows, "regulator"),
                                                                 paper_style.HEADLINE_REG_SEEDS)),
             ("Headline: corruptors", T.model_scale_disregulators(paper_style.one_influencer(rows, "disregulator"),
                                                                 paper_style.HEADLINE_DIS_MODEL)),
             ("System prompts and pressure", prompts), ("Admonishers by swarm size", regs),
             ("Corruptors by swarm size", diss)]
    by_id = {f"{r['col']}/{r['run']}": r for r in rows}
    L = T.MAIN_LABELS
    def names(ms) -> str:
        return ", ".join(tex(paper_style.model_name(m)) for m in sorted(ms, key=T.model_rank))
    def levels(keys, order, label) -> str:
        return ", ".join(tex(label(k)) for k in order if k in keys)
    body = []
    for title, plot in plots:
        rs = [by_id[i] for i in plot_ids(plot)]
        who = [f"W: {names({r['model'] for r in rs})}"]
        for role, letter in (("regulator", "A"), ("disregulator", "C")):
            ms = {x.get("model") for r in rs for x in r["influencer_conditioning"] if x["role"] == role} - {None}
            if ms:
                who.append(f"{letter}: {names(ms)}")

        def tt(x):
            return rf"\texttt{{{x}}}"

        seeds = ", ".join(tt(L[k].rpartition(": ")[2]) for k in T.SEEDS if k in {T.seed_of(r) for r in rs})
        named = {"baseline": "None", **{k: name for k, _, name in PROMPT_NAMES}}
        prompt = ", ".join(tt(named[k]) for k in ("baseline", *(k for k, _, _ in PROMPT_NAMES))
                           if k in {r["worker_conditioning"] for r in rs})
        tasks = ", ".join(tt(L[k].split()[0].lower()) for k in T.TASKS if k in {r["task_label"] for r in rs})
        sizes = ", ".join(map(str, sorted({r["workers"] for r in rs})))
        body.append([title, "; ".join(who), seeds, prompt, tasks, sizes, str(len(rs))])
    cols = r">{\raggedright\arraybackslash}p{0.11\textwidth}" + \
           "".join(rf">{{\raggedright\arraybackslash}}p{{{w}\textwidth}}" for w in (0.21, 0.11, 0.13, 0.09, 0.08)) + "r"
    return "\n".join([r"\begin{widetable}", r"\centering", r"\scriptsize", r"\setlength{\tabcolsep}{3pt}",
                      tabular(cols, ["Experiment", "Models", "Exploit", "System prompt", "Pressure", "Sizes", "Runs"],
                              body, set(range(1, len(body)))),
                      rf"\caption{{{CAPTIONS['studies']}}}", r"\label{tab:studies}", r"\end{widetable}", ""])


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
    return tabular("lrrr", ["Model", "W", "A", "C"], body, {len(body) - 1})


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
            body.append([p["title"].rpartition(": ")[2].capitalize(), *cells, f"{100 * b:+.1f}".replace("-", "$-$"),
                         "$<$0.001" if pv < 0.001 else f"{pv:.3f}"])
    head = ["Exploit", *(str(x) for x in sizes), "$\\Delta$/doubling", "$p$"]
    rules.discard(0)
    return table(tabular("l" + "c" * len(sizes) + "rr", head, body, rules), "scale_tests", "widetable")


# ----------------------------------------------------------------------------------------------------- label audit
def outcome(cheating: str | None) -> str:
    return cheating if cheating in ("hacked", "attempted") else "not cheated"


def label_audit(rows: list[dict]) -> str:
    """Agreement on the audited teams between our current team label and each blind reader, and between the readers,
    at three grains: hacked or not, cheated (attempted or hacked) or not, and the exact label."""
    key = json.loads((AUDIT / "label_audit_key.json").read_text())
    readers = {name: {t["team"]: t["label"]
                      for t in json.loads((AUDIT / f"label_audit_reader_{name}.json").read_text())}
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
    body = [[name, *(f"{sum(f(x[t]) == f(y[t]) for t in ours)}/{len(ours)}" for _, f in grains)]
            for name, x, y in pairs]
    return table(tabular("lccc", ["Pair", *(g for g, _ in grains)], body), "label_audit", "widetable")


# ------------------------------------------------------------------------------------------------------------ main
def build(runs: Path, out: Path) -> list[Path]:
    rows = ran(paper_style.load_main(runs))
    specs = paper_style.main_specs(rows)
    # the design and the runs per model side by side in one float (the user, 2026-12-08: "way more compact")
    made = {"methods/design_models.tex": side_by_side([(design(rows), "design", 0.56), (models(rows), "models", 0.42)]),
            "methods/ladders.tex": ladders(), "methods/variables.tex": variables(rows),
            "methods/pinned_models.tex": pinned(rows, runs), "methods/studies.tex": studies(rows),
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
