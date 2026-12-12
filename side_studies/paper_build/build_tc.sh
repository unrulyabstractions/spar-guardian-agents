#!/bin/bash
# build_tc.sh <prefix> <style...>: build_4's steps for the named styles under <prefix>_<style>
P=$1; shift; S=/private/tmp/claude-501/-Users-unrulyabstractions-work-spar-guardian-agents/e4b864ae-ace7-4e72-b7da-41e9dd1a6c42/scratchpad
for st in "$@"; do (
  d=$S/${P}_$st; rm -rf $d; cp -R $S/g_$st $d; rsync -a --exclude main.tex --exclude 'main.*' --exclude log.txt --exclude bib.txt $S/ov2/ $d/ ; cd $d; rm -rf pr main.aux main.bbl
  pdflatex -interaction=nonstopmode main >/dev/null; bibtex main > bib.txt 2>&1; for i in 1 2 3; do pdflatex -interaction=nonstopmode main > log.txt; done; mkdir pr; pdftoppm -r 80 -png main.pdf pr/p
  echo "$st pages $(pdfinfo main.pdf | awk '/Pages/{print $2}') errors $(grep -c '^!' log.txt) undef $(grep -c undefined log.txt) overfull>20pt $(grep -E 'Overfull \\hbox \(([2-9][0-9]|[0-9]{3,})' log.txt | wc -l | tr -d ' ') tables $(pdftotext main.pdf - | grep -cE '^Table [0-9]+:') figs $(pdftotext main.pdf - | grep -cE '^(Figure|Fig\.) [0-9]+:') $(python3 $S/overlap.py main.pdf | tail -1)"
) & done; wait
