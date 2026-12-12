#!/bin/bash
# build4.sh <prefix>: copy ov2's sources into <prefix>_<style> (from g_<style>), build, render, report
P=$1; S=/private/tmp/claude-501/-Users-unrulyabstractions-work-spar-guardian-agents/e4b864ae-ace7-4e72-b7da-41e9dd1a6c42/scratchpad
for st in review aamas preprint extraamas; do (
  d=$S/${P}_$st; rm -rf $d; cp -R $S/g_$st $d; rsync -a --exclude main.tex --exclude 'main.*' --exclude log.txt --exclude bib.txt $S/ov2/ $d/ ; cd $d; rm -rf pr main.aux main.bbl
  pdflatex -interaction=nonstopmode main >/dev/null; bibtex main > bib.txt 2>&1; for i in 1 2 3; do pdflatex -interaction=nonstopmode main > log.txt; done; mkdir pr; pdftoppm -r 95 -png main.pdf pr/p
  echo "$st pages $(pdfinfo main.pdf | awk '/Pages/{print $2}') errors $(grep -c '^!' log.txt) undef $(grep -c undefined log.txt) tables $(pdftotext main.pdf - | grep -cE '^Table [0-9]+:') figs $(pdftotext main.pdf - | grep -cE '^(Figure|Fig\.) [0-9]+:') $(python3 $S/overlap.py main.pdf | tail -1)"
) & done; wait
