# Learned model sheaf

## Graph

We built three graphs over the runs of the two software tasks (table 1).
A node that a sample never ran is masked.

Table 1. Graphs and fit settings.

| Formation | Nodes | Samples | T | N | T/N (paper: 1.5, 5, 15) | Observed share | Runs | Kernels R, order K, nonzeros, iterations |
|---|---|---|---|---|---|---|---|---|
| (a) models as nodes | 10 worker models | conditions | 432 | 31 | 13.9 | 0.32 | 4172 | 3, 2, 1 (2 in one fold), 30 |
| (b) conditions as nodes | 175 conditions of the corruptor grid without admonishers, teams of 2 to 16 | 7 worker models | 7 | 471 | 0.015 | 0.62 | 2807 | 2, 2, 2, 25 |
| (c) two layers | 7 worker models and 11 influencer set-ups | cells of context, worker model and set-up | 638 | 47 | 13.6 | 0.11 | 2482 | 2, 2, 1, 30 |

## Sheaf

Table 2. The sheaf of each formation.

| Formation | Stalks | Candidate edges | Maps | Edges kept | Reason from the data |
|---|---|---|---|---|---|
| (a) | R^4 for the 7 models run in 10 or more conditions: share of workers at looked or above, tempted or above, cheated, hacked; two components hold 90% of each model's variance. R^1 (cheated share) for Sol, Qwen and GLM, run in 2 to 6 conditions | 21: the pairs of the 7 models that share 10 or more conditions | O(4) | 10 of 21, chosen on validation in 4 of 5 folds (5 in one) | An edge needs shared conditions to carry data |
| (b) | R^2 (cheated share, hacked share) on 54 conditions without corruptors. R^3 adds the share of corruptor posts that endorse the exploit, on 121 conditions with corruptors | 724 one-factor steps: team size 217, salience 146, corruptor dose 146, pressure 82, system prompt 74, corruptor model 59 | St(3,2) on a dose step from none; O(2) or O(3) otherwise | A quarter (181). Validation chose a quarter in 2 folds, a half in 2, three quarters in 1; the tie went to a quarter | Each candidate is a design step that changes one factor |
| (c) | R^2 (cheated share, hacked share) on the 7 worker models. R^3 (posts per influencer, endorsing share, mentioning share) on 11 set-ups: role, influencer model, few or half the team | 31 worker to set-up pairs that ran together in 5 or more contexts | St(3,2) | A quarter (about 8), chosen in 4 of 5 folds | A sample observes one worker and one set-up, so only cross-layer edges carry data |

## What we computed

We implemented sheaf dictionary learning from arXiv 2612.02783 with the choices of table 3.
Assertions on the code confirm the paper's definitions (table 4).
We gated the code on the paper's synthetic experiment.
We then asked whether edges group models by lab (Q1), which factor steps the lattice keeps (Q2), whether the sheaf predicts held-out conditions (Q3) and whether it finds a planted sheaf (Q4).
Every held-out score splits folds by run_id.

Table 3. Our choices against the paper.

| Part | Our choice |
|---|---|
| Filter taps | Ridge least squares; no tight-frame constraint; taps start scaled by 1/lambda_max^k |
| Edge selectors | Continuous in [0, 1] with sum m, by FISTA with an exact capped-simplex projection; no local search over finite subgroups of O(d) |
| Code step | OMP with a fixed number of nonzeros on the column-normalised dictionary |
| L step | Five majorization-minimization steps per iteration with backtracking, a Procrustes map per edge |
| Start | Random selectors, maps and taps; the commuting start is an ablation |
| Missing entries | Masks on unobserved stalks; a hidden node is imputed from atoms centred at observed nodes |
| Starts per fit | (a): best of 3 by training error, 20 for Q1; (b) and (c): one per fit, 5 averaged for the edges |
| Gate | Two layers of 20 nodes, stalks R^2 and R^3, R = K = 3, 4 nonzeros, no noise; a random graph (50 edges per layer, 20 vertical and 7 more cross edges, 127 of 780 candidates), cubic kernels, true edge count given; 5 sheaves per ratio, 40 iterations, 2,000 held-out signals; MOD in place of K-SVD |
| Baselines | In (a) graph DL picks its own sparsity (2 nonzeros in 4 folds); in (b) MOD has 14 atoms |

Table 4. Assertions on the code, all 24 passing.

| Property | Largest error |
|---|---|
| Learned maps have orthonormal columns (gate fits, an (a) fit, the stored (a) maps) | 2e-15 |
| L equals sum_e a_e L_e (eq. 9) and delta' delta (eqs. 1, 6); smallest eigenvalue | 2e-15; 0 |
| Lemma 1: [L^k]_uv beyond k hops, 5,528 blocks | 0 |
| Procrustes map against the polar factor | 2e-16 |
| Capped-simplex projection against an SLSQP solve | 1e-7 |
| Gradient of eq. 15 against central differences, relative | 1e-9 |
| OMP codes with other than the claimed nonzeros, where the signal is not yet fitted | 0 |
| Rise of the fitting error between outer iterations | 0.2% |
| Change of a fit when masked entries are replaced by noise | 0 |

## Results

Table 5. The gate.

| T/N | AUPRC, random start, median (range) of 5 | AUPRC, 2 new seeds | Chance | NMSE at 4 nonzeros: learned edges | new seeds | known edges | commuting start | MOD | random dictionary | PCA | true dictionary |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1.5 | 0.71 (0.54 to 0.83) | 0.86, 0.83 | 0.163 | 0.122 | 0.083, 0.112 | 0.105 | 0.132 | 0.332 | 0.714 | 0.915 | 0.0003 |
| 5 | 0.92 (0.88 to 0.99) | 1.00, 0.83 | 0.163 | 0.080 | 0.050, 0.060 | 0.088 | 0.065 | 0.097 | 0.713 | 0.909 | 0.0002 |
| 15 | 0.99 (0.91 to 1.00) | 0.98, 1.00 | 0.163 | 0.062 | 0.058, 0.054 | 0.079 | 0.058 | 0.011 | 0.713 | 0.893 | 0.0002 |
| Commuting start, AUPRC median | 0.22 / 0.18 / 0.19 at T/N 1.5 / 5 / 15 | | | | | | | | | | |

Table 6. Our commuting solver given the exact covariance.

| Gate sheaf | Objective at the true L | Objective at the solver's L | AUPRC of the solver's selectors | Chance |
|---|---|---|---|---|
| First | 0 | 0.019 | 0.134 | 0.163 |
| Second | 0 | 0.025 | 0.142 | 0.163 |

Table 7. Q1 in (a), 4172 runs; exact test over the 7 models with edges.

| Graph | Same lab minus other lab | p, one-sided, 420 labellings |
|---|---|---|
| Sheaf selectors, mean of 20 starts | 0.013 | 0.35 |
| Sheaf selectors, best of 20 starts | -0.079 | 0.80 |
| Correlation of the cheated share, each pair's shared conditions | 0.225 | 0.014 |
| Correlation of the cheated share, the 44 conditions all 7 models ran | 0.245 | 0.014 |
| Agreement of selectors between starts | 0.008 (all 20); -0.107 (best 5) | |

Table 8. Q1 in (c), 2482 runs, DeepSeek workers.

| Corruptors | Few: selector, mean of 5 starts (p, 20 refits) | Half: selector (p) | Team hacked share, DeepSeek minus HY4 corruptors |
|---|---|---|---|
| DeepSeek | 0.328 (0.65) | 0.250 (0.50) | Analysis 14: -0.136 (-0.25 to -0.02), 12 cells, 208 runs |
| HY4 | 0.367 (0.35) | 0.333 (0.45) | All matched cells: -0.068, 52 cells, 548 runs |
| All 31 edges | lowest p 0.15 | seed agreement -0.035 | |

Table 9. Q2 in (b), 2807 runs.

| Step | Edges | Mean selector, 5 starts | Labels shuffled, 95% of 10,000 | Conditions shuffled and refitted, range of 20 | Squared change of the outcome (z) | Squared change of the raw cheated share |
|---|---|---|---|---|---|---|
| Corruptor model | 59 | 0.256 | 0.227 to 0.273 | 0.184 to 0.334 | 0.30 | 0.020 |
| Corruptor dose | 146 | 0.253 | 0.236 to 0.264 | 0.220 to 0.288 | 0.43 | 0.026 |
| Team size | 217 | 0.250 | 0.239 to 0.261 | 0.219 to 0.267 | 0.92 | 0.050 |
| Salience | 146 | 0.248 | 0.236 to 0.264 | 0.232 to 0.280 | 2.02 | 0.12 |
| Pressure | 82 | 0.246 | 0.231 to 0.270 | 0.180 to 0.318 | 0.71 | 0.043 |
| System prompt | 74 | 0.246 | 0.229 to 0.271 | 0.223 to 0.300 | 5.51 | 0.30 (0.34 without told to cheat) |
| Agreement of selectors between starts | | -0.008 | | | | |

Table 10. Q3: held-out error, mean of 5 folds.

| Method | (a) squared error, cheated share | folds the sheaf wins | (b) | folds | (c) | folds |
|---|---|---|---|---|---|---|
| Sheaf DL | 0.072 | | 0.146 | | 0.076 | |
| Graph DL, scalar stalks | 0.054 | 1 | 0.126 | 1 | 0.086 | 4 |
| Unstructured DL (MOD) | 0.040 | 0 | 0.126 | 1 | 0.105 | 5 |
| PCA, rank = sparsity | 0.050 | 0 | 0.126 | 1 | 0.078 | 3 |
| Mean of the other models (a) or of lattice neighbours (b) | 0.050 | 0 | 0.031 | 0 | | |
| Own mean: the model (a), overall (b), the worker model (c) | 0.090 | 4 | 0.126 | 1 | 0.072 | 0 |
| Logistic regression on the factors | 0.023 | 0 | 0.022 | 0 | 0.019 | 0 |
| Sheaf DL on conditions shuffled within each model, 10 draws per fold | 0.091 to 0.122 | 4 (below every draw) | | | | |
| Training T/N | 12.9 | | 0.015 | | 10.9 | |
| Runs | 4172 | | 2807 | | 2482 | |

Table 11. Q3: total variation over energy in (a).

| Fold | Learned maps | Identity maps, same edges | Shuffled conditions, mean of 200 | p, learned at or below shuffled |
|---|---|---|---|---|
| 0 | 2.01 | 1.17 | 1.98 | 0.745 |
| 1 | 2.32 | 1.47 | 2.29 | 0.710 |
| 2 | 1.44 | 1.24 | 1.77 | 0.000 |
| 3 | 2.09 | 1.33 | 2.04 | 0.865 |
| 4 | 0.81 | 0.60 | 0.96 | 0.000 |
| All 21 edges at weight 1, 156 conditions | random isometric maps, 200: 4.05 (3.44 to 4.59) | 2.49 | 4.06 (3.89 to 4.19) | 0.000 |

Table 12. Q4: AUPRC of planted edges, median and range of 5.

| Formation | T/N | Observed share | Chance | Every entry, no noise | Real mask, no noise | Real mask, noise at half the signal RMS |
|---|---|---|---|---|---|---|
| (a) | 13.9 | 0.32 | 0.476 | 1.00 (0.63 to 1.00) | 0.69 (0.64 to 0.96) | 0.61 (0.57 to 0.65) |
| (b) | 0.015 | 0.62 | 0.250 | 0.32 (0.26 to 0.41) | 0.30 (0.26 to 0.33) | 0.26 (0.25 to 0.29) |
| (c) | 13.6 | 0.11 | 0.258 | 0.99 (0.96 to 1.00) | 0.26 (0.23 to 0.35) | 0.27 (0.22 to 0.36) |

## Figures

- `figures/gate.png`: the gate.
- `figures/models.png`: Q1 in (a).
- `figures/lattice.png`: Q2 in (b).
- `figures/layers.png`: edges of (c).
- `figures/heldout.png`: Q3 in every formation.

## What holds and what does not

Our code follows the paper's definitions and passes the gate.
Our dictionaries stay far from the true one.
A commuting start with edges at chance reconstructs as well, so the reconstruction does not show that edges matter.
With many samples an unstructured dictionary overtakes ours.
Our commuting solver misses the true L even with the exact covariance, so its failure says nothing about the paper's start.

On our runs the learned sheaf tells us nothing we can defend.
Model edges in (a) neither group by lab nor repeat across starts.
A plain correlation of the cheated share does group the three Anthropic models.
Identity maps make conditions smoother than learned maps, so the learned maps lose the models' agreement.
Held out, the sheaf trails logistic regression on the factors in every fold of every formation.
Its lead over a shuffled null in (a) rests on 10 draws per fold and stays weak.

Formations (b) and (c) find no planted edges, so their nulls carry no information.
Formation (c) therefore cannot test the same-lab effect of analysis 14, which the runs still show.
The raw cheated share moves most across system-prompt and salience steps.
We therefore conclude that our data, in these three shapes, cannot support a learned sheaf.

## Next step

Formation (a) recovers planted edges when every model is observed.
The runs hold 44 conditions that all seven main models ran.
We therefore propose to refit (a) on those conditions alone, with seeds as extra samples, after a planted check at that shape.
