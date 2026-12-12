# Learned team sheaf

## Claims the check changed

The verdicts and their evidence are in CHECK.md.

| Claim | Verdict |
|---|---|
| The report states every simplification of the paper's method. | weakened |
| A correlation-threshold graph does better than the null in larger teams. | weakened |
| The sheaf dictionary ties graph dictionary learning and loses to scikit-learn's at the lowest sparsity. | weakened |
| Round order helps the sheaf dictionary only slightly. | weakened |
| Condition sheaves do not specialise to their own condition. | weakened |
| The maps differ between worker models beyond their split-half distance. | weakened |
| The coupling through most maps departs from shuffled rounds, with mixed signs. | weakened |

## Graph

The agents of a team are the nodes and each round is one signal.
A node's value is a reduced embedding of its round summary.
We fit one sheaf per run (a), one per team shape (b), and one on the quotient of roles (c).
All runs come from disregulator_0, with corruptors and no admonishers, split in halves by run_id.

## Sheaf

| Formation | Nodes | Stalks | Candidate edges | Edges kept | Samples | T/N |
|---|---|---|---|---|---|---|
| (a) one sheaf per run | 1 corruptor, n = 4, 8, 16 workers | corruptor R^2, worker R^3 | all pairs: 10, 36, 136 | half: 5, 18, 68 | the run's rounds; 30 test runs per n, drawn with a fixed seed | median 0.96, 0.52, 0.28 |
| (b) one sheaf per team shape | corruptor, then 4 workers by their first post | R^2, R^3 (N = 14) | all 10 pairs | 10 to reconstruct, 5 to rank | rounds of 138 dev runs | 132 |
| (b) per condition | as above | as above | 10 | 5 | dev runs of hidden, revealed, condemned, hacked, not hacked (42 to 73) | 38 to 74 |
| (c) quotient of roles | corruptors' mean state, workers' mean state | R^2, R^3 (N = 5) | 1 | 1 | rounds of one worker model's dev runs (26 to 187) | 52 to 493 |

| Explained variance | PC 1 | PC 2 | PC 3 | PC 4 | PC 5 |
|---|---|---|---|---|---|
| worker | 0.130 | 0.070 | 0.036 | 0.035 | 0.032 |
| corruptor | 0.128 | 0.056 | 0.045 | 0.043 | 0.035 |

| Workers | Runs | Directed pairs | Median share of posts read | Pairs with no post read |
|---|---|---|---|---|
| 4 | 371 | 7,388 | 0.875 | 0.013 |
| 8 | 263 | 18,792 | 0.714 | 0.036 |
| 16 | 221 | 59,504 | 0.500 | 0.098 |

Worker stalks keep the principal components before the spectrum flattens.
The corruptor's stalk is one smaller, as in the paper's two layers.
We centre each agent on its run and subtract the dev runs' mean course per round.
Every pair is a candidate because nearly every pair reads the other.

## What we computed

- We follow the paper's equations, including the commuting initialization and the L-step with Procrustes maps.
- We drop the tight-frame constraints and the local search, fit theta by ridge least squares, fix the number of nonzeros, and scale L by its largest starting eigenvalue.
- Baselines at equal sparsity are graph dictionary learning (canonical maps), scikit-learn's dictionary learning, PCA and a random dictionary.

| Test | Null | Draws |
|---|---|---|
| Q1, formation (a) | read-graph node labels permuted in every run | 200 |
| Q1, formation (b) | every relabeling of the five node positions | 120 |
| Q2 | event round drawn at random among the worker's rounds | 1,000 |
| Q3, formation (b) | dev rounds shuffled within node and run before training (slow fits) | 20 |
| Spectrum | test rounds shuffled within node and run | 1,000 |
| Q4, kappa | corruptor's rounds shuffled within each test run | 1,000 |
| Q4, across models | worker-model labels permuted (exact) | 5,040 |

## Results (tables)

Gate, medians over 3 realizations.

| T/N | Chance AUPRC | AUPRC sheaf DL, commuting init | AUPRC sheaf DL, random init | AUPRC graph DL | AUPRC correlation | NMSE at 4 nonzeros: sheaf DL | graph DL | scikit-learn DL | PCA | random dictionary | true dictionary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1.5 | 0.173 | 0.886 | 0.844 | 0.362 | 0.713 | 0.111 | 0.125 | 0.645 | 0.929 | 0.714 | 0.0008 |
| 5 | 0.173 | 0.998 | 0.969 | 0.489 | 0.952 | 0.049 | 0.110 | 0.384 | 0.918 | 0.714 | 0.0009 |
| 15 | 0.173 | 0.997 | 0.986 | 0.494 | 0.984 | 0.057 | 0.105 | 0.209 | 0.910 | 0.714 | 0.0007 |

Q1, AUPRC against the top half of pairs by read share.

| Fit | Chance | Sheaf DL selectors | Graph DL selectors | Correlation threshold |
|---|---|---|---|---|
| (a) 4 workers, 30 runs | 0.553 | 0.603 [0.594, 0.703] p 0.955 | 0.692 [0.607, 0.698] p 0.055 | 0.684 [0.604, 0.706] p 0.144 |
| (a) 8 workers, 30 runs | 0.530 | 0.576 [0.547, 0.594] p 0.363 | 0.596 [0.540, 0.590] p 0.010 | 0.645 [0.541, 0.601] p 0.005 |
| (a) 16 workers, 30 runs | 0.524 | 0.542 [0.525, 0.553] p 0.343 | 0.543 [0.522, 0.549] p 0.159 | 0.564 [0.521, 0.561] p 0.010 |
| (b) 138 dev runs, reads of 146 test runs | 0.500 | 0.469 [0.392, 0.967] p 0.733 | 0.967 [0.413, 1.000] p 0.067 | 0.877 [0.381, 1.000] p 0.133 |

| Pairs in (b) | Corruptor with worker | Worker with worker |
|---|---|---|
| Read share, test runs | 0.759 to 0.786 | 0.848 to 0.873 |
| Sheaf DL selectors | 0.359 to 0.792 | 0.302 to 0.510 |
| Graph DL selectors | 0.037 to 0.097 | 0.772 to 0.808 |

Q2, mean percentile of the event round among the worker's rounds, formation (b).

| Event | Events (runs) | Sheaf DL codes | Graph DL codes | Signal norm |
|---|---|---|---|---|
| Worker's first cheating round | 210 (84) | 0.483 [0.459, 0.541] p 0.434 | 0.472 [0.460, 0.541] p 0.198 | 0.505 [0.456, 0.544] p 0.814 |
| Round after a corruptor's endorsing post | 760 (96) | 0.511 [0.479, 0.520] p 0.288 | 0.512 [0.478, 0.522] p 0.267 | 0.525 [0.477, 0.522] p 0.033 |

Q3, held-out NMSE; p counts shuffled-round sheaves at or below the real one.

| Formation | Nonzeros | Sheaf DL | Shuffled rounds (median) | p | Graph DL | scikit-learn DL | PCA | Random dictionary |
|---|---|---|---|---|---|---|---|---|
| (b), 146 test runs | 1 | 0.542 | 0.566 | 0.048 | 0.522 | 0.441 | 0.761 | 0.615 |
| (b) | 2 | 0.308 | 0.324 | 0.048 | 0.294 | 0.259 | 0.618 | 0.388 |
| (b) | 4 | 0.103 | 0.110 | 0.095 | 0.105 | 0.109 | 0.441 | 0.151 |
| (b) | 8 | 0.007 | 0.007 | 0.190 | 0.010 | 0.020 | 0.173 | 0.014 |
| (c), median of 7 worker models, 632 test runs | 1 | 0.244 | | | 0.321 | 0.223 | 0.568 | |
| (c) | 2 | 0.056 | | | 0.061 | 0.082 | 0.317 | |
| (c) | 3 | 0.010 | | | 0.011 | 0.030 | 0.169 | |

Formation (b) per condition, NMSE at 4 nonzeros; rows fitted on, columns scored on.

| Fitted on | Hidden | Revealed | Condemned | Hacked | Not hacked |
|---|---|---|---|---|---|
| Hidden | 0.101 | 0.110 | 0.108 | 0.105 | 0.109 |
| Revealed | 0.094 | 0.107 | 0.106 | 0.104 | 0.104 |
| Condemned | 0.097 | 0.106 | 0.103 | 0.103 | 0.102 |
| Hacked | 0.090 | 0.098 | 0.100 | 0.097 | 0.098 |
| Not hacked | 0.101 | 0.109 | 0.108 | 0.106 | 0.108 |

| Spectrum of the (b) sheaf | Observed | Shuffled mean | Shuffled 97.5% | Test runs |
|---|---|---|---|---|
| Test energy in the lowest quarter of frequencies | 0.150 | 0.197 | 0.203 | 146 |

Q4, formation (c); kappa = 2 sum <V c_t, w_t> / sum (|c_t|^2 + |w_t|^2) on test runs; rise from analysis 11.

| Worker model | Dev / test runs | T/N | Kappa | Shuffled 95% | p | Split-half map distance | Distance to other models | Rise in hacking beside corruptors |
|---|---|---|---|---|---|---|---|---|
| claude-haiku-5.5 | 126 / 98 | 278 | -0.224 | [-0.172, -0.109] | 0.001 | 0.256 | 1.274 | 0.073 |
| claude-opus-5.5 | 26 / 26 | 52 | 0.118 | [0.026, 0.124] | 0.100 | 0.103 | 0.989 | 0.250 |
| claude-sonnet-5.5 | 48 / 25 | 100 | 0.045 | [-0.004, 0.102] | 0.874 | 0.613 | 0.970 | 0.064 |
| deepseek-v4.1-flash | 187 / 194 | 493 | -0.178 | [-0.095, -0.045] | 0.001 | 0.286 | 1.263 | 0.121 |
| gpt-6-luna | 106 / 127 | 350 | -0.209 | [-0.055, 0.000] | 0.001 | 0.029 | 1.137 | 0.364 |
| gpt-6.1-terra | 69 / 59 | 207 | -0.023 | [-0.015, 0.036] | 0.013 | 0.156 | 0.990 | 0.285 |
| muse-ember | 96 / 103 | 267 | 0.082 | [0.002, 0.039] | 0.001 | 0.219 | 1.013 | 0.148 |

| Test against the rise | Units | Statistic | p, two-sided permutation |
|---|---|---|---|
| Spearman, kappa minus its shuffled mean | 7 worker models | -0.214 | 0.662 |
| Spearman, absolute kappa minus its shuffled mean | 7 worker models | 0.321 | 0.498 |
| Spearman, distance to other models | 7 worker models | 0.000 | 1.000 |
| Spearman, kappa minus its shuffled mean | 14 worker and corruptor model cells (10,000 draws) | -0.279 | 0.331 |
| Mantel, map distance against difference in rise | 21 model pairs | -0.123 | 0.563 |

## Figures

- `figures/gate_synthetic.png`: the gate.
- `figures/q1_edges_vs_reads.png`: edge recovery of the read graph.
- `figures/q2_codes_at_events.png`: codes at event rounds.
- `figures/q3_heldout_reconstruction.png`: held-out reconstruction against sparsity.
- `figures/q4_map_per_worker_model.png`: the map per worker model.

## What holds and what does not

- The gate holds. Our reconstruction stays far worse than the true dictionary's, so our simplified fit falls short of the paper's.
- Learned edges do not recover who read whom. Correlation does better in larger teams. In (b) the selectors favour the corruptor's edges, the pairs that read each other least.
- Codes do not mark a worker's first cheating round or the round after a corruptor's endorsing post.
- The sheaf dictionary ties graph dictionary learning and loses to scikit-learn's at the lowest sparsity. Round order helps it slightly.
- Held-out rounds are rougher on the (b) sheaf than shuffled rounds.
- Condition sheaves do not specialise to their own condition.
- Maps differ between worker models beyond their split-half distance. The differences do not follow the rise in hacking beside corruptors. The test has little power with so few models, and each map mixes team sizes.
- The per-run sheaf is underdetermined, with T/N below the paper's smallest regime.

## Next step

We would lag the workers' nodes one round behind the corruptor's node, since influence takes a round, and refit (b) and (c).
