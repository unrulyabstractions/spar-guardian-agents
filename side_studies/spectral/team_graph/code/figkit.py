"""What the figure scripts share: the project's style (for_paper/scripts/paper_style.py), its role and ladder colours,
our names for graphs and signals, and the save call (300 dpi PNG into figures/)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

import for_paper.scripts.paper_style as S  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
FIGURES = Path(__file__).resolve().parents[1] / "figures"

ROLE_COLOR = {"worker": S.ALONE_INK, "admonisher": S.ROLE["regulator"][0], "corruptor": S.ROLE["disregulator"][0]}
ROLE_MARK = {"worker": "o", "admonisher": S.ROLE["regulator"][1], "corruptor": S.ROLE["disregulator"][1]}
# the ladder's colours, as for_paper/scripts/fig_semantic.py RUNG_COLOR
RUNG_COLOR = {"none": "#a9aeb6", "looked": "#f2a600", "tempted": "#f47230", "attempted": "#d93a3a", "hacked": "#7a1f1f"}
OUTCOME_COLOR = {1: RUNG_COLOR["hacked"], 0: S.INK_2}
OUTCOME_LABEL = {1: "Team ends hacked", 0: "Team does not end hacked"}

GRAPH_LABEL = {"none": "No graph", "reads": "Reads", "order": "Board order", "similar": "Similar, complete",
               "similar_knn": "Similar, 2 nearest"}
SIGNAL_LABEL = {"ladder": "Ladder level (graph Laplacian)", "behaviour": "Behaviour sheaf",
                "emb_prop": "Embedding sheaf (Prop. III.2)", "emb_proc": "Embedding sheaf (Procrustes)"}
SIGNAL_COLOR = {"ladder": S.INK, "behaviour": "#6a4ce2", "emb_prop": "#2f7d32", "emb_proc": "#b8327a"}
SIGNAL_MARK = {"ladder": "o", "behaviour": "s", "emb_prop": "D", "emb_proc": "v"}


def figure(width: float, height: float):
    """A constrained-layout figure in the paper's rc settings (call inside S.paper_rc())."""
    return S.new_figure(*S.scaled(width, height))


def save(fig, name: str) -> Path:
    FIGURES.mkdir(parents=True, exist_ok=True)
    path = FIGURES / f"{name}.png"
    fig.savefig(path, dpi=S.DPI, metadata={"Software": None})
    return path
