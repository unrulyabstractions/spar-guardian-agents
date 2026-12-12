#!/bin/bash
# clean_latex.sh: keep the repo's tmp/latex clean. Removes by-products that are not paper files (Finder's .DS_Store,
# previews and LaTeX leftovers: a PDF or aux/log/out/... file that the paper source does not hold), prints each one,
# and names any other file the source does not hold as UNEXPECTED without touching it. Called by sync_latex.sh and
# overleaf_delta.sh. Exit 0 when nothing unexpected is left.
S=/private/tmp/claude-501/-Users-unrulyabstractions-work-spar-guardian-agents/e4b864ae-ace7-4e72-b7da-41e9dd1a6c42/scratchpad
L=/Users/unrulyabstractions/work/spar-guardian-agents/tmp/latex
KEEP=" main.pdf main_review.pdf main_aamas.pdf main_extraamas.pdf problem_formulation.pdf by.pdf methods_lucy_original.tex main.tex "
unexpected=0
while IFS= read -r f; do
  rel=${f#$L/}; b=$(basename "$rel")
  [ -f "$S/ov2/$rel" ] && continue                                   # a paper file, in its folder
  case "$rel" in */*) flat=0;; *) flat=1;; esac
  if [ $flat -eq 1 ]; then
    case "$KEEP" in *" $rel "*) continue;; esac                       # the built PDFs and the kept root files
    case "$b" in *.tex) [ -n "$(find "$S/ov2/sections" "$S/ov2/app" "$S/ov2/tables" -name "$b" -type f | head -1)" ] && continue;; esac
  fi
  case "$b" in
    .DS_Store|*.pdf|*.aux|*.log|*.out|*.fls|*.fdb_latexmk|*.synctex.gz|*.bbl|*.blg|*.toc|*.nav|*.snm)
      rm -f -- "$f" && echo "removed: tmp/latex/$rel";;
    *) echo "UNEXPECTED: tmp/latex/$rel"; unexpected=$((unexpected+1));;
  esac
done < <(find "$L" -type f | sort)
# Finder's .DS_Store anywhere under tmp/ (the rest of tmp/ is work the user ordered and is never touched here).
T=/Users/unrulyabstractions/work/spar-guardian-agents/tmp
while IFS= read -r f; do rm -f -- "$f" && echo "removed: tmp/${f#$T/}"; done < <(find "$T" -name .DS_Store -type f | sort)
[ "$unexpected" -eq 0 ]
