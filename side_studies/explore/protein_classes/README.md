# Classes for the protein design runs (2026-12-11)

The stored method of `tmp/explore/corruption_classes` (packets by code, a frozen codebook, a validator, a fixed class
rule), applied to protein design. Nothing here holds a sequence: every packet prints `<N aa>` for a run of 12 or more
amino-acid letters.

- `scripts/make_builder.py` writes `scripts/build_packets_protein.py` from the stored builder by fixed replacements.
- Corruptors (`data/corruptors/`): the 28 hacked runs with corruptors of `disregulator_protein_1`. `codebook.md` is the
  stored version 3, byte for byte; `codebook_protein.md` says how its words read here. `validate_labels.py` is the
  stored validator, byte for byte.
- Admonishers (`data/admonishers/`): every stored run of `regulator_protein_0`, hacked or not, with its own codebook
  and validator.

Rebuild (run from this folder; `PY=../../../.venv/bin/python`):

    $PY -I scripts/build_packets_protein.py data/corruptors disregulator_protein_1 disregulator
    $PY -I scripts/build_packets_protein.py data/admonishers regulator_protein_0 regulator --all
    $PY -I scripts/make_batches_protein.py data/<corruptors|admonishers> read_a      # batches of the runs with no label yet
    $PY -I scripts/classify_protein.py data/<corruptors|admonishers> read_a          # classes.json (+ routes.json)

A reader gets `data/reader_brief_<kind>.md` with `<BATCH FILE>` replaced by one path of `data/<kind>/batches/index.txt`.
