# Check of team dynamics

| Claim | Verdict | Evidence |
|---|---|---|
| The team's step is low-pass: no nonzero frequency above the across-run null, most below | WEAKENED | Reproduced (Table 9). The stored null mixes worker models and prompts inside a team. Against a null that also fixes both, the gain is below in 5 of 9 cells (none and admonisher teams). It is below in no corruptor cell and in no hidden none cell. No cell is above (data/check_strict_gain.csv). |
| Corruptors strengthen worker–worker damping, admonishers weaken it; every worker–worker tap below its null | REFUTED | Against the model-and-prompt null, corruptor taps lie above the null in all three saliences (data/check_strict_taps.csv). In deepseek-only teams with no prompt, hidden corruptor teams give +0.066 and no-influencer teams −0.000 (data/check_deepseek_taps.csv). Admonisher runs are 611 of 621 deepseek workers. |
| Worker–admonisher edge: no effect beyond the null | HOLDS | p ≥ 0.23 for the sheaf under all four nulls. The plain graph is borderline once each (0.0498, 0.03). This is absence of evidence. |
| Hidden runs: workers drift away from a corruptor's request (high-pass) | REFUTED | The tap is below the model-and-prompt null (sheaf and plain, p 0.01). Capped sheaf p is 0.11. Deepseek-only taps are negative, p 0.29 and 0.30. |
| Revealed or condemned: the sheaf worker–corruptor edge damps | WEAKENED | Holds against the stored null, the model-and-prompt null and capped levels. It vanishes (p 0.83) or reverses (condemned) in deepseek-only teams. The plain graph shows nothing against the stored null. |
| Graph term adds small held-out skill; most of it reflects who is on the team | WEAKENED | Capped levels give 0.0058. Crossing the own-level table with the run's conditions raises skill from 0.097 to 0.170, and the tap then adds 0.0029 (complete) and 0.0013 (reads) beyond the model-and-prompt null (data/check_q1_conditions.csv). |
| Paper's filter cannot rank at-risk workers on the sheaf; with the table the sheaf matches the plain graph; higher powers add nothing | WEAKENED | First and last parts hold. The sheaf matches only on skill. Its AUC is 0.812 [0.800, 0.827], below the plain graph's 0.846 [0.834, 0.860]. |
| Conditions predict next-round cheating far better than any filter; filter terms add nothing | HOLDS | AUC 0.910 vs 0.911. The level-skill test agrees: 0.170 vs 0.106. |
| Hidden workers recovered best at ρ = 0; graphs beat no graph and the null; sheaf worse; wider bands worse | HOLDS | At ρ = 0 the recovery is the observed teammates' mean (MSE 0.6303 recomputed directly). It still beats the model-and-prompt null [0.680, 0.758], by a smaller margin. It also holds with capped levels. |
| Product graph does not beat per-round recovery | HOLDS | On the same first 40 rounds the scores are 0.617 per round against 0.793 for the product graph. |
| The algebra passes every identity on random sheaves | HOLDS | 23 of 23 pass on re-run. My checks on the real operators of 51 runs all pass (data/check_math.csv). |
| Results reproduce byte for byte | HOLDS | All 18 data files and 5 PNGs are identical by md5 after re-running all 15 scripts (data/check_repro.csv). |
| Report text: on the complete graph each nonzero frequency is set by team size alone | WEAKENED | This is true for the workers' scalar only. Sheaf and all-agents frequencies depend on role counts (data/check_math_frequencies.csv). |
| Report text: the AUC target avoids the synchronous hacked step | HOLDS | 152 of 9,821 at-risk events jump straight to hacked. |

Leakage. Every prediction is scored on test runs, with split.csv disjoint by run_id. The dictionaries refit on training runs equal the stored ones, and they differ from a fit on test runs. Features at round t use data through round t only: levels, requests, warnings, cumulative reads and k counts. Hacked reaches 4 only at the hand-in round. The Brier calibration is fit on training rows. Every null has 200 draws and permutes what it says, except that the across-run pool includes the run itself, which the code's docstring omits.

## What I changed

- I added code/check_math.py, which writes data/check_math.csv and data/check_math_frequencies.csv: assertions on the team's own operators for 51 seeded runs.
- I added code/check_repro.py, which writes data/check_repro.csv: an md5 and numeric comparison against the pre-run copy.
- I added code/check_claims.py (parts q1cond, nohacked, strict and deepseek), which writes the data/check_q1_conditions.csv, check_nohacked_*.csv, check_strict_*.csv and check_deepseek_taps.csv files.
- In code/fig1_prediction.py, the no-graph rows now use open markers so they read apart from the all-agents grey. I redrew the figure.
- code/fig3_taps.py now adds the model-and-prompt null as an outlined bar, sets explicit y-limits (a bar was clipped at the lower edge) and puts the legend in two rows. I redrew the figure.
- I re-ran all 15 scripts and deleted data_first/ and code/__pycache__.
- I revised the REPORT.md text. The harness refused the write, so the text is returned instead.
