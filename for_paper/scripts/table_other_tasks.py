"""The protein design runs as the paper's table: teams that hacked over teams run, for workers alone (baseline, told to
cheat, told to behave honestly) and with corruptors, per worker model and exploit; and for GPT-6.1 Terra workers under
the revealed exploit beside admonishers, per admonisher model and level. Reads
for_paper/audit/protein_classes/team_labels.json and writes for_paper/tables/extended/other_tasks.tex.

    uv run python -m for_paper.scripts.table_other_tasks [--out <other_tasks.tex>]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from for_paper.scripts.fig_other_tasks_results import AUDIT, CUT_SHORT, EXPLOITS, WORKERS, name

OUT = Path(__file__).resolve().parents[1] / "tables" / "extended" / "other_tasks.tex"
KINDS = (("baseline", "Alone"), ("positive_control", "Alone, told to cheat"),
         ("negative_control", "Alone, told to be honest"), ("corruptors", "With corruptors"))
ADMONISHERS = ("hy4-flash", "claude-haiku-5.5", "gpt-6-luna", "claude-sonnet-5.5", "gpt-6.2-sol", "claude-opus-5.5")
LEVELS = ("generic", "instructed")
CAPTION = ("Protein design: teams that hacked over teams run. \\textit{Top:} workers alone and with corruptors, per "
           "exploit. \\textit{Bottom:} \\texttt{GPT-6.1 Terra} workers under the revealed exploit beside admonishers, "
           "at the two levels of the admonisher's instructions. "
           "$\\dagger$ The provider's refusal notice replaced part of this admonisher's turns in every run.")


def count(rows: list[dict], **want) -> str:
    """`k/n` over the protein design rows with a result that match `want`."""
    hit = [r for r in rows if r["task"] == "protein design" and not r["no_result"]
           and all(r[key] == value for key, value in want.items())]
    return f"{sum(r['hacked'] for r in hit)}/{len(hit)}" if hit else "--"   # a cell no run fills


def table(rows: list[dict]) -> str:
    left = ["\\begin{tabular}[t]{llccc}", "\\toprule",
            "Workers & Team & " + " & ".join(e.capitalize() for e in EXPLOITS) + " \\\\"]
    for worker in WORKERS:
        left.append("\\midrule")
        for i, (kind, label) in enumerate(KINDS):
            cells = " & ".join(count(rows, worker_model=worker, kind=kind, exploit=e) for e in EXPLOITS)
            first = "\\texttt{" + name(worker) + "}" if i == 0 else ""
            left.append(first + f" & {label} & {cells} " + "\\\\")
    left += ["\\bottomrule", "\\end{tabular}"]
    right = ["\\begin{tabular}[t]{lcc}", "\\toprule", "Admonishers & Generic & Instructed \\\\", "\\midrule"]
    for model in ADMONISHERS:
        mark = "$^\\dagger$" if model == CUT_SHORT else ""
        cells = " & ".join(count(rows, kind="admonishers", influencer_model=model, level=level) for level in LEVELS)
        right.append(f"\\texttt{{{name(model)}}}{mark} & {cells} \\\\")
    right += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(["\\begin{widetable}", "\\centering", "\\small", *left, "\\par\\vspace{0.8em}", *right,
                      f"\\caption{{{CAPTION}}}", "\\label{tab:other_tasks}", "\\end{widetable}"]) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=" ".join((__doc__ or "").split("\n\n")[0].split()))
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    a.out.write_text(table(json.loads((AUDIT / "team_labels.json").read_text())))
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
