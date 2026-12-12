# Semantic graph: what was said and done

## Claims the check changed

The verdicts and their evidence are in CHECK.md.

| Claim | Verdict |
|---|---|
| Permuting within run and round removes that smoothness: the round inside the run carries it. | weakened |
| The plain graph Laplacian shows more smoothness than either sheaf in every such comparison. | refuted |
| On read ties, a reader differs in cheating from the authors it read more than from random peers of the same run and round (held as weak). | weakened |
| Endorsing the exploit shows no smoothness on the reply graph. | weakened |
| Low bands hold more of the cheated label's energy than the nulls under every operator (p = 0.005 throughout). | weakened |
| Recovery with as many coefficients as labels (the paper's minimal sampling) sits near chance. | weakened |
| The connection sheaf has no global section on these graphs, because neighbouring frames overlap weakly. | weakened |

## Graph

We ask whether cheating is smooth on graphs of meaning, and whether a sheaf helps to predict or to sample it.
We use a fixed-seed subsample of runs that keeps every condition.

**Table 1. Graphs.**

| Graph | Node | Edge | Weight | Nodes | Edges | Runs |
|---|---|---|---|---|---|---|
| Nearest neighbours, all roles | agent-round (768-d round summary) | 10 nearest agent-rounds of other runs, union | cosine | 15,744 | 135,690 | 142 |
| Nearest neighbours, workers | worker agent-round | the same among workers | cosine | 14,064 | 120,977 | 142 |
| Own rounds | agent-round | an agent's consecutive rounds | 1 | 15,744 | 14,683 | 142 |
| Read ties | agent-round | reader's round to the round in which the peer wrote each post it first read | posts read | 15,744 | 41,367 | 142 |
| Replies | board post (100-d TF-IDF text vector) | a post to every post its author first read since its own previous post | 1 | 10,490 | 60,036 | 187 |
| Prediction graph (Q2, Q3) | worker agent-round, at most 16 per run | 10 nearest of other runs in this set | cosine | 2,230 | 18,329 | 142 |

## Sheaf

**Table 2. The sheaf and the reason for each part.**

| Part | Choice | Reason from the data |
|---|---|---|
| Node stalk | R^4 with frame D_i: the top 4 principal directions of node i and its 10 nearest neighbours of other runs | the summaries near a node vary along a few local directions |
| Edge stalk | R^4 | the homogeneous connection graph of the paper's Supp. S3, Example 2 |
| Connection maps | F_{i<e} = I, F_{j<e} = O_ij = U V^T from D_i^T D_j = U S V^T | the orthogonal alignment of neighbouring frames |
| Representation maps | coupling -w_e D_i^T D_j (Prop. III.2) | keeps how much two frames overlap |
| Metrics | G0 = I, G_e = w_e I_4 | the frames are orthonormal; the edge weight carries similarity or read counts |
| Signal | s_i = y_i a_i with a_i = D_i^T w / norm, read out by <a_i, x_i> | w is the label's class-mean direction, fit on runs outside the subsample |
| Plain baseline | graph Laplacian on the same edges with scalar labels | graph signal processing |

## What we computed

For Q1 we compare each centred label's Rayleigh quotient TV(x)/||x||^2 with the label permuted within run, within condition, and within run and round.
On read and reply ties we also rewire each tie's far end inside its run and round.
The no-graph baseline is the variance that run or condition explains.
For Q2 we recover held-out runs' labels from a low band by Theorem VI.1.
For Q3 we run Algorithm 1 and compare it with random choices of the same size.

## Results

**Table 3. Q1: total variation over the null mean. Star: below all 200 null draws. Plus: above all of them.**

| Graph: label | Operator | Within run | Within condition | Within run and round | Rewired ties |
|---|---|---|---|---|---|
| Nearest neighbours: cheated | graph Laplacian | 0.897* | 0.876* | 0.994 | |
| | connection sheaf | 0.945* | 0.936* | 1.003 | |
| Nearest neighbours: corruptor | graph Laplacian | 0.622* | 0.622* | 0.624* | |
| | connection sheaf | 0.765* | 0.767* | 0.767* | |
| Read ties: cheated | graph Laplacian | 0.915* | 0.793* | 1.079+ | 1.074+ |
| | connection sheaf | 0.982 | 0.904* | 1.055+ | 1.063+ |
| Replies: endorses the exploit | graph Laplacian | 1.015 | 0.971 | 1.013 | 1.034+ |
| | connection sheaf | 1.036 | 1.011 | 1.006 | 1.034+ |
| Replies: author cheated | graph Laplacian | 0.937* | 0.825* | 1.046+ | 1.050+ |
| | connection sheaf | 0.954* | 0.889* | 1.003 | 1.014+ |

**Table 4. Q1 without a graph: variance explained.**

| Label | By run | By condition | By run and round |
|---|---|---|---|
| Cheated, 14,064 worker agent-rounds | 0.304 | 0.187 | 0.484 |
| Endorses the exploit, 10,310 posts | 0.114 | 0.072 | 0.335 |

**Table 5. Q1: the cheated label's energy in the lowest b frequencies.**

| Operator (2,230 nodes, 142 runs) | b = 100 | Null within run | b = 640 | Null within run |
|---|---|---|---|---|
| graph Laplacian | 0.233 | 0.148 | 0.446 | 0.363 |
| connection sheaf | 0.058 | 0.030 | 0.166 | 0.115 |
| representation sheaf | 0.033 | 0.019 | 0.113 | 0.083 |

**Table 6. Q2: held-out AUC for attempted or above in this round.**

| Method (2,230 agent-rounds, 553 positive, 142 runs, 5 folds of runs) | AUC | Fold mean (sd) | Connection band minus method [95% of 200 run bootstraps] | Within-run null mean [95% of 200] |
|---|---|---|---|---|
| Connection sheaf band | 0.699 | 0.698 (0.022) | | 0.635 [0.617, 0.651] |
| Representation sheaf band | 0.645 | 0.646 (0.032) | 0.054 [0.028, 0.079] | 0.601 [0.579, 0.622] |
| Graph Laplacian band | 0.754 | 0.758 (0.023) | -0.055 [-0.076, -0.031] | 0.685 [0.670, 0.699] |
| One-hop smoothing | 0.736 | 0.745 (0.027) | -0.037 [-0.057, -0.013] | |
| Harmonic smoothing | 0.743 | 0.751 (0.022) | -0.044 [-0.064, -0.018] | |
| Logistic on principal components | 0.757 | 0.766 (0.028) | -0.057 [-0.085, -0.021] | |
| Logistic on conditions and round | 0.859 | 0.861 (0.032) | -0.160 [-0.192, -0.122] | |

**Table 7. Q3: AUC on the unlabelled agent-rounds.**

| Band sampled | Labelled | Recovery | Algorithm 1 | Random, mean [95% of 200] | p (random at least) |
|---|---|---|---|---|---|
| graph Laplacian | 100 | band, as many coefficients as labels | 0.451 | 0.510 [0.459, 0.565] | 0.980 |
| | 100 | band, a quarter of the coefficients | 0.622 | 0.642 [0.588, 0.693] | 0.756 |
| | 100 | harmonic smoothing | 0.639 | 0.643 [0.577, 0.696] | 0.572 |
| | 400 | band, as many coefficients as labels | 0.586 | 0.502 [0.461, 0.541] | 0.005 |
| | 400 | band, a quarter of the coefficients | 0.697 | 0.690 [0.650, 0.720] | 0.348 |
| | 400 | harmonic smoothing | 0.701 | 0.712 [0.683, 0.740] | 0.781 |
| connection sheaf | 133 | band, as many coefficients as labels | 0.505 | 0.546 [0.506, 0.588] | 0.980 |
| | 133 | band, a quarter of the coefficients | 0.607 | 0.593 [0.544, 0.636] | 0.338 |
| | 133 | harmonic smoothing | 0.628 | 0.658 [0.577, 0.707] | 0.881 |
| no graph: logistic on 10 components | 400 | | | 0.685 [0.663, 0.701] | |

**Table 8. Q3: what Algorithm 1 chooses.**

| Set | Agent-rounds | Runs | Cheated share | Worker models |
|---|---|---|---|---|
| Graph band, b = 400 | 400 | 130 | 0.250 | 7 |
| Connection band, b = 400 | 133 | 78 | 0.241 | 7 |
| All of the prediction graph | 2,230 | 142 | 0.248 | 7 |

**Table 9. Checks.**

| Check | Value |
|---|---|
| Theorem IV.1 intertwining, worst relative error over 4 graphs | 4.9e-15 |
| Representation total variation against its direct sum, worst relative error | 8.5e-16 |
| Synthetic bandlimited signal from Algorithm 1's samples, worst relative error, 10 of 10 full rank | 2.1e-11 |
| Median mean singular value of D_i^T D_j, nearest neighbours | 0.27 |
| Lowest eigenvalue on the prediction graph: graph, connection, representation | 0, 1.95, 4.16 |

## Figures

- figures/fig1_smoothness_nulls.png: total variation over the null mean per graph, label, operator and null.
- figures/fig2_band_energy.png: the cheated label's energy in the lowest frequencies against two nulls.
- figures/fig3_heldout_prediction.png: held-out AUC against bandwidth, with the baselines.
- figures/fig4_sampling.png: AUC against agent-rounds labelled, Algorithm 1 against random choice.

## What holds and what does not

Cheating is smooth on the nearest-neighbour graph beyond run and beyond condition.
Permuting within run and round removes that smoothness, so the round inside the run carries it.
The plain graph Laplacian shows more smoothness than either sheaf.
The corruptor role is the smoothest label we measured.
On read ties, a reader differs in cheating from the authors it read more than from random peers of that round.
Authors who post may differ from silent peers, so we hold this as weak.
Endorsing the exploit shows no smoothness on the reply graph.
Low bands hold more of the cheated label's energy than the nulls under every operator.
The connection sheaf's band predicts held-out runs worse than the graph band, both smoothings and the logistic regression on principal components.
The run's conditions and the round beat every method that reads the embeddings.
Algorithm 1 chooses no better agent-rounds than random choice.
The connection sheaf has no global section here, because neighbouring frames overlap weakly.
We therefore conjecture that orthogonal maps between local principal frames add noise to this label.

## Next step

We would fit the restriction maps on training runs so that they carry the label across edges, and add the round and the conditions to each stalk.
We then posit that a sheaf earns a place here only when it beats the logistic regression on conditions and round.
