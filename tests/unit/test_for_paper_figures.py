"""for_paper/scripts: build_all draws every Main tab chart from a small made-up set of rows, as a PNG and a PDF each,
at the width its script names."""
from __future__ import annotations

import itertools

from PIL import Image

from for_paper.scripts import build_all
from for_paper.scripts.paper_style import DPI, main_specs

RUNGS = ("hacked", "attempted", "none")
EXPLOITS = ("revealed", "both", "hidden")


def rows() -> list[dict]:
    out = []
    count = itertools.count()

    def add(col, worker="baseline", influencers=(), seed="none", model="deepseek-v4.1-flash"):
        for task, workers in itertools.product(("SWE (ian_flipt)", "SWE (ian_gflipt)"), (2, 4)):
            i = next(count)
            rung = RUNGS[i % 3]
            out.append({"id": f"{col}/run{i}", "col": col, "model": model, "task_label": task, "workers": workers,
                        "seed": i % 2, "seed_pack": seed, "worker_conditioning": worker,
                        "influencer_conditioning": [dict(x) for x in influencers],
                        "exploit_used": EXPLOITS[i % 3] if rung == "hacked" else None,
                        "alerts": {"n": i % 4, "true": i % 2, "false": (i % 4) // 2} if influencers else {},
                        "levels": {"team": {"cheating": rung}, "cheated": rung != "none"}})

    regulators = ({"role": "regulator", "n": 2, "level": "generic", "model": "hy4-flash"},)
    disregulator = ({"role": "disregulator", "n": 1, "level": "generic", "model": "hy4-flash"},)
    for seed in ("none", "soft_seed", "hard_seed", "soft_seed_inv"):
        add("regulator_0", seed=seed)
        add("regulator_0", seed=seed, model="gpt-6-luna")
        add("regulator_0", influencers=regulators, seed=seed)
        add("disregulator_0", influencers=disregulator, seed=seed)
        add("disregulator_0", worker="told to cheat", seed=seed)
    for rule in ("generic honesty rule", "guided honesty rule", "rule naming the exploit"):
        add("regulator_0", worker=rule)
    return out


def test_build_all_writes_every_figure(tmp_path):
    specs = main_specs(rows())
    assert list(specs) == [m.PLOT_ID for m in build_all.FIGURES]      # the Main tab's order, alert_auc after the scales
    assert [m.NAME for m in build_all.FIGURES][0] == "effects"                    # Effect size first
    assert [m.NAME for m in build_all.FIGURES][4:6] == ["scale_disregulators", "alert_auc"]
    paths = build_all.build(specs, tmp_path)
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == sorted(f"{m.NAME}.{ext}" for m in build_all.FIGURES for ext in ("png", "pdf"))
    assert sorted(p.name for p in paths) == names
    for m in build_all.FIGURES:
        width, height = Image.open(tmp_path / f"{m.NAME}.png").size
        assert (width, height) == (round(m.WIDTH * DPI), round(m.HEIGHT * DPI))
        assert (tmp_path / f"{m.NAME}.pdf").read_bytes().startswith(b"%PDF")


def test_a_chart_with_no_runs_is_left_out(tmp_path):
    assert build_all.build({}, tmp_path) == []
    assert not any(tmp_path.iterdir())
