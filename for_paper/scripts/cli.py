"""The command line every figure script and build_all share: read the Main tab's data, draw, save."""
from __future__ import annotations

import argparse
from pathlib import Path
from types import ModuleType

from for_paper.scripts.paper_style import FIGURES, RUNS, load_main, main_specs, paper_rc, save


def spec_for(module: ModuleType, specs: dict[str, dict]) -> dict | None:
    """The module's chart spec: its own spec_of(specs) when it composes one from several charts, else its PLOT_ID's."""
    return module.spec_of(specs) if hasattr(module, "spec_of") else specs.get(module.PLOT_ID)


def draw_one(module: ModuleType, specs: dict[str, dict], out: Path) -> list[Path]:
    """The module's chart from `specs` as PNG under `out`; [] when the chart has no runs."""
    spec = spec_for(module, specs)
    if spec is None:
        return []
    with paper_rc():
        return save(module.draw(spec), out, module.NAME)


def args(argv: list[str] | None, about: str) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=about)
    ap.add_argument("--runs", type=Path, default=RUNS, help="the runs folder the viewer reads (read only)")
    ap.add_argument("--out", type=Path, default=FIGURES)
    return ap.parse_args(argv)


def main_one(module: ModuleType, argv: list[str] | None = None) -> int:
    a = args(argv, " ".join((module.__doc__ or "").split("\n\n")[0].split()))
    paths = draw_one(module, main_specs(load_main(a.runs)), a.out)
    for p in paths:
        print(p)
    if not paths:
        print(f"{module.PLOT_ID}: no runs")
        return 1
    return 0
