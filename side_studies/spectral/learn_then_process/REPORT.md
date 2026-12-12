# Learn a sheaf, then sample with it

## Pipeline

We learn a sheaf with Paper 2 (arXiv 2612.02783) and sample held-out states with Paper 1 (arXiv 2608.01318).
The learning is non-convex, and our states need not be bandlimited.
Paper 2 alternates OMP codes, least-squares taps, and Procrustes-projected map steps.
We start its eq. (21) from each edge's cross-covariance block under both signs and from random maps, and continue the best training fit.
Paper 1's Algorithm 1 picks the watched coordinates, and least squares on a band rebuilds the state.
We therefore posit that a learned sheaf helps only where held-out energy sits in its band.

Simplifications. We drop the tight-frame constraints, fix the sparsity, start the taps at monomials, use identity metric tensors, and relax the edge selectors, then refit the top edges.
Our local search tries signed permutations, refits codes and taps per candidate, and stops after a rejection.

## Toy gate

The gate passes on all five seeds (Table 1).
One random start stays far from the true maps, so the template's lesson does not reproduce.
The covariance start closes most of the gap, and the local search closes the rest on two seeds.

**Table 1.** Toy gate: 20 coordinates, 800 training signals, band of 5 modes, test noise at 11 dB. NMSE over all coordinates. Random maps: map error is the median of 5 draws.

| Laplacian | map error | NMSE, 5 samples | NMSE, 8 samples | NMSE denoised | NMSE noisy |
|---|---|---|---|---|---|
| True sheaf | 0 | 3e-31 | 9e-31 | 0.020 | 0.080 |
| Learned sheaf | 0.020 | 5.9e-4 | 4.5e-4 | 0.020 | 0.080 |
| Learned, one random start | 1.58 | 3.44 | 1.21 | 0.869 | 0.080 |
| Learned, 1 map step per round | 1.51 | 1.51 | 1.33 | 0.840 | 0.080 |
| Correct edges, random maps (20 draws) | 1.32 | 2.12 | 0.95 | 0.731 | 0.080 |
| Coordinates line up (plain graph) | 1.38 | 0.94 | 0.84 | 0.702 | 0.080 |
| Learned sheaf, seed 1 | 0.026 | 9.8e-4 | 5.2e-4 | 0.020 | 0.079 |
| Learned sheaf, seed 2 | 0.064 | 6.0e-3 | 4.7e-3 | 0.022 | 0.080 |
| Learned sheaf, seed 3 | 0.023 | 1.7e-3 | 5.6e-4 | 0.021 | 0.080 |
| Learned sheaf, seed 4 | 0.022 | 2.2e-3 | 2.2e-3 | 0.021 | 0.078 |

## Graph and sheaf on our data

We use three four-worker team shapes of the software task (Table 2).
One signal is one round: each agent carries principal components of its round summary, and each worker also its **ladder level**.
We compare the complete graph, the **read graph** (the most-read pairs in training) and Paper 2's selected edges.
There is no true sheaf for real data.

**Table 2.** Data and fits. Every fit uses training runs; the split is by run. Nodes: influencers first, then workers by first post. Each sheaf learns from a fixed subsample of training signals. Runs whose influencer left no round summary are dropped.

| shape | runs train / test | runs dropped | signals train / test | coordinates | learning signals per coordinate | training fit NMSE (complete / read / selected edges) |
|---|---|---|---|---|---|---|
| 4 workers, 1 corruptor | 198 / 86 | 100 | 2231 / 937 | 14 | 107 | 0.112 / 0.191 / 0.164 |
| 4 workers, 2 admonishers | 78 / 33 | 17 | 1479 / 511 | 16 | 92 | 0.156 / 0.172 / 0.163 |
| 4 workers alone | 223 / 100 | 0 | 2930 / 1562 | 12 | 125 | 0.092 / 0.100 / 0.095 |

## Results (tables)

Paper 1's band, as wide as the watched set, blows up on our states, so we also tune its size on training runs.

**Table 3.** Held-out NMSE on unwatched coordinates, 4 / 8 watched. Tuned: band size chosen by training error. Denoised: 0 dB noise projected on the 8-watched band. Band energy: held-out share in the band. The training mean and the noisy input score 1.00.

(rows unchanged from the explorer's Table 3)

**Table 4.** Balanced accuracy of cheated (attempted or hacked) for unwatched workers, 8 watched, tuned band. An unwatched worker's ladder level is not watched; its own summary may be. Random isometries: the first of 20 draws. The null shuffles worker nodes per held-out run, 200 draws. Held-out runs hidden / revealed / condemned: 16 / 31 / 39, 15 / 10 / 8, 36 / 27 / 37.

(rows unchanged; admonishers, learned, complete, condemned reads "one class only")

**Table 5.** (unchanged)

**Table 6.** Learned sheaf, tuned band, held-out NMSE differences with 95% run-level bootstrap intervals (1000 draws). Negative favours the learned sheaf. Random edge sets: three draws of the read graph's size.

| shape | watched | read graph minus ridge, same watched | read graph minus plain graph | read graph NMSE | random edge sets NMSE |
|---|---|---|---|---|---|
| corruptor | 4 | +0.24 [+0.19, +0.28] | -0.08 [-0.11, -0.06] | 0.86 | 0.79 / 0.72 / 0.71 |
| corruptor | 8 | +0.18 [+0.16, +0.20] | +0.07 [+0.01, +0.12] | 0.69 | 0.62 / 0.66 / 0.67 |
| admonishers | 4 | +0.11 [+0.07, +0.15] | -0.34 [-0.44, -0.25] | 0.81 | 0.74 / 1.03 / 0.67 |
| admonishers | 8 | +0.08 [+0.04, +0.13] | -0.17 [-0.25, -0.11] | 0.66 | 0.58 / 1.04 / 0.63 |
| alone | 4 | +0.25 [+0.22, +0.30] | +0.10 [+0.01, +0.17] | 0.87 | 1.01 / 0.96 / 1.01 |
| alone | 8 | +0.09 [+0.06, +0.12] | -0.02 [-0.08, +0.05] | 0.59 | 1.03 / 0.63 / 1.00 |

**Table 7.** Cheated, 8 watched, tuned band. Balanced accuracy per unwatched worker of a ridge on the same watched coordinates, with and without that worker's own summary. Hidden minus condemned: the sheaf's balanced accuracy, with a 95% run-level bootstrap interval.

| shape | Laplacian, edges | ridge, same watched | ridge without own summary | hidden minus condemned |
|---|---|---|---|---|
| corruptor | learned, complete | 0.73 / 0.83 | 0.72 / 0.82 | +0.01 [-0.07, +0.08] |
| corruptor | learned, read graph | 0.76 / 0.75 | 0.76 / 0.74 | +0.09 [-0.08, +0.22] |
| corruptor | plain graph, complete | 0.80 / 0.74 | 0.80 / 0.74 | +0.11 [-0.06, +0.25] |
| admonishers | learned, complete | 0.74 | 0.74 | undefined, no condemned cheater |
| admonishers | learned, read graph | 0.69 / 0.74 / 0.69 | 0.69 / 0.71 / 0.69 | +0.12 [-0.07, +0.36] |
| admonishers | plain graph, complete | 0.75 / 0.82 | 0.75 / 0.83 | +0.24 [+0.17, +0.32], a third of draws undefined |
| alone | learned, complete | 0.86 / 0.88 | 0.86 / 0.87 | -0.00 [-0.02, +0.01] |
| alone | learned, read graph | 0.79 / 0.88 | 0.80 / 0.88 | +0.11 [-0.05, +0.30] |
| alone | plain graph, complete | 0.84 / 0.88 | 0.83 / 0.88 | +0.19 [+0.01, +0.39] |

## Figures

- `figures/toy_gate.png`: toy recovery error; map error by round.
- `figures/data_reconstruction.png`: held-out error by watched coordinates.
- `figures/data_sampling.png`: Algorithm 1's picks on the complete graph.
- `figures/data_ladder.png`: cheating recovery by exploit salience.

## What holds and what does not

No learned sheaf rebuilds held-out states better than a ridge from the same watched coordinates.
For cheating it at most matches that ridge.
On the complete graph with a corruptor or alone, the learned low band holds almost no held-out energy, and the sheaf does no better than random isometries.
The read graph lifts the learned sheaf close to the plain graph.
With a corruptor, random edge sets of that size do as well.
The learned sheaf beats the plain graph with admonishers, and with a corruptor from few watched coordinates.
With a tuned band, shuffling worker nodes changes nothing.
With a one-mode band, the test is empty.
Teammates carry the cheating signal, since a ridge blind to the worker's own summary does as well.
Cheating recovery falls from hidden to condemned in most rows, within intervals that mostly include zero.

## Caveats

The admonisher shape has few held-out runs.
Two principal components keep a small share of each summary's variance.
Each sheaf is learned once, and its local search never moved a map.
Our covariance start may push useful energy out of the low band.

## Next step

We would constrain the taps to low-pass, so that Paper 2 fits the band Paper 1 needs.
