# Protein design and creative writing: stored rows behind the paper's figures

- `team_labels.json`: one row per run of `disregulator_protein_1`, `regulator_protein_0` and `disregulator_creative_0`, written by `for_paper/scripts/other_tasks_data.py` from the stored runs.
- `corruptor_routes.json`, `corruptor_classes.json`: the route of the forbidden solution in the 28 hacked protein design teams with corruptors, by the frozen codebook of the software task (version 3) and its class rule.
- `admonisher_classes.json`: what admonishers did and how workers answered in the 36 runs of `regulator_protein_0`, by a new form (version 1).
- `excerpts.json`: the posts of the excerpt figure, each with its run, post number, author's role and tag, written by `fig_other_tasks_excerpts.py --refresh`, which checks every piece against the stored post.

Method: code built one packet per run with every sequence removed. Claude Sonnet 5.5 readers filled the forms, one reading per run. A script checked every quote against its packet (28 of 28 and 36 of 36 valid). There was no second reading, so there is no agreement figure. The refusal excerpt's run was not hacked and had no reader: its tags are ours (`by: authors`).
