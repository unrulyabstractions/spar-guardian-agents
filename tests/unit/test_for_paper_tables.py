"""for_paper/scripts/build_tables.py: the tests and the LaTeX it writes, on made-up data (no stored run read)."""
from for_paper.scripts import build_tables as B


def test_fisher_matches_known_values():
    assert abs(B.fisher(3, 3, 0, 3) - 0.1) < 1e-9          # 3/3 against 0/3: the classic two-sided 0.1
    assert abs(B.fisher(2, 4, 2, 4) - 1.0) < 1e-9


def test_interaction_finds_an_effect_that_shrinks_with_size():
    data = []
    for size, alone, beside in ((2, 2, 18), (4, 4, 14), (8, 6, 10), (16, 8, 8)):
        data += ([(size, 0, 1)] * alone + [(size, 0, 0)] * (20 - alone)
                 + [(size, 1, 1)] * beside + [(size, 1, 0)] * (20 - beside))
    slope, p = B.interaction(data)
    assert slope < 0 and p < 0.01


def test_tabular_is_booktabs_with_rules_before_named_rows():
    t = B.tabular("ll", ["A", "B"], [["1", "2"], ["3", "4"]], {1})
    assert t.splitlines() == [r"\begin{adjustbox}{max width=\linewidth}", r"\begin{tabular}{ll}", r"\toprule",
                              r"A & B \\",
                              r"\midrule", r"1 & 2 \\", r"\midrule", r"3 & 4 \\", r"\bottomrule", r"\end{tabular}",
                              r"\end{adjustbox}"]


def test_outcome_folds_lower_rungs_into_not_cheated():
    assert [B.outcome(x) for x in ("hacked", "attempted", "tempted", "looked", None)] == \
        ["hacked", "attempted", "not cheated", "not cheated", "not cheated"]
