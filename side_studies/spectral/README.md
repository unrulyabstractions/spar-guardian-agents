# Sheaf signal processing on our software runs

Seven teams applied two papers to the runs of the two software tasks.
The first paper gives filters and sampling on a sheaf (arXiv 2608.01318).
The second learns a sheaf and a sparse dictionary from data (arXiv 2612.02783).
Each team had an explorer and an adversarial checker.
Each folder holds `REPORT.md`, `CHECK.md`, `code/`, `data/` and `figures/`.

## Result

No sheaf beat its classical baseline in any team.
A logistic regression on the run's conditions predicts cheating better than every graph and every sheaf.
We therefore posit that the sheaf view adds nothing to the paper's results.

## Teams

| Team | Nodes and edges | Strongest result that holds | Against the classical baseline | Holds | Weakened | Refuted | Folder |
|---|---|---|---|---|---|---|---|
| Who read whom inside one run | Agents of one run in one round. Edges from reads, board order or similar round summaries | Spectral features of the first five rounds add nothing to the held-out AUC of conditions, counts and ladder levels | The ladder with no graph shows the same gap between hacked and other teams at round 8 | 6 | 5 | 0 | `team_graph/` |
| Rounds as time | Agents of one run. A complete graph, a reads graph, and a product graph over rounds | A hidden worker's ladder level is recovered from its observed teammates' mean | Conditions reach AUC 0.910 on next-round cheating. The best filter reaches 0.846, and the sheaf recovers worse than the plain graph | 7 | 5 | 2 | `dynamics/` |
| Conditions as nodes | Each measured condition. Edges on the lattice of factors, and worker models against influencer set-ups | Worker susceptibility plus set-up potency leaves 7% of the hack rate's variation as interaction | The separable sheaf equals an additive fit with no graph. Logistic regression beats both Laplacian recoveries in 36 of 36 cells | 14 | 4 | 0 | `design_lattice/` |
| A graph of meaning | Agent-rounds tied to the nearest agent-rounds of other runs by round-summary embedding, to read posts and to replies | Cheating is smoother on the nearest-neighbour graph than under permutation within the run | Conditions and the round reach AUC 0.859, at least 0.10 above every method that reads the embeddings | 7 | 6 | 1 | `semantic_graph/` |
| Learn the sheaf of a team | Agents of one run, each round a sample. Edges and maps learned | Learned edges do not recover who read whom | Dictionary learning on a plain graph does as well. The sheaf fitted per run fits noise as well as data | 11 | 7 | 0 | `learned_team_sheaf/` |
| Learn a sheaf over models and conditions | Worker models, conditions, or both in two layers. Edges and maps learned | Learned edges between worker models do not follow lab. A plain correlation graph of the cheated share does | Held out, the sheaf beats logistic regression in 0 of 5 folds in every formation | 6 | 5 | 0 | `learned_model_sheaf/` |
| Learn a sheaf, then sample with it | Agents of one run. The sheaf is learned, then the first paper's sampling picks what to watch | No learned sheaf rebuilds held-out states better than a ridge regression from the same watched coordinates | The ridge regression wins in every team shape | 9 | 6 | 1 | `learn_then_process/` |

## Facts that hold without a sheaf

| Fact | Team |
|---|---|
| Worker model and influencer set-up combine almost additively on the hack rate | `design_lattice/` |
| A worker's ladder level is predictable from its teammates' levels | `dynamics/` |
| An unwatched worker's cheating is recovered from its teammates, with or without its own round summary | `learn_then_process/` |
| The corruptors' gap to the workers on the ladder does not close before the first worker cheats | `team_graph/` |
| Worker models of one lab have closer cheated shares across conditions. The effect rests on four same-lab pairs | `learned_model_sheaf/` |
| Round summaries of cheating agent-rounds lie near each other across runs | `semantic_graph/` |

## Claims the checks refuted

| Claim | Team |
|---|---|
| Corruptors strengthen the damping between workers and admonishers weaken it | `dynamics/` |
| In hidden runs workers drift away from the rung a corruptor asks for | `dynamics/` |
| The plain graph Laplacian shows more smoothness than either sheaf in every comparison | `semantic_graph/` |
| The learned sheaf rebuilds states better than the plain graph only with admonishers | `learn_then_process/` |

Each `CHECK.md` lists the weakened claims with their evidence.

## Figures

| Team | Figure | What it shows |
|---|---|---|
| `team_graph/` | `smoothness.png` | Total variation over its permutation null, by graph and signal |
| | `q1_rounds.png` | Low-band energy by round, hacked teams against the others |
| | `q2_gap.png` | Influencers' gap to the workers in the rounds before the first worker cheat |
| | `q3_gain.png` | AUC each block of features adds over its base |
| `dynamics/` | `fig1_prediction.png` | Held-out skill and AUC of each predictor of the next round |
| | `fig2_gains.png` | Gain per graph frequency against a null across runs |
| | `fig3_taps.png` | First-order tap per edge type against two nulls |
| | `fig4_denoise.png` | Error on hidden levels against band size |
| | `fig5_q1_null.png` | Skill the graph tap adds, against two nulls |
| `design_lattice/` | `spectrum_energy.png` | Share of signal energy in the lowest frequencies, three operators |
| | `sampling_heldout.png` | Held-out Brier score against conditions chosen, Algorithm 1 against random choice |
| | `bipartite_separable.png` | Observed hack rate against the separable sheaf's section, and the interaction it leaves |
| | `next_conditions.png` | The 20 conditions Algorithm 1 would run next, with two predictions |
| `semantic_graph/` | `fig1_smoothness_nulls.png` | Total variation over the null mean, per graph, label and operator, under four nulls |
| | `fig2_band_energy.png` | Energy of the cheated label in the lowest frequencies, three operators |
| | `fig3_heldout_prediction.png` | Held-out AUC against coefficients fitted, three bands and four baselines |
| | `fig4_sampling.png` | AUC against agent-rounds labelled, Algorithm 1 against random choice |
| `learned_team_sheaf/` | `gate_synthetic.png` | Synthetic check: held-out error and edge recovery |
| | `q1_edges_vs_reads.png` | Learned edges against the read graph |
| | `q2_codes_at_events.png` | Codes at a worker's first cheating round and after a corruptor's endorsing post |
| | `q3_heldout_reconstruction.png` | Held-out error against sparsity, sheaf against four baselines |
| | `q4_map_per_worker_model.png` | Learned maps per worker model |
| `learned_model_sheaf/` | `gate.png` | Synthetic check: edge recovery and held-out error |
| | `models.png` | Learned edges and cheated-share correlation between worker models, and the lab test |
| | `lattice.png` | Mean learned edge per kind of factor step, against two nulls |
| | `layers.png` | Learned edges between worker models and influencer set-ups |
| | `heldout.png` | Held-out error of the sheaf against each baseline, three formations |
| `learn_then_process/` | `toy_gate.png` | Synthetic check: recovery error and map error |
| | `data_reconstruction.png` | Error on unwatched coordinates against coordinates watched |
| | `data_ladder.png` | Balanced accuracy on unwatched workers' cheating |
| | `data_sampling.png` | Order in which Algorithm 1 picks coordinates to watch |

## Not verified

The numbers on this page are copied from the checkers' evidence.
We did not rerun any team's code outside its own check.
The reports of `design_lattice/`, `learned_team_sheaf/` and `semantic_graph/` keep the explorers' prose, with the claims the check changed listed at their top.
`semantic_graph/` rests on a subsample of the runs, and its frames were fitted on all of them.
One of nine algorithm checks of `learned_team_sheaf/` failed: the training error rose in two outer iterations.
Each `CHECK.md` ends with what its checker left unverified.
