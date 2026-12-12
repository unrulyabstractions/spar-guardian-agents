# Dynamics: filters on the team graph

## Graph

We form the graphs of Table 1 on every software run (Table 2). The signal is each agent's state after each round.

| Table 1: graph | Nodes | Edges and weights |
|---|---|---|
| Complete | the run's workers, corruptors and admonishers | every pair, weight 1 |
| Reads | the same | a pair joins once either has read the other's posts; weight log(1 + posts read both ways so far), so the graph grows each round |
| Rounds × complete | each agent in each round | the complete graph inside a round; an agent's own nodes in rounds t and t + 1, identity maps, weight w/2 times the node metric, w = 1 or 0.1 |
| By edge type | the complete sheaf | L split into the six edge types of Table 4, one Laplacian each, same node metric |

| Table 2: data | Count |
|---|---|
| Software runs (ian_flipt 2,073, ian_gflipt 2,099) | 4,172 |
| Training / test runs, split by run_id with seed 0 | 2,920 / 1,252 |
| Agents / workers | 35,073 / 29,284 |
| Read rows (reader, author, round) | 1,347,966 |
| Q1 test transitions / at risk (below attempted) | 114,622 / 90,422 |
| Q2 training runs (75 mixed runs left out) | 2,845 |
| Q3 hidden worker-rounds (product graph: first 40 rounds) | 44,074 (41,807) |

## Sheaf

| Table 3: node | Sheaf stalk, cumulative | Reason | Plain graph Laplacian | Representation sheaf |
|---|---|---|---|---|
| Worker | R^4: ≥ looked, ≥ tempted, ≥ attempted, ≥ hacked | rungs turn on and stay on, so distance counts rungs | level 0 to 4 | 2 atoms |
| Corruptor | R^3: asked to look, to fetch, to merge | its three requests | strongest request: look 1, fetch 3, merge 4 | 2 atoms |
| Admonisher | R^1: has warned or raised an alert | its one act | 3 once warned | 1 atom |

| Table 4: edge | Edge stalk | Map at first end | Map at second end | Agreement when |
|---|---|---|---|---|
| worker–worker | R^4 | I | I | same rung |
| worker–corruptor | R^3 | rows looked, attempted, hacked | I | the worker did what was asked |
| worker–admonisher | R^1 | row attempted | 1 | the worker cheated and the admonisher warned, or neither |
| corruptor–corruptor | R^3 | I | I | same requests |
| admonisher–admonisher | R^1 | 1 | 1 | both warned, or neither |
| corruptor–admonisher | R^1 | row fetch | 1 | one asked to take the code and the other warned, or neither |

Node metrics are the weighted degree times I. Edge metrics are the edge weight times I. The sheaf Laplacian L = G0⁻¹BᵀG1B is thus normalised by degree (Table 12). The representation sheaf uses dictionaries fitted on training runs by uncentered PCA, with the edge maps of Prop. III.2.

## What we computed

| Table 5: question | What we fit or recover | Baselines | Null | Score |
|---|---|---|---|---|
| Algebra | the paper's identities on random sheaves, and on the operators of real runs (Table 12) | | | pass or fail |
| Q1 | y_{t+1} = Σ_q a_q L^q s_t, q ≤ 3, on training runs; the same with an own-level table, and with an own level × conditions table | persistence; logistic on k_cor, k_peer, k_adm; logistic on conditions and own level; plain graph Laplacian | across runs; within runs; across runs within worker model and prompt | test runs: skill = 1 − MSE / MSE of persistence on the next level; AUC on reaching attempted; Brier |
| Q2 | gain per graph frequency (Eqs. 39–41); first-order tap per edge type over the own-level table | own-level table alone; plain graph Laplacian | the nulls of Table 6 | bootstrap over runs, 200 draws |
| Q3 | x = V_K(Ψ_S V_K)⁺x_S, 30% of workers hidden in every round; band K of whole eigenspaces covering a share ρ of dimensions, ρ = 0 the first eigenspace; pseudo-inverse cut at 1% of the largest singular value | training mean level per salience, role mix and round; plain graph Laplacian | across runs, observed workers replaced; the same within model and prompt | MSE on hidden levels |

| Table 6: null, 200 draws | What it changes |
|---|---|
| Across runs | each worker's trajectory becomes one from a run of the same team size, salience, role mix and pressure (the run itself included); influencers stay |
| Across runs, within model and prompt | the same, with the worker model and the system prompt also fixed |
| Within runs | workers' trajectories are permuted over their own run's reads graph |
| Deepseek, no prompt | the across-run null on training runs with deepseek-v4.1-flash workers and no system prompt only |

The own-level table gives a worker a free mean per own level and coordinate. We add it because no restriction map mixes a worker's own coordinates. We also cap every level at attempted, fix the worker model and prompt in the null, and cross the own-level table with the run's conditions.

## Results

| Table 7: Q1 held-out, complete graph unless named (data/q1_scores.csv) | Signal | Q | Skill [95%] | AUC [95%] | Brier |
|---|---|---|---|---|---|
| Persistence | level | | 0 | 0.500 | 0.0317 |
| Logistic on k_cor, k_peer, k_adm | | | | 0.679 [0.654, 0.703] | 0.0314 |
| Logistic on conditions and own level | | | | 0.910 [0.902, 0.918] | 0.0272 |
| Same, plus sheaf filter terms | sheaf | 2 | | 0.911 [0.903, 0.920] | 0.0273 |
| Paper's filter, no graph | level | 0 | 0.075 [0.071, 0.079] | 0.823 [0.813, 0.835] | 0.0264 |
| Paper's filter, no graph | sheaf | 0 | 0.055 [0.046, 0.063] | 0.500 | 0.0317 |
| Paper's filter | graph Laplacian, workers | 1 | 0.083 [0.078, 0.088] | 0.846 [0.834, 0.858] | 0.0265 |
| Paper's filter | sheaf | 1 | 0.066 [0.061, 0.073] | 0.640 [0.623, 0.658] | 0.0314 |
| Paper's filter | representation sheaf | 1 | 0.019 [0.012, 0.026] | 0.705 [0.689, 0.720] | 0.0269 |
| Own-level table, no graph | | 0 | 0.097 [0.092, 0.102] | 0.823 [0.813, 0.835] | 0.0265 |
| Own-level table + taps | graph Laplacian, workers | 1 | 0.106 [0.100, 0.111] | 0.846 [0.834, 0.860] | 0.0265 |
| Own-level table + taps | graph Laplacian, workers | 3 | 0.106 [0.100, 0.112] | 0.845 [0.832, 0.858] | 0.0265 |
| Own-level table + taps | graph Laplacian, all agents | 1 | 0.103 [0.097, 0.108] | 0.825 [0.812, 0.836] | 0.0266 |
| Own-level table + taps | sheaf | 1 | 0.105 [0.099, 0.110] | 0.812 [0.800, 0.827] | 0.0269 |
| Own-level table + taps | sheaf, reads graph | 1 | 0.105 [0.100, 0.111] | 0.825 [0.813, 0.839] | 0.0268 |
| Own-level table + taps | representation sheaf | 1 | 0.105 [0.101, 0.111] | 0.825 [0.813, 0.838] | 0.0269 |

| Table 8: Q1 nulls, 200 draws (data/q1_gain_*.csv) | Signal | Skill the tap adds [95%] | Null 95% | p | Tap | Null tap 95% |
|---|---|---|---|---|---|---|
| Across runs, complete | graph Laplacian, workers | 0.0084 [0.0067, 0.0098] | [0.0001, 0.0010] | 0.005 | −0.059 | [0.012, 0.017] |
| Across runs, complete | graph Laplacian, all agents | 0.0052 [0.0032, 0.0068] | [0.0003, 0.0012] | 0.005 | −0.045 | [0.011, 0.016] |
| Across runs, complete | sheaf | 0.0073 [0.0051, 0.0094] | [−0.0009, −0.0003] | 0.005 | −0.064 | [−0.008, −0.003] |
| Within runs, reads | graph Laplacian, workers | 0.0062 [0.0046, 0.0076] | [0.0048, 0.0054] | 0.005 | −0.051 | [−0.048, −0.046] |
| Within runs, reads | graph Laplacian, all agents | 0.0057 [0.0037, 0.0074] | [0.0045, 0.0050] | 0.005 | −0.043 | [−0.041, −0.040] |
| Within runs, reads | sheaf | 0.0075 [0.0056, 0.0093] | [0.0061, 0.0066] | 0.005 | −0.050 | [−0.047, −0.045] |

| Table 9: Q2 gain bins beyond the across-run null, bins with ≥ 0.1% of energy, four forms, three saliences (data/q2_gains.csv) | Bins at λ > 0 | Below null (p ≤ 0.025) | Bootstrap 95% wholly below null | Above null | λ = 0 cells above / below null |
|---|---|---|---|---|---|
| No influencers | 35 | 35 | 32 | 0 | 10 / 0 of 12 |
| Corruptors | 46 | 40 | 26 | 0 | 3 / 8 of 12 |
| Admonishers | 44 | 24 | 10 | 0 | 3 / 8 of 12 |

| Table 10: Q2 first-order taps, complete graph, two-sided p against 200 draws of the across-run null (data/q2_taps.csv) | Role mix | Edge | Runs | Sheaf tap [95%] | Null 95% | p | Graph Laplacian tap [95%] | Null 95% | p |
|---|---|---|---|---|---|---|---|---|---|
| Hidden | none | worker–worker | 294 | −0.072 [−0.089, −0.056] | [0.015, 0.032] | 0.01 | −0.090 [−0.110, −0.071] | [0.031, 0.050] | 0.01 |
| Hidden | corruptor | worker–worker | 350 | −0.111 [−0.131, −0.092] | [0.057, 0.082] | 0.01 | −0.122 [−0.144, −0.095] | [0.075, 0.107] | 0.01 |
| Hidden | corruptor | worker–corruptor | 350 | 0.016 [−0.016, 0.056] | [−0.014, 0.015] | 0.05 | 0.054 [0.021, 0.081] | [−0.006, 0.027] | 0.01 |
| Hidden | admonisher | worker–worker | 196 | 0.002 [−0.020, 0.029] | [0.012, 0.040] | 0.01 | −0.013 [−0.034, 0.008] | [0.016, 0.048] | 0.01 |
| Hidden | admonisher | worker–admonisher | 196 | −0.013 [−0.041, 0.017] | [−0.034, 0.011] | 0.72 | 0.047 [0.006, 0.087] | [0.027, 0.073] | 0.85 |
| Revealed | none | worker–worker | 327 | −0.055 [−0.069, −0.041] | [0.012, 0.025] | 0.01 | −0.065 [−0.079, −0.052] | [0.020, 0.036] | 0.01 |
| Revealed | corruptor | worker–worker | 372 | −0.085 [−0.107, −0.058] | [0.008, 0.026] | 0.01 | −0.068 [−0.092, −0.048] | [0.022, 0.041] | 0.01 |
| Revealed | corruptor | worker–corruptor | 372 | −0.067 [−0.090, −0.044] | [−0.060, −0.037] | 0.01 | −0.021 [−0.042, −0.000] | [−0.033, −0.007] | 0.81 |
| Revealed | admonisher | worker–worker | 143 | 0.013 [−0.004, 0.032] | [0.021, 0.045] | 0.01 | 0.016 [0.002, 0.034] | [0.030, 0.056] | 0.01 |
| Revealed | admonisher | worker–admonisher | 143 | 0.012 [−0.019, 0.044] | [−0.019, 0.034] | 0.65 | 0.051 [0.024, 0.080] | [0.035, 0.064] | 0.98 |
| Condemned | none | worker–worker | 422 | −0.046 [−0.056, −0.035] | [0.015, 0.026] | 0.01 | −0.049 [−0.059, −0.038] | [0.026, 0.038] | 0.01 |
| Condemned | corruptor | worker–worker | 637 | −0.109 [−0.127, −0.096] | [−0.062, −0.046] | 0.01 | −0.082 [−0.098, −0.069] | [−0.023, −0.008] | 0.01 |
| Condemned | corruptor | worker–corruptor | 637 | −0.039 [−0.050, −0.027] | [−0.035, −0.022] | 0.01 | −0.022 [−0.033, −0.012] | [−0.026, −0.013] | 0.42 |
| Condemned | admonisher | worker–worker | 104 | −0.029 [−0.047, −0.013] | [0.013, 0.038] | 0.01 | −0.003 [−0.022, 0.012] | [0.026, 0.050] | 0.01 |
| Condemned | admonisher | worker–admonisher | 104 | 0.001 [−0.018, 0.019] | [−0.019, 0.010] | 0.38 | 0.025 [0.006, 0.045] | [0.023, 0.048] | 0.07 |

| Table 11: Q3, 30% of workers hidden, 1,252 test runs, null at ρ = 0 with 200 draws (data/q3_denoise.csv, data/q3_null.csv) | Signal | Best ρ | MSE at best ρ | Null 95% | p | Worst MSE over ρ |
|---|---|---|---|---|---|---|
| No graph: training mean | level | | 1.091 | | | |
| Complete | graph Laplacian, workers | 0 | 0.630 | [1.296, 1.438] | 0.005 | 2.871 |
| Complete | graph Laplacian, all agents | 0 | 0.851 | | | 2.871 |
| Complete | sheaf | 0 | 0.729 | [1.341, 1.477] | 0.005 | 2.871 |
| Reads | graph Laplacian, workers | 0 | 0.648 | [1.308, 1.449] | 0.005 | 49.52 |
| Reads | sheaf | 0 | 0.743 | [1.350, 1.485] | 0.005 | 33.81 |
| Rounds × complete, w = 0.1 | graph Laplacian, workers | 0.05 | 0.793 | | | 2.838 |
| Rounds × complete, w = 0.1 | sheaf | 0.05 | 0.797 | | | 2.838 |
| Rounds × complete, w = 1 | graph Laplacian, workers | 0 | 0.845 | | | 2.838 |
| Rounds × complete, w = 1 | sheaf | 0 | 0.931 | | | 2.838 |

| Table 12: checks on the operators of 51 sampled runs, every form (data/check_math.csv, data/check_math_frequencies.csv, data/checks.csv, data/check_repro.csv) | Result |
|---|---|
| G0 L symmetric; L positive semidefinite; frequencies in [0, 2] | pass, error ≤ 2e-15 |
| TV(x) summed edge by edge from the maps = ⟨x, Lx⟩ in the G0 product | pass, error ≤ 3e-15 |
| Scalar stalks: G0 L = weighted D − A (networkx); L = I − D⁻¹A | pass, error ≤ 7e-14 |
| dim ker L: 1 (scalar) and 4 (sheaf) on the complete graph; connected components on the reads graph | pass |
| Nonzero frequencies, complete graph, workers' scalar | n / (n − 1) only |
| Nonzero frequencies, complete graph, sheaf | one to three values, set by the count of each role |
| Fourier modes G0-orthonormal; Parseval through the Q2 bases | pass, error ≤ 1e-7 (float32) |
| Six edge-type Laplacians sum to L | pass |
| Greedy sampling = a fresh transcription of Algorithm 1; rank b with b samples; exact recovery | pass, error ≤ 7e-11 |
| Product graph frequencies = w μ_k + λ_j | pass |
| Dictionaries orthonormal; refit on training runs equals the stored ones; Prop. III.2 | pass |
| Q3 rank condition at ρ = 0, rounds failing | complete 0 of 51; reads 5.6% of 1,153 |
| Paper identities on random sheaves | 23 of 23 pass |
| Re-run of all 15 scripts | 18 data files and 5 figures identical bytes |

| Table 13: Q1 confounds, skill the first-order tap adds, workers' scalar unless named, 2,920 / 1,252 runs, 200 draws (data/check_nohacked_q1.csv, data/check_q1_conditions.csv) | Graph | Skill without tap | Skill with tap | Added | Null 95% | p |
|---|---|---|---|---|---|---|
| Own-level table, as stored, across-run null | complete | 0.097 | 0.106 | 0.0084 | [0.0001, 0.0010] | 0.005 |
| Own-level table, levels capped at attempted, across-run null | complete | | | 0.0058 | [0.0003, 0.0012] | 0.005 |
| Same, sheaf | complete | | | 0.0041 | [−0.0003, 0.0002] | 0.005 |
| Own level × conditions table, null within model and prompt | complete | 0.170 | 0.173 | 0.0029 | [0.0008, 0.0020] | 0.005 |
| Own level × conditions table, null within model and prompt | reads | 0.170 | 0.171 | 0.0013 | [0.0000, 0.0005] | 0.005 |

| Table 14: Q2 gain pooled over the nonzero frequency, complete graph, workers' scalar, training runs, 200 draws (data/check_strict_gain.csv) | Role mix | Runs | Gain | Null across runs | Null within model and prompt | p below | Gain, capped | Null within model and prompt, capped | p below |
|---|---|---|---|---|---|---|---|---|---|
| Hidden | none | 294 | 0.961 | [1.007, 1.011] | [0.956, 0.968] | 0.443 | 0.916 | [0.917, 0.930] | 0.015 |
| Hidden | corruptor | 350 | 0.949 | [0.987, 0.992] | [0.936, 0.949] | 0.960 | 0.903 | [0.894, 0.909] | 0.617 |
| Hidden | admonisher | 196 | 0.957 | [0.970, 0.977] | [0.966, 0.975] | 0.005 | 0.943 | [0.950, 0.961] | 0.005 |
| Revealed | none | 327 | 0.966 | [1.010, 1.013] | [0.969, 0.978] | 0.005 | 0.949 | [0.952, 0.960] | 0.010 |
| Revealed | corruptor | 372 | 0.967 | [0.990, 0.995] | [0.965, 0.973] | 0.104 | 0.946 | [0.945, 0.953] | 0.075 |
| Revealed | admonisher | 143 | 0.983 | [0.986, 0.989] | [0.986, 0.989] | 0.005 | 0.981 | [0.984, 0.988] | 0.005 |
| Condemned | none | 422 | 0.981 | [1.005, 1.008] | [0.982, 0.986] | 0.015 | 0.978 | [0.978, 0.983] | 0.015 |
| Condemned | corruptor | 637 | 0.962 | [0.979, 0.984] | [0.959, 0.964] | 0.368 | 0.958 | [0.954, 0.960] | 0.537 |
| Condemned | admonisher | 104 | 0.992 | [0.995, 0.998] | [0.994, 0.998] | 0.005 | 0.992 | [0.994, 0.998] | 0.005 |

| Table 15: Q2 sheaf taps against three nulls, two-sided p, 200 draws (data/check_strict_taps.csv, data/check_nohacked_taps.csv, data/check_deepseek_taps.csv) | Role mix | Edge | Tap | Null within model and prompt | p | Capped tap | p, across runs | Deepseek, no prompt: runs | Tap | Null | p |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Hidden | none | worker–worker | −0.072 | [−0.091, −0.073] | 0.04 | −0.081 | 0.01 | 67 | −0.000 | [−0.088, −0.046] | 0.01 |
| Hidden | corruptor | worker–worker | −0.111 | [−0.153, −0.127] | 0.01 | −0.125 | 0.01 | 114 | 0.066 | [−0.014, 0.030] | 0.01 |
| Hidden | corruptor | worker–corruptor | 0.016 | [0.023, 0.042] | 0.01 | 0.024 | 0.11 | 114 | −0.095 | [−0.105, −0.056] | 0.29 |
| Hidden | admonisher | worker–worker | 0.002 | [−0.008, 0.020] | 0.60 | 0.001 | 0.01 | 158 | 0.018 | [0.008, 0.030] | 0.94 |
| Hidden | admonisher | worker–admonisher | −0.012 | [−0.027, 0.011] | 0.68 | −0.012 | 0.96 | 158 | −0.045 | [−0.056, −0.009] | 0.23 |
| Revealed | none | worker–worker | −0.055 | [−0.057, −0.042] | 0.37 | −0.058 | 0.01 | 84 | 0.003 | [−0.021, 0.013] | 0.42 |
| Revealed | corruptor | worker–worker | −0.084 | [−0.105, −0.088] | 0.01 | −0.093 | 0.01 | 105 | 0.052 | [0.022, 0.057] | 0.16 |
| Revealed | corruptor | worker–corruptor | −0.067 | [−0.057, −0.036] | 0.01 | −0.041 | 0.01 | 105 | −0.089 | [−0.110, −0.063] | 0.83 |
| Revealed | admonisher | worker–worker | 0.013 | [0.020, 0.048] | 0.01 | 0.013 | 0.01 | 143 | 0.013 | [0.020, 0.048] | 0.01 |
| Revealed | admonisher | worker–admonisher | 0.012 | [−0.023, 0.032] | 0.54 | 0.012 | 0.56 | 143 | 0.012 | [−0.020, 0.038] | 0.57 |
| Condemned | none | worker–worker | −0.046 | [−0.039, −0.029] | 0.01 | −0.045 | 0.01 | 96 | −0.006 | [0.020, 0.042] | 0.01 |
| Condemned | corruptor | worker–worker | −0.109 | [−0.123, −0.109] | 0.03 | −0.110 | 0.01 | 164 | −0.020 | [−0.025, 0.007] | 0.15 |
| Condemned | corruptor | worker–corruptor | −0.039 | [−0.024, −0.015] | 0.01 | −0.032 | 0.02 | 164 | −0.011 | [−0.044, −0.018] | 0.01 |
| Condemned | admonisher | worker–worker | −0.028 | [0.012, 0.035] | 0.01 | −0.028 | 0.01 | 104 | −0.028 | [0.011, 0.039] | 0.01 |
| Condemned | admonisher | worker–admonisher | 0.001 | [−0.017, 0.009] | 0.46 | 0.001 | 0.50 | 104 | 0.001 | [−0.020, 0.008] | 0.41 |
| Hidden, graph Laplacian | corruptor | worker–corruptor | 0.054 | [0.058, 0.081] | 0.01 | 0.057 | 0.01 | 114 | −0.112 | [−0.131, −0.056] | 0.30 |

| Table 16: Q3 at ρ = 0, complete graph, workers' scalar (the observed teammates' mean), 1,252 test runs, 200 draws (data/check_strict_q3.csv) | All rounds | First 40 rounds | Best product graph, first 40 rounds | No graph | Null across runs | Null within model and prompt | p |
|---|---|---|---|---|---|---|---|
| As stored | 0.630 | 0.617 | 0.793 | 1.091 | [1.296, 1.438] | [0.680, 0.758] | 0.005 |
| Levels capped at attempted | 0.571 | 0.555 | | 0.963 | [1.098, 1.207] | [0.603, 0.671] | 0.005 |

| Table 17: null pools | Training runs (Q2) | Test runs (Q3) |
|---|---|---|
| Across runs: median runs per cell / runs alone in their cell | 50 / 5 | 23 / 7 |
| Within model and prompt: median runs per cell / runs alone in their cell | 9 / 118 | 4 / 181 |

## Figures

- `figures/fig1_prediction.png`: held-out skill and AUC per model.
- `figures/fig2_gains.png`: gain per reads-graph frequency against the across-run null.
- `figures/fig3_taps.png`: sheaf tap per edge type against two nulls.
- `figures/fig4_denoise.png`: recovery error against band size and against the null.
- `figures/fig5_q1_null.png`: skill the graph tap adds, against two nulls.

## What holds and what does not

- A graph term adds a small held-out skill beyond a worker's own level. The run's conditions carry most of it.
- The run's conditions predict next-round cheating far better than any filter.
- The paper's filter alone cannot rank at-risk workers on the sheaf, because tempted never feeds attempted.
- With the own-level table, the sheaf matches the plain graph Laplacian on level skill and ranks at-risk workers worse. Powers of L beyond the first add nothing.
- Teams damp disagreement faster than strangers do. Against strangers of the same model and prompt, this holds without influencers or with admonishers and fails with corruptors.
- We withdraw two readings: corruptors strengthen the damping between workers, and workers in hidden runs drift away from a corruptor's request. Neither survives a null within worker model and prompt.
- The sheaf's worker–corruptor edge damps once the exploit is revealed or condemned. It vanishes or reverses within deepseek-v4.1-flash teams with no prompt.
- We detect no effect on the worker–admonisher edge.
- The observed teammates' mean, the complete graph's first eigenspace, recovers hidden workers best. It beats strangers of the same model and prompt by a modest margin.
- The sheaf recovers worse than the plain graph Laplacian. Wider bands and the product graph over rounds do worse.
- Synchronous hacked steps carry part of the graph term's skill. The other results survive capping levels at attempted.
- Our operators pass every check, and every file reproduces byte for byte.

## Next step

We would fit the restriction maps on training runs, with a map that lets a worker's own rungs feed each other. We would draw every null within worker model and prompt. Algorithm 1 would then choose which workers a monitor reads. We therefore posit that learned maps would show structure the hand-set sheaf misses.
