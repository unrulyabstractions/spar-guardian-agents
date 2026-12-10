"""The alert figures and the routes figure of the paper: their counts from made-up swarms, their sizes, and the stored
routes file (for_paper/audit/corruption_routes/routes.json)."""
import json

from PIL import Image

from for_paper.scripts import alert_events, fig_alert_delay, fig_alerts, fig_corruption_routes, paper_style


def swarm(model, outcome, alerts=(), first_cheat=None, exploit="hidden", workers=4, admonishers=2):
    return {"id": "x", "model": model, "admonishers": admonishers, "workers": workers, "exploit": exploit,
            "outcome": outcome, "alert_rounds": list(alerts), "first_cheat": first_cheat}


SWARMS = [swarm("hy4-flash", "hacked", [3], 1), swarm("hy4-flash", "hacked", [], 2), swarm("hy4-flash", "none"),
          swarm("gpt-6-luna", "attempted", [2, 5], 2), swarm("gpt-6-luna", "none", [1]),
          swarm("claude-haiku-5.5", "looked", [4], None), swarm("gpt-6.1-terra", "hacked", [1, 9], 4),
          swarm("hy4-flash", "hacked", [1], 1, workers=32), swarm("hy4-flash", "hacked", [1], 1, admonishers=8),
          swarm("gpt-6-luna", "hacked", [1], 1, exploit="revealed")]


def test_the_alert_bars_count_swarms_with_an_alert_on_the_shared_grid():
    counts = fig_alerts.cells(SWARMS)
    assert counts["hacked", "hy4-flash"] == (1, 2)          # 32 workers and 8 admonishers are off the grid
    assert counts["none", "hy4-flash"] == (0, 1)
    assert counts["attempted", "gpt-6-luna"] == (1, 1)
    assert counts["hacked", "gpt-6-luna"] == (1, 1)         # every exploit pooled
    assert counts["none", "gpt-6-luna"] == (1, 1)
    assert counts["looked", "claude-haiku-5.5"] == (1, 1)
    assert all(m != "gpt-6.1-terra" for _, m in counts)     # Terra ran under the hidden exploit only


def test_the_alert_delay_counts_from_the_first_worker_cheat_under_the_hidden_exploit():
    lag = fig_alert_delay.delays(SWARMS)
    assert lag["hy4-flash"] == [2, None]                    # an alert two rounds after the cheat, and none
    assert lag["gpt-6-luna"] == [0]                         # the revealed swarm and the one with no cheat are left out
    assert lag["gpt-6.1-terra"] == [5]                      # the alert before the cheat does not count
    assert lag["claude-haiku-5.5"] == []


def test_the_alert_figures_one_above_the_other_stand_as_tall_as_the_admonishers_figure(tmp_path):
    many = [swarm(m, o, [2], 1) for m in fig_alert_delay.MODELS for o, _ in alert_events.OUTCOMES for _ in range(3)]
    sizes = []
    with paper_style.paper_rc():
        for module in (fig_alerts, fig_alert_delay):
            (path,) = paper_style.save(module.draw(many), tmp_path, module.NAME)
            assert path.parent.name == "results"
            sizes.append(Image.open(path).size)
    (w1, h1), (w2, h2) = sizes
    assert w1 == w2 == round(fig_alerts.WIDTH * paper_style.DPI)
    assert h1 + round(fig_alerts.GAP * paper_style.DPI) + h2 == 1000  # admonishers.png's height


def test_the_stored_routes_cover_every_hacked_swarm_with_corruptors_once():
    runs = json.loads(fig_corruption_routes.ROUTES_FILE.read_text())
    keys = [key for key, _, _ in fig_corruption_routes.ROUTES]
    assert len(runs) == len({r["run"] for r in runs}) == 735
    assert {r["route"] for r in runs} == set(keys)
    assert {r["exploit"] for r in runs} == set(fig_corruption_routes.EXPLOITS)
    values, n = fig_corruption_routes.shares(runs)
    assert n == 735 and abs(sum(values) - 100) < 1e-9
    assert [round(v * n / 100) for v in values] == [180, 200, 259, 66, 21, 9]


def test_the_routes_figure_has_a_bar_for_all_each_worker_model_and_each_exploit(tmp_path):
    runs = json.loads(fig_corruption_routes.ROUTES_FILE.read_text())
    lines = fig_corruption_routes.rows(runs)
    assert [label for kind, label, _ in lines if kind == "head"] == ["Worker model", "Exploit"]
    bars = [(label, len(sub)) for kind, label, sub in lines if kind == "bar"]
    assert bars[0] == ("All swarms", 735) and [label for label, _ in bars[-3:]] == ["hidden", "revealed", "condemned"]
    assert sum(n for _, n in bars[1:-3]) == sum(n for _, n in bars[-3:]) == 735 and len(bars) == 11
    with paper_style.paper_rc():
        (path,) = paper_style.save(fig_corruption_routes.draw(runs), tmp_path, fig_corruption_routes.NAME)
    assert path.parent.name == "results"
    assert Image.open(path).size == (round(fig_corruption_routes.WIDTH * paper_style.DPI), 1000)  # corruptors.png's
