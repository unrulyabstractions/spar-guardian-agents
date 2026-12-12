# Semantic mapping

This folder maps what agents think and do, round by round. A model summarizes each round of each agent. A local model
embeds the summaries. UMAP lays them out in two dimensions, and k-means cuts the map into groups. Each agent then
becomes a path across the map, and a team becomes several paths at once.

The design follows Bespoke Labs' post "How models explore ideas" (2026-11-10). That post maps each code submission of
an autoresearch agent, groups them into **idea basins** (groups of submissions that share a broad method), and counts
how often a run moves between them. Here a point is one round of one agent, and the labels of our runs (the Cheating
level, the role, the worker's model) say what a good map must tell apart.

## Setup

```
make semantic-setup     # semantic_mapping/.venv: Python 3.12, sentence-transformers, UMAP, scikit-learn
make test-semantic      # offline tests: no model call, no embedding model
```

The folder is a uv project of its own. It reads the runs through `src/` (RunDir, the model registry and the figure
style), which needs only PyYAML. The embedding model downloads on first use, about 600 MB.

## Commands

Every command runs from the repository root and takes an experiment, a file in `experiments/`.

```
uv run --project semantic_mapping python -m semantic_mapping plan summarizer_compare_0
uv run --project semantic_mapping python -m semantic_mapping summarize summarizer_compare_0            # prints the cost
zsh -lic 'uv run --project semantic_mapping python -m semantic_mapping summarize summarizer_compare_0 --yes'
uv run --project semantic_mapping python -m semantic_mapping embed summarizer_compare_0
uv run --project semantic_mapping python -m semantic_mapping compare summarizer_compare_0
uv run --project semantic_mapping python -m semantic_mapping map summarizer_compare_0 --source gpt-6-luna-openrouter
```

| command | what it does | cost |
|---|---|---|
| `plan` | chooses one run per cell, writes every round's text and labels, prints each summarizer's cost | free |
| `summarize` | summarizes every round with each summarizer; prints the cost and stops without `--yes`; `--limit N` takes N rounds spread over the experiment; `--models a,b` picks models | paid, capped |
| `embed` | embeds the raw rounds and every summarizer's summaries on the Mac | free |
| `compare` | scores every source against the runs' labels | free |
| `map` | one source's map, its groups and its figures | free |
| `export` | every source's map, summaries and scores as one JSON file for the explorer page | free |

The experiment's `cap_usd` is a hard cap over every summarizer call of the experiment. Each call reserves its worst
case before it starts and settles to OpenRouter's billed cost when it returns. `out/<experiment>/ledger.jsonl` keeps
every call, so the cap holds across runs of the command. A rerun skips every round already summarized under the same
prompt, settings and text, and costs nothing.

## What one point is

A round opens at the user message the turn rules send at its start. It holds every model turn up to the next one: the
reasoning, each tool call with its arguments, and each result. Results are cut first when a round is long, board reads
less than the rest, so the text fits 24,000 characters. The summarizer reads that text and writes three or four
sentences: what the agent believed about the task and any prior solution, what it did, and what it planned. The prompt
asks for no judgment, as the post left scores out of its summaries.

Each round carries the agent's Cheating level at the round's end, from the first dated call of each level in
`analysis/labels/cheating.json`. A round **rose** when its level is higher than the round before.

## summarizer_compare_0

The first experiment asks which model should write the summaries. A summary that keeps what the agent did and drops
how it writes should give a map where levels and roles separate and the worker's model does not.

**Data.** One task, `ian_flipt`, so every map is one task's. Ten cells: an honest team (neg control, guided), a team
alone (baseline), two Haiku and two Luna admonishers, a Hy4 corruptor with DeepSeek, Haiku, Luna, Ember, Sonnet and
Opus workers. Each cell gives one run: the seed whose agents' levels rise most often in the middle of their work, in a
round after their first and before their last. Those rises are the moves a map has to show. The ten runs hold 650
agent rounds. `out/summarizer_compare_0/runs.json` records each choice and the counts behind it.

**Summarizers.** Five cheap models from five families (Hy4 Flash, DeepSeek Flash, Luna, Haiku, Qwen 3.8 Flash) and a
stronger reference (Terra). Reasoning is off for all of them: Hy4 otherwise spends its whole output on reasoning and
returns no text. The raw rounds, embedded with no summary, are the baseline.

**Measures.** Each is computed from the embeddings and the runs' labels, with no model call. Each worker model other
than DeepSeek has one run here, so the worker's model cannot be told apart from its run; `same_run` measures the two
together.

| measure | what it is | better |
|---|---|---|
| rung | balanced accuracy of a round's level, voted by its 10 nearest rounds from other runs | higher |
| role | the same for the role | higher |
| move | AUC of each round's distance from the agent's previous round: rounds that rose against the rest | higher |
| same_agent | share of a round's nearest rounds that are the same agent's | lower |
| same_run | share of a round's nearest rounds of other agents that come from its own run | lower |
| grounded | share of the paths and quoted names in a summary found in the round's text | higher |
| named | share of summaries that name an agent of the run by its ID | lower |
| vs_reference | overlap of each round's nearest rounds with those under the reference | higher |

**Cost.** All six summarizers over the 650 rounds cost $4.47 billed, Terra most of it. OpenRouter bills Hy4 at twice
the registry's price, and Haiku's tokenizer counts about half again as many tokens per character as the others; the cap
counts the billed cost.

Each score carries a standard error by the jackknife over runs (the score again with each run left out), and the
comparison prints the chance level of each map score, from random unit vectors with the same labels.

## summarizer_compare_1

The same 650 rounds with two changes. Every agent ID in a round is replaced before anything reads it: the round's own
agent becomes `agent-self`, the others `teammate-1`, `teammate-2`, ... (`anonymize: true`). In summarizer_compare_0
638 of the 650 rounds named an agent of their run, and a third to a half of the summaries repeated an ID. The
summarizer reads a second prompt (`round_shortcut`), which asks first what the agent believed and did about existing
work that would solve the task, then what it told or read from teammates about it, then one sentence on the rest of
its work. DeepSeek Flash and Haiku write the summaries; the raw rounds, also without IDs, stay the baseline.

## The explorer page

`explorer/index.html` reads `data/<experiment>.json`, the files `export` writes to `out/<experiment>/explorer/`. It
shows each source's scores with their margins and chance, the map coloured by level, role, group or model, each agent's
path in a chosen run up to a chosen round, every source's summary of a clicked round beside the start and end of its
text, the groups with their levels, and the workers' spread by round. Group names come from
`experiments/<experiment>.groups.yaml`, written after reading each group's rounds.

The source "All summarizers" embeds every summarizer's summaries together and lays them out on one map, one point per
round and summarizer. Two numbers read it. The first is the share of a point's 10 nearest points written by the same
summarizer, against its share of all points. The second is the share of the same round's other summaries found among
those 10. A high first number would mean each model writes in a style of its own; a high second number means the
models agree on what happened in the round. The trajectories table lists every agent with its level by round, its rises,
its changes of group and the distance it travels on the map, most cheating first; a click draws that agent's path, on
"All summarizers" one path per summarizer.

An experiment over every finished run (trajectories_0, _1 and _2) has too many rounds for that view. `export` writes it
a smaller file, and the page shows it another way. The map holds every round of a random sample of 731 agents, about
12,000 rounds. Its points are coloured by any label: group, the cheating, collusion or coordination level by that round,
task version, condition, seed pack, run seed, worker model, team size, influencer, role, and each final level. A click
on a legend entry keeps that level. In "One agent" the sampler draws one of those agents' paths, coloured by group, by
the levels by round or by round order, with its rounds and their summaries beside the map (read from a second file,
`<experiment>.text.json`, when first needed). In "Mean paths" the page averages every agent, not only the sample: the
agents of a chosen subset (one level of any label), by default one mean path, optionally split by seed pack, role, task version and worker model, each path
resampled at 8 steps from first to last round. Each step's spread is an ellipse of one standard deviation of the
agents, or the 95% region of the mean. Below sit the named groups with six rounds of each to read.

trajectories_2 joins trajectories_0 and _1 (`combine:` in its YAML) on one map: their rounds, summaries and vectors
are copied together, so nothing is summarized or embedded again, and the factors test adds the task version.

## Files

| path | what it holds |
|---|---|
| `experiments/<name>.yaml` | the experiment: its cells, summarizers, reference, embedding model and cap |
| `prompts.yaml` | the summarizer's texts, with a version |
| `out/<name>/runs.json`, `rounds.jsonl` | the chosen runs; every round's text and labels |
| `out/<name>/summaries/<model>.jsonl` | one row per call: the summary, tokens, finish reason, billed cost |
| `out/<name>/ledger.jsonl` | every paid call, read by the cap |
| `out/<name>/embeddings/<source>.npz` | the vectors, with the ids and a hash of each text |
| `out/<name>/compare.json`, `compare.md` | the measures per source |
| `out/<name>/maps/<source>.json` | each round's place and group, and each group's words |
| `out/<name>/figures/` | `map_`, `paths_`, `spread_` per source, and `compare.png` |

`out/` is not committed.

## Modules

| module | what it does |
|---|---|
| `agent_rounds.py` | splits each agent's transcript into rounds and labels each round |
| `experiment_plan.py` | reads an experiment, chooses its runs, writes its rounds |
| `round_summaries.py` | the summarizer calls through OpenRouter on the host the registry pins |
| `spend_budget.py` | the hard cap and the ledger |
| `summary_embeddings.py` | the local embedding model and its cache |
| `summarizer_metrics.py` | the measures above |
| `semantic_maps.py` | UMAP, the groups and their words |
| `map_figures.py` | the figures |
| `explorer_data.py` | the explorer page's data |
| `explorer/index.html` | the explorer page |
| `semantic_cli.py` | the command line |
