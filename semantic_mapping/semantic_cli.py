"""The command line: python -m semantic_mapping <command> <experiment>, from the repository root, in its own project.

    plan        choose one run per cell, write out/<exp>/runs.json and rounds.jsonl, print the runs and each
                summarizer's cost; spends nothing
    summarize   summarize the rounds with every summarizer at once; prints the cost and stops unless --yes;
                --limit N takes N rounds spread over the experiment, for a trial
    embed       embed the raw rounds and every summarizer's summaries on the Mac; free
    compare     measure every source against the runs' labels: out/<exp>/compare.json, compare.md, figures/compare.png
    map         one source's map, groups and figures: out/<exp>/maps/<source>.json and figures/
    export      every source's map, summaries and scores for the explorer page: out/<exp>/explorer/<exp>.json
    paper       the paper figures' data (maps, projections, mean paths): out/<exp>/paper/
    factors     whether agents' paths on one summarizer's map differ by their labels and their runs' setup:
                out/<exp>/factors.json, factors.md, figures/factors.png (trajectory_factors.py)

The key for summarize is OPENROUTER_API_KEY from the environment (zsh -lic). The plan's cap_usd holds over every call
of the experiment, across runs of this command, through out/<exp>/ledger.jsonl.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from semantic_mapping import map_figures
from semantic_mapping.agent_rounds import AgentRound
from semantic_mapping.experiment_plan import Plan, choose_runs, load_plan, plan_rounds
from semantic_mapping.explorer_data import group_names, write_explorer_data, write_factors_data
from semantic_mapping.round_summaries import load_summaries, prompt, summarize, worst_case_usd
from semantic_mapping.semantic_maps import MapLayout, build_map, group_terms, groups
from semantic_mapping.spend_budget import Budget, ledger_spent
from semantic_mapping.summarizer_metrics import chance, grounded_share, margins, measure, named_share
from semantic_mapping.summary_embeddings import embed_source, source_texts, sources_with_text, summaries_file
from semantic_mapping.trajectory_factors import agent_paths, experiment_labels, factor_tests, seed_spread
from src.models import model_registry

EXPECTED_OUTPUT_TOKENS = 250
CHARS_PER_TOKEN_EXPECTED = 3.6
MIN_ROUNDS = 100


def estimate(plan: Plan, rounds: list[AgentRound], models: list[str]) -> list[dict]:
    """Each model's expected cost over these rounds and its worst case (every reservation at once)."""
    texts = prompt(plan.prompt)
    rows = []
    for model in models:
        prices = model_registry.usd_per_million(model)
        chars = [len(texts["system"]) + len(texts["user"]) + len(r.text) for r in rounds]
        expected = sum(model_registry.cost_usd(prices, int(c / CHARS_PER_TOKEN_EXPECTED), 0, EXPECTED_OUTPUT_TOKENS)
                       for c in chars)
        rows.append({"model": model, "rounds": len(rounds), "expected_usd": expected,
                     "worst_usd": sum(worst_case_usd(model, c) for c in chars)})
    return rows


def print_estimate(rows: list[dict], cap: float, spent: float) -> None:
    print(f"{'model':32} {'rounds':>6} {'expected $':>11} {'worst $':>9}")
    for row in rows:
        print(f"{row['model']:32} {row['rounds']:>6} {row['expected_usd']:>11.3f} {row['worst_usd']:>9.3f}")
    print(f"{'total':32} {'':>6} {sum(r['expected_usd'] for r in rows):>11.3f} "
          f"{sum(r['worst_usd'] for r in rows):>9.3f}   cap ${cap:.2f}, spent ${spent:.4f}")


def spread_sample(rounds: list[AgentRound], limit: int | None) -> list[AgentRound]:
    """limit rounds taken at even steps over the whole list, so a trial touches every run; all without a limit."""
    if not limit or limit >= len(rounds):
        return rounds
    step = len(rounds) / limit
    return [rounds[int(k * step)] for k in range(limit)]


def cmd_plan(plan: Plan, args) -> int:
    for run in choose_runs(plan, refresh=args.refresh):
        print(f"{run['run']:80} agents {run['agents']:>2}  rounds {run['rounds']:>4}  mid-run rises "
              f"{run['mid_rises']:>2}  end rungs {run['distinct_end_rungs']}")
    rounds = plan_rounds(plan)
    print(f"\n{len(rounds)} rounds in {plan.out / 'rounds.jsonl'}\n")
    print_estimate(estimate(plan, rounds, [*plan.summarizers, *filter(None, [plan.reference])]), plan.cap_usd,
                   ledger_spent(plan.out / "ledger.jsonl"))
    return 0


def cmd_summarize(plan: Plan, args) -> int:
    if plan.combine:
        raise SystemExit(f"{plan.name} joins {', '.join(plan.combine)}: summarize those")
    models = args.models.split(",") if args.models else [*plan.summarizers, *filter(None, [plan.reference])]
    rounds = spread_sample(plan_rounds(plan), args.limit)
    print_estimate(estimate(plan, rounds, models), plan.cap_usd, ledger_spent(plan.out / "ledger.jsonl"))
    if not args.yes:
        print("\nnothing spent: add --yes to summarize")
        return 0
    budget = Budget(plan.cap_usd, plan.out / "ledger.jsonl")

    def one(model: str) -> dict:
        result = summarize(rounds, model, summaries_file(plan, model), budget, workers=args.workers,
                           prompt_name=plan.prompt)
        print(f"{model}: {result['new']} new, {result['failed']} failed, {result['done']} summarized"
              f"{', stopped at the cap' if result['stopped'] else ''}; spent so far ${budget.spent:.4f}", flush=True)
        return result

    with ThreadPoolExecutor(len(models)) as pool:   # every model at once, each with its own --workers calls
        results = list(pool.map(one, models))
    budget.close()
    return 1 if any(r["stopped"] for r in results) else 0


def cmd_embed(plan: Plan, args) -> int:
    rounds = plan_rounds(plan)
    for source in args.sources.split(",") if args.sources else sources_with_text(plan):
        ids, vectors = embed_source(plan, source, rounds)
        print(f"{source}: {len(ids)} rounds embedded, {vectors.shape[1] if len(ids) else 0} dimensions")
    return 0


def cmd_compare(plan: Plan, args) -> int:
    rounds = plan_rounds(plan)
    sources = sources_with_text(plan)
    embedded = {s: dict(zip(*embed_source(plan, s, rounds))) for s in sources}
    shared = [r for r in rounds if all(r.id in embedded[s] for s in sources)]
    reference = (np.stack([embedded[plan.reference][r.id] for r in shared])
                 if plan.reference in embedded else None)
    raw_texts = {r.id: r.text for r in shared}
    table = {}
    for source in sources:
        vectors = np.stack([embedded[source][r.id] for r in shared])
        ref = None if source == plan.reference else reference
        row = measure(shared, vectors, ref)
        row["se"] = margins(shared, vectors, ref)
        if source != "raw":
            texts = source_texts(plan, source, shared)
            row["grounded"], row["quoted"] = grounded_share(texts, raw_texts)
            row["named"] = named_share(texts, shared)
            rows = load_summaries(summaries_file(plan, source))
            costs = [rows[r.id].get("cost_usd") or 0 for r in shared]
            row["usd_per_100_rounds"] = 100 * sum(costs) / max(len(costs), 1)
            row["summary_chars"] = float(np.mean([len(t) for t in texts.values()]))
        table[source] = row
    out = plan.out
    by_chance = chance(shared, next(iter(embedded[sources[0]].values())).shape[0])
    (out / "compare.json").write_text(json.dumps({"rounds": len(shared), "runs": len({r.run for r in shared}),
                                                  "chance": by_chance, "sources": table}, indent=1) + "\n")
    keys = ["rung", "role", "move", "same_agent", "same_run", "grounded", "named", "vs_reference", "usd_per_100_rounds"]
    lines = ["| source | " + " | ".join(keys) + " |", "|---" * (len(keys) + 1) + "|"]
    for source, row in [("chance", by_chance), *table.items()]:
        cells = ["–" if row.get(k) is None else f"{row[k]:.3f}" + (f" ± {1.96 * row['se'][k]:.3f}" if k in
                 row.get("se", {}) else "") for k in keys]
        lines.append(f"| {source} | " + " | ".join(cells) + " |")
    head = (f"{len(shared)} rounds summarized by every source. ± is 1.96 standard errors by the jackknife over runs; "
            "chance is the mean over random unit vectors.")
    if len(shared) < MIN_ROUNDS:
        head += f" Fewer than {MIN_ROUNDS}: the measures say nothing yet; this checks only that they compute."
    (out / "compare.md").write_text(head + "\n\n" + "\n".join(lines) + "\n")
    map_figures.compare_figure(table, by_chance, len(shared), out / "figures", MIN_ROUNDS)
    print((out / "compare.md").read_text())
    return 0


def cmd_map(plan: Plan, args) -> int:
    rounds = plan_rounds(plan)
    args.source = args.source or "raw"
    ids, vectors = embed_source(plan, args.source, rounds)
    by_id = {r.id: r for r in rounds}
    mapped = [by_id[i] for i in ids]
    texts = list(source_texts(plan, args.source, mapped).values())
    layout = build_map(vectors, texts, seed=args.seed)
    path = plan.out / "maps" / f"{args.source}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"source": args.source, "seed": args.seed, "terms": layout.terms,
                                "rounds": layout.rows(ids)}, indent=1) + "\n")
    figures = plan.out / "figures"
    for written in (map_figures.map_figure(args.source, mapped, layout, figures),
                    map_figures.paths_figure(args.source, mapped, layout, figures),
                    map_figures.spread_figure(args.source, mapped, vectors, figures)):
        print(written)
    for group, words in sorted(layout.terms.items()):
        print(f"group {group}: {int((layout.cluster == group).sum())} rounds · {', '.join(words)}")
    return 0


def source_map(plan: Plan, source: str, rounds: list[AgentRound], seed: int) -> tuple[list[AgentRound], MapLayout]:
    """One source's rounds and map, kept in out/<exp>/maps/<source>.npz and laid out again only when the ids or the
    seed change (UMAP on tens of thousands of rounds takes minutes)."""
    ids, vectors = embed_source(plan, source, rounds)
    by_id = {r.id: r for r in rounds}
    mapped = [by_id[i] for i in ids]
    path = plan.out / "maps" / f"{source}.npz"
    texts = list(source_texts(plan, source, mapped).values())
    k = plan.groups or 0
    if path.exists():
        stored = np.load(path, allow_pickle=False)
        if stored["ids"].tolist() == ids and int(stored["seed"]) == seed:
            if (int(stored["k"]) if "k" in stored else 0) == k:
                return mapped, MapLayout(stored["xy"], stored["cluster"], json.loads(str(stored["terms"])))
            # Same layout, another number of groups: only the k-means and the words run again.
            cluster = groups(stored["xy"], seed, plan.groups)
            layout = MapLayout(stored["xy"], cluster, group_terms(texts, cluster))
        else:
            layout = build_map(vectors, texts, seed=seed, k=plan.groups)
    else:
        layout = build_map(vectors, texts, seed=seed, k=plan.groups)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, ids=np.array(ids), seed=seed, k=k, xy=layout.xy, cluster=layout.cluster,
             terms=json.dumps({int(g): w for g, w in layout.terms.items()}))
    return mapped, layout


def cmd_factors(plan: Plan, args) -> int:
    source = args.source or plan.summarizers[0]
    mapped, layout = source_map(plan, source, plan_rounds(plan), args.seed)
    cells, labels = experiment_labels(choose_runs(plan))
    paths = agent_paths(mapped, layout.cluster, layout.xy, labels, cells)
    tests = factor_tests(paths)
    seeds = seed_spread(paths, cells)
    named = group_names(plan).get(source, {})
    terms = {int(g): w for g, w in layout.terms.items()}
    names = [named.get(g) or ", ".join(terms[g][:3]) for g in sorted(terms)]
    out = plan.out
    (out / "factors.json").write_text(json.dumps({"source": source, "agents": len(paths), "groups": names,
                                                  "terms": terms, "tests": tests, "seeds": seeds}, indent=1) + "\n")
    lines = [f"{len(paths)} agents on the {source} map, {len(names)} groups: " + "; ".join(
                 f"{g} {n}" for g, n in enumerate(names)) + ".", "",
             "| factor | levels (agents) | gap | shuffled | p |", "|---|---|---|---|---|"]
    for t in tests:
        levels = ", ".join(f"{k} ({v})" for k, v in t["levels"].items())
        verdict = "cannot test" if t["p"] is None else f"{t['p']:.3f}"
        lines.append(f"| {t['factor']} | {levels} | {t['gap']:.3f} | {t['null']:.3f} | {verdict} |")
    same = "–" if seeds["same_cell"] is None else f"{seeds['same_cell']:.3f}"
    lines += ["", f"Two seeds of one cell: {same} apart ({seeds['pairs']} pairs). Two cells one run "
              "factor apart: " + ", ".join(f"{f} {d:.3f} ({seeds['one_factor_pairs'][f]})"
                                           for f, d in seeds["one_factor_apart"].items()) + "."]
    (out / "factors.md").write_text("\n".join(lines) + "\n")
    print((out / "factors.md").read_text())
    print(map_figures.factors_figure(tests, names, len(paths), out / "figures"))
    return 0


def cmd_export(plan: Plan, args) -> int:
    write = write_factors_data if plan.large else write_explorer_data
    print(write(plan, seed=args.seed))
    return 0


def cmd_paper(plan: Plan, args) -> int:
    from semantic_mapping.paper_data import write_paper_data
    print(write_paper_data(plan, seed=args.seed))
    return 0


COMMANDS = {"plan": cmd_plan, "summarize": cmd_summarize, "embed": cmd_embed, "compare": cmd_compare, "map": cmd_map,
            "export": cmd_export, "factors": cmd_factors, "paper": cmd_paper}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m semantic_mapping", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("experiment", help="a name in semantic_mapping/experiments/ or a path to its YAML")
    parser.add_argument("--refresh", action="store_true", help="plan: choose the runs again")
    parser.add_argument("--models", help="summarize: comma-separated registry entries (default: the plan's)")
    parser.add_argument("--limit", type=int, help="summarize: N rounds spread over the experiment, for a trial")
    parser.add_argument("--workers", type=int, default=4, help="summarize: calls at once")
    parser.add_argument("--yes", action="store_true", help="summarize: spend; without it, print the cost only")
    parser.add_argument("--sources", help="embed: comma-separated sources (default: raw and every summarizer)")
    parser.add_argument("--source", help="map: the source to map (default raw); factors: the summarizer (default "
                        "the plan's first)")
    parser.add_argument("--seed", type=int, default=0, help="map: UMAP's and k-means' seed")
    args = parser.parse_args(argv)
    return COMMANDS[args.command](load_plan(args.experiment), args)


if __name__ == "__main__":
    sys.exit(main())
