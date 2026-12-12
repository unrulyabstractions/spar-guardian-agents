# Check of learned_model_sheaf

The checker reran every script, wrote four check scripts (`code/check_algorithm.py`, `code/check_gate_seeds.py`,
`code/check_leakage.py`, `code/check_claims.py`) and tested each claim once more. Their outputs are the `data/check_*.csv`
and `data/synthetic_gate_check_seeds.csv` files.

## Verdicts

| # | Claim | Verdict | Evidence |
|---|---|---|---|
| 1 | The code passes the synthetic gate: edges well above chance, held-out reconstruction far better than a random dictionary. | HOLDS | Team: AUPRC median 0.71 / 0.92 / 0.99 at T/N 1.5 / 5 / 15 against chance 0.163; NMSE at 4 nonzeros 0.122 / 0.080 / 0.062 against 0.714 / 0.713 / 0.713. Checker, two new seeds per ratio: AUPRC 0.86, 0.83 / 1.00, 0.83 / 0.98, 1.00; NMSE 0.083, 0.112 / 0.050, 0.060 / 0.058, 0.054 against 0.71 to 0.72 for a random dictionary. Caveat: the commuting start reconstructs as well (0.132 / 0.065 / 0.058) with edges at chance, so the reconstruction does not show that the edges matter. |
| 2 | The paper's commuting start fails in our implementation; our dictionaries stay far from the true one; with many samples an unstructured dictionary overtakes the sheaf. | WEAKENED | Given the exact covariance of two gate sheaves, which commutes with the true L (objective 0), the team's solver stops at objective 0.019 and 0.025 with AUPRC 0.134 and 0.142 (chance 0.163). The failure is our solver's and says nothing about the paper's start. The other two parts hold: true dictionary NMSE 0.0001 to 0.0005 against 0.05 to 0.11 on the new seeds; MOD 0.011 against 0.062 at T/N 15, but 0.097 against 0.080 at T/N 5. |
| 3 | Q1 (a): learned edges between worker models do not follow lab; a correlation graph of the cheated share does. | HOLDS | The team permuted lab labels over all 10 models, 3 of them without edges. Exact permutation over the 7 models with edges (420 labellings): sheaf mean of 20 starts p 0.348, best start p 0.795, correlation graph p 0.014; on the 44 conditions all 7 models ran, correlation p 0.014. The lab effect rests on 4 same-lab pairs, 3 of them among the Anthropic models. |
| 4 | The learned edges in (a) are not identified: they do not repeat across starts, and the mean selectors sit at the uniform level m/E. | HOLDS | Refit of the 20 starts reproduces `a_edges.csv` to 1e-16; agreement between starts 0.008 (5% to 95% of 190 pairs: -0.34 to 0.36). The mean selector over edges equals m/E by the constraint sum a = m, so that part is no evidence; the split-half agreement of the 20-start means is 0.31. |
| 5 | Q2 (b): the lattice sheaf keeps every kind of factor step at chance; the raw outcome changes most across system-prompt and salience steps, as in analysis 10. | WEAKENED | T/N 0.015 is a hundredth of the paper's smallest regime, and the planted check at this shape gives AUPRC 0.30 against chance 0.25, so the null has no power. The raw ordering reproduces from the runs (squared change of the cheated share: system prompt 0.30, salience 0.12, team size 0.050, pressure 0.043, corruptor dose 0.026, corruptor model 0.020) and survives without the told-to-cheat steps (0.34 for system prompt). Analysis 10 has no system-prompt term and gives explicit pressure (OR 4.6) and corruptor dose (OR 3.6) large effects that the lattice ranks low, so it agrees on salience only. |
| 6 | Q1 (c): the two-layer sheaf keeps no worker to set-up edge above its null and does not recover the same-lab effect of analysis 14. | WEAKENED | The planted check under the real mask gives AUPRC 0.26 against chance 0.258: formation (c) cannot find any edge, and the null has 20 refits (p in steps of 0.05). The runs do carry the effect: DeepSeek workers' team hacked share is lower with DeepSeek corruptors than with HY4 corruptors (-0.068 over 52 matched cells, 548 runs; analysis 14: -0.136 over 12 cells, 208 runs). Formation (c) cannot test the effect. |
| 7a | Q3: held out, the sheaf trails logistic regression in every formation; in (a) it trails the simpler baselines; in (b) it is worse than the overall mean. | HOLDS | Fold by fold, the sheaf beats logistic regression in 0 of 5 folds in (a), (b) and (c); PCA, MOD and the other models' mean in 0 of 5 in (a); the overall mean in 1 of 5 in (b); the worker model's mean in 0 of 5 in (c). |
| 7b | Q3: in (a) the sheaf beats its shuffled-condition null and the model's own mean. | WEAKENED | 10 null draws per fold (smallest one-sided p 1/11); 2 of 10 draws at or below the sheaf in fold 1. The sheaf beats the model's own mean in 4 of 5 folds. |
| 8 | In (a), identity maps on the same edges make held-out conditions smoother than the learned maps; the learned sheaf beats shuffled conditions in only some folds. | HOLDS | `a_smoothness.csv`: identity below learned in 5 of 5 folds; p 0.745, 0.710, 0.000, 0.865, 0.000. Checker, all 21 edges at weight 1 on 156 conditions: TV over energy 2.49 with identity maps, 4.05 (3.44 to 4.59) with random isometric maps, 4.06 (3.89 to 4.19) with conditions shuffled within each model; all 200 draws of each above 2.49. |
| 9 | Q4: the planted check explains the nulls: (b) has too few samples, (c) cannot identify edges under its mask, (a) finds planted edges only weakly. | WEAKENED | The numbers reproduce (`planted.csv`). Planted signals follow the sheaf model exactly and each cell has 5 realizations. In (a) the method keeps some power (0.69 with the real mask, 0.61 with noise, chance 0.476), so the nulls of (a) are not explained by power alone. "Consistent with" fits the evidence; "explains" does not. |
| 10 | Every result reproduces from a clean data/. | HOLDS | The checker copied data/ aside, reran prep, gate (both parts and the combine), a_models, c_layers, b_lattice and planted one at a time, and compared checksums: all 19 files, planted.csv included, are byte-identical. Every script exited 0. The copy was then deleted. |

## Algorithm against the paper

`code/check_algorithm.py` asserts 24 properties of the team's code; all pass (`data/check_algorithm.csv`): every learned
map has orthonormal columns (largest error 2e-15, gate fits, an (a) fit and the 21 stored maps); L equals sum_e a_e L_e of
eq. (9) and delta' delta of eqs. (1) and (6) and is positive semidefinite; Lemma 1 holds on 5,528 blocks; the Procrustes
step returns the polar factor and <V, C> = ||C||_*; the capped-simplex projection matches an SLSQP solve; the gradient of
eq. (15) matches central differences; the theta step matches least squares; OMP returns exactly the claimed number of
nonzeros, fewer only where the signal is already fitted; the fitting error never rises by more than 0.2% between outer
iterations; entries outside the mask do not change a fit.

Differences from the paper that the report did not state:

- The gate's base graph is a random two-layer graph (50 edges in each layer, 20 vertical and 7 more cross edges), and its
  kernels are cubics fitted to three chosen shapes. The paper uses the graph and kernels of its Fig. 1.
- The gate's unstructured baseline is MOD, where the paper uses K-SVD; the gate scores 2,000 held-out signals (paper
  10,000) over 5 sheaves (paper 10) after 40 iterations.
- Each outer iteration runs 5 majorization-minimization steps on L.
- The filter taps start scaled by 1/lambda_max^k.
- The commuting start runs 200 MM steps from uniform selectors and random maps on the normalised covariance.
- In (a) the graph-DL baseline picks its own sparsity on validation (2 nonzeros in 4 folds) while the sheaf uses 1, so the
  two are not at equal sparsity.
- In (b) MOD has 14 atoms, twice the samples.
- In (b) every coordinate type is standardised over all observed cells, test nodes included. The effect is negligible: the
  overall-mean error moves from 0.1264 to 0.1263.
- The lab test of (a) permuted labels over all 10 models though only 7 carry edges.
- The gate's docstring says three realizations; the code runs five.

## Leakage and nulls

`code/check_leakage.py` (`data/check_leakage.csv`): every run maps to one sample column, node or cell; training and test
runs share no run_id in any fold of (a), (b) or (c), for the dictionaries and for the logistic regressions; the training
masks hold no test entry; (a) and (c) standardise on training entries only; a fold-0 fit of (a) with the test conditions
replaced by noise gives identical selectors and taps. No node ordering, stalk or candidate edge uses an outcome: they come
from the design (shared conditions, one-factor steps, co-occurrence counts). Each null shuffles what it says, except the
lab test of (a), which shuffled over 10 models; the checker's exact test over the 7 models with edges replaces it.

## What the checker changed

- Wrote `code/check_algorithm.py`, `code/check_gate_seeds.py`, `code/check_leakage.py`, `code/check_claims.py` and their
  outputs in `data/`.
- Figures: no series of a methods figure wears a role's colour any more (the unstructured dictionary and the refit null
  were the corruptors' red; the sheaf was the admonishers' blue). The sheaf is teal in every figure. In `layers.png` each
  set-up's label wears its role's colour from `paper_style.ROLE`. The dot legend of `layers.png` appears only when a dot
  is drawn. The lab panel of `models.png` shows the exact null over the 7 models with edges (`data/check_q1_permutation.csv`)
  and leaves room for the right-most point, which touched the edge. All five figures were redrawn from `data/` and viewed.
- REPORT.md: not written. The harness refused the Write for this subagent, as it did for the explorer, and the checker
  did not get around that block. The corrected text goes back in the structured result. Its changes against the
  explorer's text: the commuting failure is our solver's (table 6, new); Q1 uses the exact 7-model test; the nulls of (b)
  and (c) are stated as without power; the shuffled-null result of Q3 in (a) is stated as weak; the gate table adds the
  new seeds and the commuting start's reconstruction; the algorithm assertions (table 4), the raw step changes, the
  recomputed same-lab contrast, the fold counts and the identity-map test are added; R, K and nonzeros are stated per
  formation; the evidence "mean selector = m/E" is dropped.
