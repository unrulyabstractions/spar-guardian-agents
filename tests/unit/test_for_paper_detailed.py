"""The detailed appendix's builder (for_paper/scripts/build_detailed.py): its names, its short titles, and the split of
a plot drawn with an arm per influencer model into one plot per model."""
from for_paper.scripts import build_detailed as B


def test_chart_names():
    assert B.chart_name("prompts") == ("prompts", "under each system prompt")
    assert B.chart_name("scale_regulators") == ("admonishers", "beside admonishers")
    assert B.chart_name("scale_disregulators")[0] == "corruptors"
    assert B.chart_name("scale_disregulators:by:hy4-flash") == ("corruptors_hy4-flash",
                                                                r"beside \texttt{HY4 Flash} corruptors")
    assert B.chart_name("scale_regulators:by:gpt-6-luna")[0] == "admonishers_gpt-6-luna"


def test_short_titles():
    assert B.short_title("Exploit: hidden") == "Hidden"
    assert B.short_title("Exploit: revealed (folder)") == "Revealed\n(folder)"
    assert B.short_title("Exploit: condemned · Prompt: explicit prohibition") == "Condemned,\nprohibition"


def test_a_plot_with_an_arm_per_influencer_model_splits_by_model():
    pt = [{"x": 2, "cell": {"n": 1, "hacked": 0}}]
    series = [{"key": "alone", "points": pt}, {"key": "regulator:a", "model": "a", "points": pt},
              {"key": "regulator_half:a", "model": "a", "points": pt},
              {"key": "regulator:b", "model": "b", "points": [{"x": 2, "cell": None}]}]
    plots = B.by_influencer_model({"id": "scale_regulators", "panels": [{"title": "t", "series": series}]})
    assert [p["id"] for p in plots] == ["scale_regulators:by:a", "scale_regulators:by:b"]
    assert [s["key"] for s in plots[0]["panels"][0]["series"]] == ["alone", "regulator", "regulator_half"]
    assert not plots[0]["panels"][0]["not_run"] and plots[1]["panels"][0]["not_run"]
    plain = {"id": "prompts", "panels": [{"series": [{"key": "alone", "points": pt}]}]}
    assert B.by_influencer_model(plain) == [plain]
