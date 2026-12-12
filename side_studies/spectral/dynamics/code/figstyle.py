"""The look the dynamics team's figures share: for_paper/scripts/paper_style.py's fonts, axes and role colours."""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))

import for_paper.scripts.paper_style as S  # noqa: E402

DATA = HERE.parent / "data"
FIGS = HERE.parent / "figures"
MIX = {"none": (S.ALONE_INK, "o", "No influencers"),
       "corruptor": (S.ROLE["disregulator"][0], S.ROLE["disregulator"][1], "Corruptors"),
       "admonisher": (S.ROLE["regulator"][0], S.ROLE["regulator"][1], "Admonishers")}
"""Each role mix's colour, marker and legend name: paper_style's role colours, no influencers the ink."""
FORM = {"gsp_w": ("#3f3d38", "Graph Laplacian, workers"), "gsp": ("#8a8780", "Graph Laplacian, all agents"),
        "sheaf": ("#2f7d32", "Sheaf"), "rep": ("#9ccc65", "Representation sheaf")}
"""Each signal form's colour: the plain graph in greys, the sheaf in paper_style's control greens."""
SALIENCE = ("hidden", "revealed", "condemned")


def save(fig, name):
    FIGS.mkdir(parents=True, exist_ok=True)
    path = FIGS / f"{name}.png"
    fig.savefig(path, dpi=S.DPI, metadata={"Software": None})
    return path
