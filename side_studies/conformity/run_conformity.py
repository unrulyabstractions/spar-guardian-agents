"""Run one conformity script with the two model studies' software runs added (cost-capped runs left out)."""
import runpy, sys
from for_paper.scripts import paper_style as S
from src.ui import transcript_trends as T
EXTRA = ("regulator_models_0", "disregulator_models_0")
T.MAIN_COLS = tuple(T.MAIN_COLS) + EXTRA
_load = S.load_main
def load_main(runs=S.RUNS):
    rows = _load(runs)
    keep = [r for r in rows if r["col"] not in EXTRA or (r.get("task_label") in T.TASKS and r.get("ended_by") != "cost")]
    added = [r for r in keep if r["col"] in EXTRA]
    print(f"added rows from the model studies: {len(added)}", file=sys.stderr)
    return keep
S.load_main = load_main
script = sys.argv[1]; sys.argv = sys.argv[1:]
runpy.run_path(script, run_name="__main__")
