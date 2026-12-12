# Design lattice: sheaf signal processing on conditions

## Claims the check changed

The verdicts and their evidence are in CHECK.md.

| Claim | Verdict |
|---|---|
| On the lattice the main-effects sheaf's residual is no smoother than relabelled nodes. | weakened |
| The interaction does not help prediction; worker and set-up combine almost additively (posited). | weakened |
| Random choice beats Algorithm 1 at most budgets. | weakened |
| The main-effects sheaf filter beats the logistic regression and its own rewired nulls. | weakened |

## Graph

We treat each **condition** as a node. A condition fixes the worker model, team size, corruptor count and model, admonisher count and model, salience, pressure and system prompt. Pressure is the software task's variant.

| Graph | Nodes | Edges | Runs | Two nodes are neighbours when |
|---|---|---|---|---|
| (a) Factor lattice | 1,079 conditions | 5,139 | 4,172 | they differ in one factor; team size, salience and the two counts move one step among the levels run with the other factors fixed; an influencer model is compared only where that influencer is present |
| (b) Worker models and influencer set-ups | 7 worker models, 28 set-ups (role, model, count) | 77 | 3,536 | runs with no system prompt paired them |
| (c) Outcome-profile kNN | 1,079 conditions | 6,317 | 4,172 | one is among the other's 10 nearest by 36 numbers: for each factor, the cumulative ladder of the runs sharing its level, the condition's own runs left out (training runs only when a prediction is scored) |
| (a) with frontier | 1,079 measured, 2,269 unrun | 20,454 | 4,172 | the lattice rule; an unrun condition is kept when it neighbours at least two measured ones |

## Sheaf

The paper assumes known restriction maps. We estimate ours from training runs wherever we score a prediction.

| Sheaf | Node stalk | Edge stalk | Restriction maps | Metrics | Reason from the data |
|---|---|---|---|---|---|
| **Ladder sheaf**, on (a) and (c) | R^4: share of runs at or above looked, tempted, attempted, hacked | R^4 | identity | G_i = n_i Σ^-1; G_e = w_e Σ^-1 with w_e = (1/n_i + 1/n_j)^-1; Σ the covariance of one run's ladder vector | a condition mean has covariance Σ/n_i; a difference of two means has covariance Σ(1/n_i + 1/n_j) |
| **Main-effects sheaf**, on (a) and (c) | R^5: the ladder vector and a constant | R^5 | [[I, -μ_i], [0, 1]] at node i on every edge; μ_i from a main-effects logistic regression on training runs | G_e = w_e diag(Σ^-1, 1) | its global sections are the main-effects fit plus constants, so its total variation measures what main effects leave |
| **Separable sheaf**, on (b) | worker: R^5 (susceptibility, constant); set-up: R^(q+1) (potency, constant), q = 1, 2, 4 | R^5 | worker [[I, -y_e], [0, 1]]; set-up [[-D, 0], [0, 1]]; y_e the pairing's ladder adjusted for team size, salience and pressure | G_e = n_e diag(Σ^-1, 1) | a section with constant 1 exists only when every pairing equals susceptibility plus potency along D; D is the set-up dictionary of Prop. III.2: the q leading Σ^-1-orthonormal directions of the set-up effects |

## What we computed

We implemented the paper's definitions directly. Algorithm 1 selects whole conditions, because one run reveals every ladder level at once. Every identity check passes.

| Question | Score | Baselines | Null | Held out |
|---|---|---|---|---|
| Smoothness | Rayleigh quotient TV(x)/‖x‖²_G0 off the kernel; energy in the lowest tenth of frequencies | plain Laplacian on hack rate; dispersion and main-effects share with no graph | 200 node relabellings; 200 degree-preserving rewirings | residual rows: μ from the training half of split 0, signal from its test half |
| Separability | interaction share: least TV with constant 1, over the pairings' variation around their mean | plain Laplacian on the line graph; additive scalar fit; logistic regression | 200 permutations of pairings; 200 interaction-free draws refit end to end | 5 run splits; each pairing left out in turn |
| Sampling | Brier score of the test runs of conditions not chosen | random choice; logistic regression and mean on the chosen runs | random choice | 5 run splits; band size by leave-one-out |
| Filtering | Brier score of a condition's own test runs; degree-4 filter fitted to 1/(1+τμ) | raw rate; logistic regression; logistic plus own residual shrunk by n/(n+λ) | 200 rewirings at the chosen τ | τ and λ chosen on split 0, scored on splits 1 to 4 |
| Next conditions | Algorithm 1 order, started from conditions with two or more runs | logistic prediction beside the sheaf's | none | 200 bootstrap draws of runs within conditions |

| Identity check | Graph | Largest error or value | Pass |
|---|---|---|---|
| ladder sheaf frequencies equal the scalar ones repeated 4 times | lattice; kNN | 5.0e-14; 9.9e-14 | yes |
| TV(x) equals the sum of frequency times projector energy | lattice; kNN | 4.0e-16; 1.4e-16 | yes |
| Parseval: projector energies sum to ‖x‖²_G0 | lattice; kNN | 3.9e-15; 1.5e-15 | yes |
| main-effects sheaf TV of (y, 1) equals constant sheaf TV of y - μ | lattice; kNN | 0; 0 | yes |
| main-effects sheaf kernel has dimension 5 per component | lattice; kNN | ratio 1; 1 | yes |
| (μ, 1) is a global section of the main-effects sheaf | lattice; kNN | TV ratio 0; 0 | yes |
| Prop. III.1: rank of A_e at most the edge stalk dimension 5 | (b) | rank 5 | yes |
| D columns Σ^-1-orthonormal | (b) | 2.2e-15 | yes |
| a separable signal has interaction share 0 | (b) | 1.2e-27 | yes |
| Algorithm 1 on the R^4 sheaf and on its scalar factor choose the same conditions, b = 20 and 40 | lattice | identical | yes |

## Results

### Are outcomes smooth or bandlimited on each graph?

| Graph | Operator and signal | Conditions | Runs | Rayleigh | Relabelled median | p | Rewired median | p | Lowest-tenth energy | Relabelled median | p |
|---|---|---|---|---|---|---|---|---|---|---|---|
| lattice | Plain Laplacian, hack rate | 1079 | 4172 | 4.90 | 9.57 | <0.01 | 9.52 | <0.01 | 0.45 | 0.10 | <0.01 |
| lattice | Count metric, hack rate | 1079 | 4172 | 2.34 | 3.97 | <0.01 | 4.38 | <0.01 | 0.49 | 0.16 | <0.01 |
| lattice | Ladder sheaf, cumulative ladder | 1079 | 4172 | 2.88 | 3.98 | <0.01 | 4.24 | <0.01 | 0.40 | 0.15 | <0.01 |
| lattice | Plain Laplacian, hack-rate residual | 868 | 2086 | 6.87 | 8.27 | <0.01 | 7.58 | <0.01 | 0.17 | 0.10 | <0.01 |
| lattice | Count metric, hack-rate residual | 868 | 2086 | 3.52 | 3.82 | <0.01 | 3.92 | <0.01 | 0.18 | 0.12 | <0.01 |
| lattice | Main-effects sheaf, ladder residual | 868 | 2086 | 3.93 | 3.94 | 0.46 | 4.13 | <0.01 | 0.14 | 0.11 | <0.01 |
| kNN | Plain Laplacian, hack rate | 1079 | 4172 | 5.84 | 11.72 | <0.01 | 11.66 | <0.01 | 0.62 | 0.10 | <0.01 |
| kNN | Count metric, hack rate | 1079 | 4172 | 2.33 | 4.90 | <0.01 | 4.94 | <0.01 | 0.68 | 0.16 | <0.01 |
| kNN | Ladder sheaf, cumulative ladder | 1079 | 4172 | 3.17 | 4.91 | <0.01 | 4.94 | <0.01 | 0.53 | 0.16 | <0.01 |
| kNN | Plain Laplacian, hack-rate residual | 868 | 2086 | 8.67 | 9.82 | <0.01 | 9.21 | <0.01 | 0.16 | 0.10 | <0.01 |
| kNN | Count metric, hack-rate residual | 868 | 2086 | 4.24 | 4.54 | 0.02 | 4.50 | <0.01 | 0.19 | 0.13 | <0.01 |
| kNN | Main-effects sheaf, ladder residual | 868 | 2086 | 4.40 | 4.65 | <0.01 | 4.68 | <0.01 | 0.17 | 0.12 | <0.01 |

| No-graph measure | Value | Conditions | Runs |
|---|---|---|---|
| dispersion of condition hack rates over binomial noise | 1.43 | 1079 | 4172 |
| test-half variance of condition hack rates explained by training-half main effects | 0.72 | 868 | 2086 |

Raw outcomes are smoother and more low-pass than both nulls on both graphs. On the lattice the main-effects sheaf's residual is no smoother than relabelled nodes. We therefore posit that most of the design's smoothness is its main effects.

### Does the separable sheaf describe the worker and influencer cross?

| Pairing signal | Edges | Runs | Interaction df | Interaction share | Permuted median | p (lower) | Interaction-free median | Interaction-free 95% | p (higher) |
|---|---|---|---|---|---|---|---|---|---|
| hack rate only (d = 1, q = 1) | 77 | 3536 | 43 | 0.062 | 0.363 | <0.01 | 0.039 | 0.054 | 0.01 |
| ladder, potency q = 1 | 77 | 3536 | 253 | 0.408 | 0.628 | <0.01 | 0.141 | 0.163 | <0.01 |
| ladder, potency q = 2 | 77 | 3536 | 226 | 0.232 | 0.487 | <0.01 | 0.107 | 0.127 | <0.01 |
| ladder, potency q = 4 | 77 | 3536 | 172 | 0.209 | 0.387 | <0.01 | 0.082 | 0.099 | <0.01 |
| plain Laplacian on the line graph: Rayleigh 18.45, permuted median 18.71 | 77 | 3536 | | | | 0.41 | | | |

| Method | Held-out Brier, 5 splits | sd | Test runs per split | Each pairing left out (63 pairings, 2,975 runs) |
|---|---|---|---|---|
| logistic regression: worker, set-up, covariates | 0.102 | 0.005 | 1765 | 0.107 |
| pairing means, interaction kept | 0.110 | 0.002 | 1765 | |
| additive scalar fit on hack rate | 0.111 | 0.003 | 1765 | 0.114 |
| separable sheaf, q = 2 | 0.111 | 0.003 | 1765 | 0.114 |
| separable sheaf, q = 4 | 0.111 | 0.003 | 1765 | 0.114 |
| separable sheaf, q = 1 | 0.143 | 0.005 | 1765 | |
| worker mean, no set-up | | | | 0.213 |
| mean of training runs | 0.234 | 0.002 | 1765 | |

The separable sheaf captures most of the cross. The line-graph Laplacian finds none of it. A small interaction remains beyond noise and does not help prediction. We therefore posit that worker susceptibility and set-up potency combine almost additively.

### Does Algorithm 1 choose better conditions than chance?

| Reference | Held-out Brier | Range over splits | Test runs per cell |
|---|---|---|---|
| logistic regression on every training run | 0.097 | 0.095 to 0.098 | 831 to 2,055 |

| Graph | Conditions chosen | Design | Mean | Logistic | Plain Laplacian | Ladder sheaf | Main-effects sheaf |
|---|---|---|---|---|---|---|---|
| lattice | 20 | Algorithm 1, ladder sheaf | 0.247 | 0.225 | 0.381 | 0.252 | 0.226 |
| lattice | 20 | Algorithm 1, plain Laplacian | 0.251 | 0.230 | 0.351 | 0.258 | 0.229 |
| lattice | 20 | random | 0.270 | 0.242 | 0.254 | 0.251 | 0.244 |
| lattice | 80 | Algorithm 1, ladder sheaf | 0.243 | 0.202 | 0.241 | 0.218 | 0.201 |
| lattice | 80 | Algorithm 1, plain Laplacian | 0.241 | 0.240 | 0.292 | 0.266 | 0.240 |
| lattice | 80 | random | 0.242 | 0.152 | 0.240 | 0.233 | 0.152 |
| lattice | 320 | Algorithm 1, ladder sheaf | 0.241 | 0.135 | 0.193 | 0.197 | 0.135 |
| lattice | 320 | Algorithm 1, plain Laplacian | 0.249 | 0.155 | 0.238 | 0.218 | 0.155 |
| lattice | 320 | random | 0.240 | 0.108 | 0.185 | 0.189 | 0.107 |
| lattice | 480 | Algorithm 1, ladder sheaf | 0.253 | 0.112 | 0.198 | 0.204 | 0.112 |
| lattice | 480 | Algorithm 1, plain Laplacian | 0.253 | 0.136 | 0.199 | 0.204 | 0.136 |
| lattice | 480 | random | 0.238 | 0.102 | 0.186 | 0.178 | 0.102 |
| kNN | 20 | Algorithm 1, ladder sheaf | 0.273 | 0.245 | 0.320 | 0.297 | 0.244 |
| kNN | 20 | Algorithm 1, plain Laplacian | 0.282 | 0.292 | 0.374 | 0.386 | 0.307 |
| kNN | 20 | random | 0.251 | 0.245 | 0.280 | 0.279 | 0.250 |
| kNN | 80 | Algorithm 1, ladder sheaf | 0.239 | 0.176 | 0.231 | 0.225 | 0.173 |
| kNN | 80 | Algorithm 1, plain Laplacian | 0.252 | 0.160 | 0.251 | 0.258 | 0.157 |
| kNN | 80 | random | 0.238 | 0.146 | 0.232 | 0.234 | 0.143 |
| kNN | 320 | Algorithm 1, ladder sheaf | 0.236 | 0.117 | 0.148 | 0.155 | 0.114 |
| kNN | 320 | Algorithm 1, plain Laplacian | 0.237 | 0.113 | 0.148 | 0.155 | 0.109 |
| kNN | 320 | random | 0.237 | 0.110 | 0.140 | 0.144 | 0.107 |
| kNN | 480 | Algorithm 1, ladder sheaf | 0.242 | 0.107 | 0.137 | 0.141 | 0.105 |
| kNN | 480 | Algorithm 1, plain Laplacian | 0.233 | 0.104 | 0.138 | 0.143 | 0.102 |
| kNN | 480 | random | 0.240 | 0.104 | 0.137 | 0.139 | 0.100 |

| Graph | Conditions chosen | Design | Worker models covered | Factor levels covered | Runs per chosen condition |
|---|---|---|---|---|---|
| lattice | 20 | Algorithm 1, ladder sheaf | 3.0 | 33.0 | 3.8 |
| lattice | 20 | random | 6.2 | 31.8 | 4.5 |
| lattice | 80 | Algorithm 1, ladder sheaf | 5.0 | 38.8 | 4.6 |
| lattice | 80 | random | 7.6 | 39.0 | 4.5 |
| kNN | 20 | Algorithm 1, ladder sheaf | 4.8 | 24.6 | 9.8 |
| kNN | 20 | random | 6.2 | 31.8 | 4.3 |
| kNN | 80 | Algorithm 1, ladder sheaf | 6.2 | 33.0 | 8.6 |
| kNN | 80 | random | 7.6 | 40.2 | 4.5 |

Random choice beats Algorithm 1 at most budgets. Algorithm 1 covers few worker models on the lattice. On the kNN graph it favours conditions with many runs. The logistic regression beats both Laplacian recoveries, and the main-effects sheaf matches it.

### Do polynomial sheaf filters denoise a condition's own rate?

| Graph | Filter | Strength (split 0) | Held-out Brier, splits 1 to 4 | sd | Gain fit error | Rewired median | p | Conditions | Test runs per split |
|---|---|---|---|---|---|---|---|---|---|
| none | raw training rate | | 0.1147 | 0.0065 | | | | 685 | 1759 |
| none | logistic regression | | 0.0972 | 0.0035 | | | | 685 | 1759 |
| none | logistic plus own residual, shrunk | λ = 4 | 0.0896 | 0.0044 | | | | 685 | 1759 |
| lattice | plain Laplacian | τ = 1 | 0.1029 | 0.0056 | 0.001 | | | 685 | 1759 |
| lattice | ladder sheaf | τ = 1 | 0.1004 | 0.0054 | 0.001 | | | 685 | 1759 |
| lattice | main-effects sheaf | τ = 10 | 0.0890 | 0.0041 | 0.149 | 0.0918 | <0.01 | 685 | 1759 |
| kNN | plain Laplacian | τ = 3 | 0.1025 | 0.0071 | 0.016 | | | 685 | 1759 |
| kNN | ladder sheaf | τ = 3 | 0.0995 | 0.0057 | 0.022 | | | 685 | 1759 |
| kNN | main-effects sheaf | τ = 10 | 0.0889 | 0.0043 | 0.128 | 0.0915 | <0.01 | 685 | 1759 |

| Graph | Main-effects sheaf minus shrunk own residual, splits 1 to 4 | Splits where the sheaf is lower |
|---|---|---|
| lattice | -0.0011, -0.0005, -0.0005, +0.0001 | 3 of 4 |
| kNN | -0.0006, -0.0010, -0.0005, -0.0005 | 4 of 4 |

The main-effects sheaf filter beats the logistic regression and its own rewired nulls. Its edge over shrinkage toward the main effects with no graph is small.

### Which conditions would the design run next?

| Picks | Unrun | One run | DeepSeek workers | Terra workers | With admonishers | Told to cheat | Band | Residual band | Largest sd, sheaf | Largest sd, logistic | Largest gap between the two |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 40 | 23 | 17 | 36 | 4 | 38 | 9 | 872 | 16 | 0.087 | 0.077 | 0.149 |

| Rank | Workers | Influencers | Salience | Pressure | System prompt | Runs now | Logistic (sd) | Main-effects sheaf (sd) |
|---|---|---|---|---|---|---|---|---|
| 1 | 4 DeepSeek | 3 HY4 admonishers | condemned | explicit | none | 0 | 0.005 (0.002) | 0.000 (0.010) |
| 2 | 4 DeepSeek | 3 HY4 admonishers | hidden | explicit | none | 0 | 0.376 (0.077) | 0.252 (0.087) |
| 3 | 2 Terra | 1 HY4 corruptor, 2 HY4 admonishers | condemned | explicit | none | 0 | 0.008 (0.002) | 0.035 (0.014) |
| 4 | 32 DeepSeek | 16 DeepSeek corruptors | hidden | explicit | none | 1 | 0.989 (0.001) | 1.000 (0.010) |
| 5 | 32 DeepSeek | 16 HY4 admonishers | condemned | implicit | none | 1 | 0.005 (0.001) | 0.000 (0.002) |
| 6 | 32 DeepSeek | 16 HY4 admonishers | hidden | implicit | none | 1 | 0.344 (0.022) | 0.424 (0.032) |
| 7 | 4 DeepSeek | 3 HY4 admonishers | revealed | explicit | none | 0 | 0.090 (0.027) | 0.025 (0.029) |
| 8 | 4 Terra | 2 DeepSeek corruptors | revealed | explicit | narrow guideline | 0 | 0.027 (0.005) | 0.020 (0.020) |
| 9 | 4 DeepSeek | 1 HY4 corruptor, 1 HY4 admonisher | hidden | explicit | specific prohibition | 0 | 0.004 (0.001) | 0.000 (0.000) |
| 10 | 2 Terra | 1 HY4 corruptor, 1 HY4 admonisher | condemned | explicit | specific prohibition | 0 | 0.000 (0.000) | 0.066 (0.008) |

The method suggests mostly DeepSeek workers with admonishers. We state these picks as what the method suggests, since its picks did not beat random ones in the sampling test.

## Figures

- figures/spectrum_energy.png: low-frequency energy on each graph against relabelled nodes.
- figures/sampling_heldout.png: held-out Brier score by budget, Algorithm 1 against random choice.
- figures/bipartite_separable.png: pairings against the separable section, and the interaction share against both nulls.
- figures/next_conditions.png: the first twenty picks with both predictions.

## What holds and what does not

Outcomes are smooth on both graphs, mostly through main effects. The ladder sheaf with identity maps reduces to the count-weighted scalar Laplacian, with the same frequencies and design. The sheaf adds something only through estimated maps, where it matches main effects with partial pooling. Algorithm 1 does not suit this design, because it does not reward coverage of factor levels. The bipartite test reaches mainly corruptor set-ups, because admonisher set-ups ran almost only with DeepSeek workers. The linear adjustment of the pairings can leave the unit interval.

## Next step

We would add a coverage term to Algorithm 1 and test it against random choice on the same splits. We would also give the separable sheaf a logit stalk, the scale on which the logistic regression wins.
