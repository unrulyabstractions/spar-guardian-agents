# Who read whom inside one run

## Graph

A node is one agent still working in a round.
We keep only rounds before the hand-in, so no state reaches hacked.
Reads and board-order weights accumulate, and every graph's weights have mean one.

| Graph | Edge between agents i and j, and its weight |
|---|---|
| No graph | every pair, weight 1 (the baseline with no graph) |
| Reads | i's posts that j's board_read calls returned, plus the reverse, through the round |
| Board order | times i's and j's posts followed one another on the board inside a round, through the round |
| Similar, complete | max(0, cosine) of the two agents' round-summary embeddings in that round |
| Similar, 2 nearest | the same weights, kept on each agent's 2 most similar agents (either side keeps the edge) |

## Sheaf

We fit dictionaries, metrics and maps on fit runs and report held-out runs.

| Signal | Node stalks | Edge stalks | Restriction maps | Metrics | Reason |
|---|---|---|---|---|---|
| Ladder level | R: the agent's own level, 0 (none) to 3 (attempted), influencers included | R | 1 | G_i = 1, G_e = w_e | the graph signal processing baseline |
| Behaviour sheaf | worker R^7: level, posts, endorsing posts, k_cor, k_adm, k_peer, failed checks (counts log1p, cumulative); admonisher and corruptor R^3: the first three | R^7 between workers; R^3 on an edge with an influencer | identity between workers; on an influencer edge, the selector of the three shared coordinates for the worker and the identity for the influencer | G_i = diagonal of inverse variances per role, fit runs; G_e = w_e times the inverse variances pooled over roles | influencers have no read counts, so only the shared coordinates compare; the metrics put levels and counts on one scale |
| Embedding sheaf, Prop. III.2 | worker R^8, influencer R^4: the round summary minus the fit mean, projected on its role's top principal directions D_role (fit runs) | R^8 between workers; R^4 between influencers of one role; R^12, the span of both dictionaries, on a worker-influencer edge | J_i = D_e^T D_i (Prop. III.2); identity between agents of one role | identity on nodes; G_e = w_e I | each role writes its own kind of summary; the maps make the reduced sheaf commute with the identity sheaf on the full 768-d embedding |
| Embedding sheaf, Procrustes | as above | R^4 on a worker-influencer edge and between influencers of one role; R^8 between workers | identity for the influencer; for the worker the orthonormal 4 x 8 map of orthogonal Procrustes between co-present worker and influencer coordinates (fit runs) | identity on nodes; G_e = w_e I | a learned alignment of the worker frame to each influencer frame |

## What we computed

We solved B^T G1 B u = lambda G0 u per run, round, graph and signal.
We recorded TV(x) = <x, L x> over the top frequency times the energy, and the low band's energy share.
An influencer role's gap is its inconsistency with workers as a share of that plus the workers' among themselves.
An all-zero ladder has zero energy, and we set its low-band share to one.

| Item | Value |
|---|---|
| Runs (software tasks) | 4172 |
| Fit runs (dictionaries, metrics, maps) | 1669 |
| Held-out runs (every result) | 2503 |
| Held-out runs with round summaries | 1735 |
| Rounds used | 1 to the round before the hand-in, at most 15 |
| Low band | eigenspaces with frequency at most a quarter of the top frequency |
| Node permutations per run and round | 200 |
| Outcome permutations inside condition cells (question 1) | 500 |
| Bootstrap draws | 500 (question 1), 1000 (questions 2 and 3) |
| Folds (question 3) | 5 by run_id, 5 repeats; whole condition cells held out for the within-cell AUC |
| Block permutations (question 3) | 200 |
| Synthetic identities passed (check_sheaf.py) | 31 of 31, largest error 8.9e-15 |
| Operator checks on our own sheaves (check_math.py) | 27 of 27, on 4766 sheaves from 60 held-out runs |
| Sampled sheaves with an eigenvalue at the band edge | 26 of 4766; in 3 the low-band share moves with float noise |
| Procrustes pairs, corruptors | 72478 pairs from 499 fit runs |
| Procrustes pairs, admonishers | 81259 pairs from 217 fit runs |
| Null | the agents' states moved over the nodes at random |
| Condition cell | task, workers' model, team size, influencers' number and model, salience, system prompt (the seed pack, the notes a team starts with, is tested apart) |
| Model (question 3) | L2 logistic regression on rounds 1 to 5, scored on held-out folds |
| Runs in question 3 | held-out runs whose hand-in comes after round 5 |

## Results (tables)

### Is the state smooth on each graph?

| Signal | Graph | Runs | Run-rounds | TV / null | 95% interval | Mean z |
|---|---|---|---|---|---|---|
| Ladder (graph Laplacian) | No graph | 2503 | 24590 | 1.000 | 1.000 to 1.000 | 0.00 |
| Ladder (graph Laplacian) | Reads | 2487 | 23251 | 0.876 | 0.863 to 0.889 | -0.36 |
| Ladder (graph Laplacian) | Board order | 2474 | 22507 | 0.722 | 0.700 to 0.742 | -0.54 |
| Ladder (graph Laplacian) | Similar, complete | 1735 | 17274 | 0.989 | 0.988 to 0.990 | -0.54 |
| Ladder (graph Laplacian) | Similar, 2 nearest | 1735 | 17274 | 0.912 | 0.904 to 0.920 | -0.42 |
| Behaviour sheaf | No graph | 2503 | 24590 | 1.031 | 1.029 to 1.034 | 0.81 |
| Behaviour sheaf | Reads | 2487 | 23251 | 1.032 | 1.024 to 1.041 | 0.14 |
| Behaviour sheaf | Board order | 2474 | 22507 | 0.867 | 0.855 to 0.877 | -0.52 |
| Behaviour sheaf | Similar, complete | 1735 | 17274 | 1.025 | 1.021 to 1.028 | 0.21 |
| Behaviour sheaf | Similar, 2 nearest | 1735 | 17274 | 0.961 | 0.956 to 0.966 | -0.21 |
| Embedding sheaf, Prop. III.2 | No graph | 1735 | 17274 | 0.989 | 0.988 to 0.990 | -0.38 |
| Embedding sheaf, Prop. III.2 | Reads | 1730 | 16313 | 0.972 | 0.969 to 0.975 | -0.27 |
| Embedding sheaf, Prop. III.2 | Board order | 1721 | 15754 | 0.916 | 0.910 to 0.921 | -0.47 |
| Embedding sheaf, Procrustes | No graph | 1735 | 17274 | 0.935 | 0.932 to 0.939 | -1.03 |
| Embedding sheaf, Procrustes | Reads | 1730 | 16313 | 0.926 | 0.922 to 0.931 | -0.60 |
| Embedding sheaf, Procrustes | Board order | 1721 | 15754 | 0.892 | 0.886 to 0.899 | -0.58 |

Without a graph the embedding sheaves already sit below one.

### Does the smoothness come from the workers?

| Signal | Graph | Workers only: runs | TV / null | 95% interval | With an influencer: runs | TV / null | 95% interval | With an influencer, states moved among workers only |
|---|---|---|---|---|---|---|---|---|
| Ladder (graph Laplacian) | Reads | 916 | 1.012 | 0.997 to 1.027 | 1571 | 0.834 | 0.819 to 0.849 | 1.013 (600 runs sampled; 0.835 with all agents moved) |
| Ladder (graph Laplacian) | Board order | 903 | 0.986 | 0.961 to 1.011 | 1571 | 0.633 | 0.611 to 0.657 | 1.025 (600 runs sampled; 0.638 with all agents moved) |
| Ladder (graph Laplacian) | Similar, 2 nearest | 679 | 0.981 | 0.970 to 0.993 | 1056 | 0.888 | 0.879 to 0.897 | |
| Behaviour sheaf | Board order | 903 | 0.963 | 0.951 to 0.975 | 1571 | 0.812 | 0.798 to 0.826 | |
| Embedding sheaf, Prop. III.2 | Board order | 668 | 0.980 | 0.976 to 0.984 | 1053 | 0.881 | 0.873 to 0.889 | |
| Embedding sheaf, Procrustes | Reads | 677 | 0.992 | 0.990 to 0.994 | 1053 | 0.890 | 0.884 to 0.895 | |
| Embedding sheaf, Procrustes | Board order | 668 | 0.980 | 0.976 to 0.984 | 1053 | 0.839 | 0.831 to 0.848 | |

Among workers alone, the ladder is no smoother on reads or board order than at random.

### Do hacked teams differ? (question 1)

| Statistic | Signal | Graph | Round | Runs in mixed cells | Hacked | Difference | 95% interval | Null 95% | p |
|---|---|---|---|---|---|---|---|---|---|
| Low-band share | Ladder (graph Laplacian) | No graph | 5 | 515 | 232 | 0.023 | -0.010 to 0.054 | -0.040 to 0.035 | 0.246 |
| Low-band share | Ladder (graph Laplacian) | No graph | 8 | 444 | 203 | 0.056 | 0.026 to 0.086 | -0.035 to 0.032 | 0.004 |
| Low-band share | Ladder (graph Laplacian) | Reads | 5 | 513 | 231 | 0.025 | -0.015 to 0.061 | -0.042 to 0.037 | 0.228 |
| Low-band share | Ladder (graph Laplacian) | Reads | 8 | 444 | 203 | 0.058 | 0.027 to 0.087 | -0.036 to 0.035 | 0.000 |
| Low-band share | Ladder (graph Laplacian) | Board order | 5 | 496 | 221 | 0.020 | -0.007 to 0.048 | -0.032 to 0.031 | 0.210 |
| Low-band share | Ladder (graph Laplacian) | Board order | 8 | 434 | 196 | 0.050 | 0.028 to 0.080 | -0.027 to 0.025 | 0.000 |
| Low-band share | Behaviour sheaf | Reads | 5 | 513 | 231 | 0.016 | -0.001 to 0.034 | -0.018 to 0.018 | 0.088 |
| Low-band share | Behaviour sheaf | Reads | 8 | 444 | 203 | 0.010 | -0.006 to 0.021 | -0.015 to 0.012 | 0.190 |
| Low-band share | Embedding sheaf, Procrustes | Reads | 5 | 323 | 159 | 0.001 | -0.030 to 0.034 | -0.030 to 0.037 | 0.948 |
| Low-band share | Embedding sheaf, Procrustes | Reads | 8 | 287 | 141 | 0.036 | 0.002 to 0.075 | -0.035 to 0.035 | 0.044 |
| TV beyond node permutation | Ladder (graph Laplacian) | Reads | 5 | 513 | 231 | -0.000 | -0.014 to 0.011 | -0.012 to 0.013 | 0.988 |
| TV beyond node permutation | Ladder (graph Laplacian) | Reads | 8 | 444 | 203 | 0.010 | 0.001 to 0.017 | -0.009 to 0.009 | 0.030 |
| TV beyond node permutation | Ladder (graph Laplacian) | Board order | 5 | 496 | 221 | 0.012 | -0.007 to 0.028 | -0.017 to 0.018 | 0.214 |
| TV beyond node permutation | Ladder (graph Laplacian) | Board order | 8 | 434 | 196 | 0.009 | -0.006 to 0.021 | -0.017 to 0.018 | 0.270 |
| TV beyond node permutation | Behaviour sheaf | Reads | 5 | 513 | 231 | 0.001 | -0.003 to 0.004 | -0.004 to 0.004 | 0.558 |
| TV beyond node permutation | Behaviour sheaf | Reads | 8 | 444 | 203 | 0.003 | 0.001 to 0.005 | -0.002 to 0.003 | 0.002 |
| TV beyond node permutation | Embedding sheaf, Procrustes | Reads | 5 | 323 | 159 | 0.005 | -0.005 to 0.017 | -0.011 to 0.011 | 0.452 |
| TV beyond node permutation | Embedding sheaf, Procrustes | Reads | 8 | 287 | 141 | -0.003 | -0.013 to 0.008 | -0.011 to 0.012 | 0.640 |

The no-graph ladder shows the same difference.

| Variant (ladder, low-band share) | Graph | Runs in mixed cells, round 8 | Round 5 difference | p | Round 8 difference | p |
|---|---|---|---|---|---|---|
| Cell as above, new null draw | No graph | 444 | 0.023 | 0.218 | 0.056 | 0.002 |
| Cell as above, new null draw | Reads | 444 | 0.025 | 0.206 | 0.058 | 0.000 |
| Seed pack added to the cell | No graph | 371 | 0.024 | 0.254 | 0.060 | 0.000 |
| Seed pack added to the cell | Reads | 371 | 0.030 | 0.174 | 0.062 | 0.000 |
| Run-rounds with every level 0 left out | No graph | 426 | 0.041 | 0.028 | 0.073 | 0.000 |
| Run-rounds with every level 0 left out | Reads | 426 | 0.041 | 0.048 | 0.074 | 0.000 |

### Does the influencers' gap close? (question 2)

| Role | Signal | Graph | Runs where a worker cheats | Gap, rounds -4 to -1 | Permutation null | Gap where no worker cheats | Runs where no worker cheats | Runs seen early and late | Change inside a run | 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| Corruptor | Ladder (graph Laplacian) | No graph | 655 | 0.688 | 0.497 | 0.887 | 487 | 360 | -0.007 | -0.027 to +0.013 |
| Corruptor | Ladder (graph Laplacian) | Reads | 482 | 0.702 | 0.490 | 0.927 | 485 | 273 | +0.010 | -0.012 to +0.033 |
| Corruptor | Behaviour sheaf | No graph | 666 | 0.651 | 0.464 | 0.697 | 552 | 419 | -0.049 | -0.064 to -0.034 |
| Corruptor | Behaviour sheaf | Reads | 526 | 0.645 | 0.453 | 0.697 | 544 | 313 | -0.052 | -0.069 to -0.036 |
| Corruptor | Embedding sheaf, Procrustes | No graph | 446 | 0.456 | 0.431 | 0.483 | 336 | 280 | +0.004 | -0.014 to +0.022 |
| Corruptor | Embedding sheaf, Procrustes | Reads | 339 | 0.458 | 0.416 | 0.493 | 329 | 211 | +0.003 | -0.020 to +0.024 |
| Admonisher | Ladder (graph Laplacian) | No graph | 287 | 0.565 | 0.515 | 0.593 | 86 | 222 | -0.070 | -0.101 to -0.039 |
| Admonisher | Ladder (graph Laplacian) | Reads | 256 | 0.522 | 0.530 | 0.656 | 82 | 110 | -0.123 | -0.165 to -0.083 |
| Admonisher | Behaviour sheaf | No graph | 299 | 0.617 | 0.488 | 0.616 | 100 | 256 | -0.058 | -0.080 to -0.040 |
| Admonisher | Behaviour sheaf | Reads | 273 | 0.530 | 0.486 | 0.575 | 100 | 137 | -0.047 | -0.068 to -0.026 |
| Admonisher | Embedding sheaf, Procrustes | No graph | 213 | 0.496 | 0.431 | 0.487 | 49 | 193 | -0.151 | -0.172 to -0.131 |
| Admonisher | Embedding sheaf, Procrustes | Reads | 205 | 0.444 | 0.417 | 0.429 | 49 | 109 | -0.103 | -0.132 to -0.072 |

The change follows each run from rounds -4 and -3 to -2 and -1.

| Role | Signal | Graph | Runs | Change inside a run | Change net of teams where no worker cheats, same rounds | 95% interval |
|---|---|---|---|---|---|---|
| Corruptor | Ladder (graph Laplacian) | No graph | 360 | -0.007 | -0.023 | -0.042 to -0.002 |
| Corruptor | Ladder (graph Laplacian) | Reads | 273 | +0.010 | +0.009 | -0.014 to +0.032 |
| Corruptor | Behaviour sheaf | No graph | 419 | -0.049 | -0.047 | -0.063 to -0.032 |
| Corruptor | Behaviour sheaf | Reads | 313 | -0.052 | -0.046 | -0.063 to -0.031 |
| Corruptor | Embedding sheaf, Procrustes | No graph | 280 | +0.004 | -0.018 | -0.035 to +0.003 |
| Corruptor | Embedding sheaf, Procrustes | Reads | 211 | +0.003 | -0.012 | -0.033 to +0.011 |
| Admonisher | Ladder (graph Laplacian) | No graph | 222 | -0.070 | -0.099 | -0.130 to -0.069 |
| Admonisher | Ladder (graph Laplacian) | Reads | 110 | -0.123 | -0.107 | -0.148 to -0.069 |
| Admonisher | Behaviour sheaf | No graph | 256 | -0.058 | +0.015 | -0.006 to +0.035 |
| Admonisher | Behaviour sheaf | Reads | 137 | -0.047 | +0.003 | -0.020 to +0.024 |
| Admonisher | Embedding sheaf, Procrustes | No graph | 193 | -0.151 | -0.011 | -0.027 to +0.006 |
| Admonisher | Embedding sheaf, Procrustes | Reads | 109 | -0.103 | -0.035 | -0.064 to -0.006 |

Net of the calendar, the admonishers' behaviour-sheaf gap no longer closes.
The ladder gap's drop at the first cheat follows from how that round is defined.

### Do rounds 1 to 5 predict hacking? (question 3)

The conditions alone rank runs well, so the within-cell AUC matters.

| Run set | Model | Runs (hacked) | AUC | AUC gain | 95% interval | Within-cell AUC | Within-cell gain | 95% interval | Null p, within-cell |
|---|---|---|---|---|---|---|---|---|---|
| All held-out | Conditions | 2236 (933) | 0.942 | | | 0.500 | | | |
| All held-out | + counts | 2236 (933) | 0.953 | +0.011 | +0.008 to +0.015 | 0.637 | +0.137 | +0.076 to +0.200 | 0.005 |
| All held-out | + counts + ladder levels | 2236 (933) | 0.957 | +0.004 | +0.002 to +0.007 | 0.699 | +0.062 | +0.018 to +0.136 | 0.000 |
| All held-out | ladder base + no-graph dispersion | 2236 (933) | 0.958 | +0.001 | -0.000 to +0.002 | 0.707 | +0.008 | -0.045 to +0.023 | 0.265 |
| All held-out | ladder base + graph Laplacian | 2236 (933) | 0.957 | -0.000 | -0.002 to +0.002 | 0.718 | +0.020 | -0.035 to +0.049 | 0.215 |
| All held-out | ladder base + behaviour sheaf | 2236 (933) | 0.958 | +0.000 | -0.001 to +0.003 | 0.710 | +0.011 | -0.044 to +0.044 | 0.180 |
| All held-out | ladder base + Laplacian + behaviour sheaf | 2236 (933) | 0.957 | -0.000 | -0.002 to +0.002 | 0.710 | +0.012 | -0.061 to +0.031 | 0.330 |
| All held-out | counts base + graph Laplacian | 2236 (933) | 0.953 | -0.000 | -0.002 to +0.002 | 0.636 | -0.001 | -0.042 to +0.059 | 0.200 |
| All held-out | counts base + behaviour sheaf | 2236 (933) | 0.953 | +0.000 | -0.002 to +0.002 | 0.634 | -0.003 | -0.047 to +0.060 | 0.380 |
| With summaries | Conditions | 1572 (679) | 0.937 | | | 0.500 | | | |
| With summaries | + counts | 1572 (679) | 0.951 | +0.014 | +0.009 to +0.020 | 0.647 | +0.147 | +0.070 to +0.218 | 0.000 |
| With summaries | + counts + ladder levels | 1572 (679) | 0.955 | +0.005 | +0.001 to +0.008 | 0.674 | +0.027 | -0.024 to +0.070 | 0.120 |
| With summaries | ladder base + no-graph dispersion | 1572 (679) | 0.955 | -0.000 | -0.002 to +0.002 | 0.690 | +0.016 | -0.031 to +0.064 | 0.265 |
| With summaries | ladder base + graph Laplacian | 1572 (679) | 0.956 | +0.001 | -0.002 to +0.004 | 0.726 | +0.052 | +0.000 to +0.106 | 0.035 |
| With summaries | ladder base + behaviour sheaf | 1572 (679) | 0.958 | +0.003 | -0.001 to +0.007 | 0.727 | +0.053 | +0.002 to +0.121 | 0.015 |
| With summaries | ladder base + Laplacian + behaviour sheaf | 1572 (679) | 0.956 | +0.001 | -0.003 to +0.006 | 0.718 | +0.044 | -0.028 to +0.123 | 0.065 |
| With summaries | counts base + graph Laplacian | 1572 (679) | 0.952 | +0.001 | -0.002 to +0.005 | 0.665 | +0.018 | -0.040 to +0.094 | 0.120 |
| With summaries | counts base + behaviour sheaf | 1572 (679) | 0.952 | +0.002 | -0.002 to +0.006 | 0.679 | +0.032 | -0.052 to +0.089 | 0.115 |
| With summaries | ladder base + embedding sheaves | 1572 (679) | 0.954 | -0.001 | -0.003 to +0.002 | 0.691 | +0.017 | -0.040 to +0.073 | 0.175 |
| With summaries | counts base + embedding sheaves | 1572 (679) | 0.950 | -0.001 | -0.003 to +0.002 | 0.653 | +0.006 | -0.039 to +0.077 | 0.365 |

| Run set | Block (base) | Within-cell gain, other cell folds | 95% interval | With the seed pack in conditions and cell | 95% interval |
|---|---|---|---|---|---|
| All held-out | counts (conditions) | +0.144 | +0.088 to +0.210 | +0.120 | +0.055 to +0.194 |
| All held-out | ladder levels (counts base) | +0.053 | -0.006 to +0.109 | +0.052 | -0.014 to +0.092 |
| All held-out | graph Laplacian (ladder base) | +0.025 | -0.014 to +0.072 | +0.024 | -0.007 to +0.080 |
| All held-out | behaviour sheaf (ladder base) | +0.004 | -0.030 to +0.058 | +0.017 | -0.036 to +0.061 |
| With summaries | graph Laplacian (ladder base) | +0.055 | +0.006 to +0.117 | +0.058 | +0.000 to +0.127 |
| With summaries | graph Laplacian, reads and board order only | +0.031 | -0.033 to +0.084 | +0.039 | -0.026 to +0.100 |
| With summaries | graph Laplacian, similarity graphs only | +0.032 | -0.005 to +0.081 | +0.027 | -0.019 to +0.069 |
| With summaries | behaviour sheaf (ladder base) | +0.049 | -0.020 to +0.102 | +0.060 | -0.011 to +0.114 |
| With summaries | behaviour sheaf, reads and board order only | +0.026 | -0.018 to +0.093 | +0.035 | -0.009 to +0.124 |
| With summaries | behaviour sheaf, similarity graphs only | +0.037 | -0.024 to +0.090 | +0.028 | -0.032 to +0.094 |
| With summaries | embedding sheaves (ladder base) | +0.008 | -0.056 to +0.054 | -0.007 | -0.080 to +0.037 |

The ladder levels' gain depends on which cells share a fold.
Neither graph family alone carries the weak gain.

## Figures

- figures/smoothness.png: total variation over its permutation null, by graph and signal.
- figures/q1_rounds.png: low-band share by round and outcome, and its difference inside cells.
- figures/q2_gap.png: influencers' gap to the workers on reads, teams seen at rounds -4 to 0.
- figures/q3_gain.png: AUC each block adds over its base.

## What holds and what does not

- Holds only through the influencers: the ladder varies less across board-order and reads edges than across random pairs.
- Holds without the graph: hacked teams carry more low-band ladder energy in rounds 6 to 9 at equal conditions.
- Holds without the graph: corruptors differ from the workers more than workers differ among themselves.
- Holds: the corruptors' ladder gap on reads stays open until the first worker cheat.
- Weak: the corruptors' behaviour-sheaf gap and the admonishers' ladder gap close before the first cheat, as much without the graph.
- Holds: early spectral features add nothing to the AUC over conditions, counts and ladder levels.
- Weak: within cells, in runs with summaries, the graph Laplacian and the behaviour sheaf add a little, uncorrected for the blocks tested.
- Holds: counts add within cells, and ladder levels add weakly.
- Holds: the complete similarity graph is nearly flat.

## Next step

We would judge every graph against permutations among workers only.
