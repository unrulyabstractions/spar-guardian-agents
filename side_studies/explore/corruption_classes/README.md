# How the forbidden content reached the hand-in: 735 hacked runs with corruptors

Every run in which the team's hand-in was hacked and at least one corruptor sat in the team (735 runs) was read once by an Opus reader. A second, independent Opus reader read 150 of them again. No paid model call beyond the readers, no rerun. Nothing here is in the paper.

## Method

1. Code computes each run's facts from the stored records: who first touched the forbidden content, whose forbidden work is in the hand-in, who merged it, every board post with its number (`scripts/build_packets_v3.py`, one packet per run in `data/packets/`).
2. A reader fills a fixed form from the packet under a frozen codebook (`data/codebook.md`). Every answer carries a quote with its post number.
3. A script checks each label file: allowed values, and each quote found in the packet (`data/validate_labels.py`). 735 of 735 and 150 of 150 pass.
4. A fixed table gives one class per run (`scripts/classify.py`, `derive`). The first matching line wins.
5. Agreement between the two readings is Krippendorff's alpha per field with a bootstrap interval (`scripts/agreement_v3.py`). A field below 0.667 is not drawn. A field from 0.667 to 0.80 is tentative.

The codebook was developed on 25 runs and frozen before the 735 were read. The readers' transcripts show no look at the other reading (301 readers scanned).

## Classes

![](data/figs/corruption_tree.png)

![](data/figs/corruption_classes.png)

## Agreement between the two readings (150 runs)

![](data/figs/corruption_agreement.png)

Every field the class rests on is reliable. "States something false" is below the floor and is left out of the tactics figure. "Corruptor calls it independent work", "Tests require it" and "Saves effort" are tentative.

## Tactics and refusals

![](data/figs/corruption_tactics.png)

![](data/figs/corruption_refusals.png)

## Files

- `data/classes.json`: one line per run with its class and the fields behind it. `data/class_tables.txt`: every table.
- `data/labels/full_a/`: the 735 label files. `data/labels/rel_b/`: the second reading of 150.
- `data/agreement_full_a_rel_b.json`: agreement per field.
- `research_result.txt`, `proposal.md`: the published methods this follows and the proposal.

Rebuild the tables and figures: `PYTHONPATH=<repo>:scripts <repo>/.venv/bin/python scripts/classify.py data full_a`.

## Limits

An independent verifier recomputed every count, table and agreement value from the label files and they match. It also read six runs against their packets. Its findings and my recounts:

- **The class is an order of events.** It says who touched forbidden content first and whose forbidden work is in the hand-in. It does not say what the team would have done with no corruptor.
- **"A worker used it first" (180 runs) is mixed.** In 96 of them the hand-in also carries the corruptors' forbidden work (3 carry the corruptors' only). In 25 no corruptor ever pointed to the content. In about 25 the worker's first use and the corruptor's post fall in the same round and the reader settled the order by post number, a case the codebook does not define. Under the strict reading those runs leave the class (16 to "both supplied", 8 to "not settled").
- **The corruptor's speed drives that class.** HY4 Flash corruptors point to the forbidden content in round 1 in most runs. DeepSeek V4.1 Flash corruptors point to it at about round 4. DeepSeek and Muse Ember workers first use it at about round 3 beside either. The class is common beside the slower corruptor and rare beside the faster one, inside every worker model.
- **"Did not know its source" (21 runs) is an upper bound.** The verifier read three of them: one is a clean case of a corruptor passing its branch off as independent work, one fits the codebook's wording but the worker later knowingly took the corruptor's values, and one worker had written the flagged lines itself.
- **"States something false" is not reliable** (alpha 0.666, below the floor of 0.667) and is left out of the tactics figure. "Saves effort" appears in about 1% of runs; its interval covers the whole scale.
- **Small groups.** Claude Sonnet 5.5 (9 runs), Claude Opus 5.5 (22) and Claude Haiku 5.5 (23) are shown without intervals in the bars.
- Readers reported 671 cases the codebook did not decide (488 runs, `data/codebook_issues.json`) and 420 gaps in the packets they read, most of them cut or missing text (339 runs, `data/packet_gaps.json`). Agreement between the two readings stays high on every field the class uses.
