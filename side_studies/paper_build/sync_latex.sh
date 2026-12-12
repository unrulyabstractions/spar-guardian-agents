#!/bin/bash
# sync_latex.sh <prefix>: copy the paper source (scratchpad ov2) and build <prefix>'s four PDFs into the repo's
# tmp/latex: the folder copy, the flat top-level copy of every .tex, the PDFs, problem_formulation.pdf. Never main.tex.
# Then compare every copied file byte for byte and print "checked N, stale=M".
set -u
P=$1
S=/private/tmp/claude-501/-Users-unrulyabstractions-work-spar-guardian-agents/e4b864ae-ace7-4e72-b7da-41e9dd1a6c42/scratchpad
L=/Users/unrulyabstractions/work/spar-guardian-agents/tmp/latex
for st in preprint review aamas extraamas; do [ -f "$S/${P}_$st/main.pdf" ] || { echo "no build $P $st"; exit 2; }; done
for d in sections app tables figures style; do rsync -a "$S/ov2/$d/" "$L/$d/"; done
for f in defs.tex body.tex references.bib; do cp "$S/ov2/$f" "$L/$f"; done
while IFS= read -r f; do cp "$f" "$L/$(basename "$f")"; done < <(find "$S/ov2/sections" "$S/ov2/app" "$S/ov2/tables" -name '*.tex' -type f)
cp "$S/${P}_preprint/main.pdf" "$L/main.pdf"
for st in review aamas extraamas; do cp "$S/${P}_$st/main.pdf" "$L/main_$st.pdf"; done
first=$(for i in $(seq 1 8); do pdftotext -f $i -l $i "$L/main.pdf" - | grep -q "Problem Formulation" && { echo $i; break; }; done)
T=$(mktemp -d); pdfseparate -f "$first" -l "$((first+1))" "$L/main.pdf" "$T/p-%d.pdf" 2>/dev/null && pdfunite "$T/p-$first.pdf" "$T/p-$((first+1)).pdf" "$L/problem_formulation.pdf" 2>/dev/null || { echo "page extraction failed"; exit 3; }; rm -rf "$T"
echo "problem_formulation.pdf = preprint pages $first-$((first+1))"
bash "$S/clean_latex.sh" || echo "tmp/latex holds a file the source does not: see UNEXPECTED above"
checked=0; stale=0
chk() { checked=$((checked+1)); cmp -s "$1" "$2" || { stale=$((stale+1)); echo "STALE: $2"; }; }
while IFS= read -r f; do chk "$f" "$L/${f#$S/ov2/}"; done < <(find "$S/ov2/sections" "$S/ov2/app" "$S/ov2/tables" "$S/ov2/figures" "$S/ov2/style" -type f ! -name '.DS_Store')
for f in defs.tex body.tex references.bib; do chk "$S/ov2/$f" "$L/$f"; done
while IFS= read -r f; do chk "$f" "$L/$(basename "$f")"; done < <(find "$S/ov2/sections" "$S/ov2/app" "$S/ov2/tables" -name '*.tex' -type f)
chk "$S/${P}_preprint/main.pdf" "$L/main.pdf"
for st in review aamas extraamas; do chk "$S/${P}_$st/main.pdf" "$L/main_$st.pdf"; done
echo "checked $checked, stale=$stale"
[ "$stale" -eq 0 ]
