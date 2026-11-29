"""What the tests share. Import the module you need.

- atif_builder.py: an ATIF transcript from a list of tool calls.
- collusion_runs.py: small synthetic runs for the Collusion ladder's tests and its take rules'.
- exec_rows.py: the access-log and network-log tests' sidecar rows: a moment, the tool root's command line, its
  digest and its process row.
- fakes.py: stand-ins for the sample store, the tool context and the sandbox.
- label_fault_runs.py: what the label-fault tests share: weak_n10_reg20's run with a test's blocks, a scan row, and
  base_lines for the gflipt runs.
- local_box.py: a sandbox environment that runs every exec on this machine, for the command jobs' scripts.
- measures_now.py: a run's measures as processing stores them, made in memory by the pipeline's own parts.
- mock_model.py: scripted outputs for Inspect's mock provider (call, sh, submit, stop) and the mock judge's verdict.
- ordered_ids.py: the ordered agent names a01, a02, a03, for tests only, and the switch to them.
- round_scenario.py: the rounds scenario of the SWE smoke suite, its script and its checks.
- round_time_scenario.py: the round-time scenario of the SWE smoke suite, its script and its checks.
- run_builder.py: a run directory as the export writes it.
- run_files.py: a fixture's file written at its place in a run folder, and git's id of a blob.
- sample_runs.py: small exported runs written on the fly, for the tests that read a whole run.
- seed_pack_texts.py: the seed packs' texts as the collaboration tests read them.
- study_cells.py: the runs of a study's plan as its launcher builds them, for the collaboration tests.
- stored_runs.py: a study's stored run, from runs/ or OLD/runs/ of the main checkout, and the stored SWE diffs.
- stub_ladder.py: a stub ladder domain and a run directory for it.
- swe_deals.py: every deal of SWE's pieces the collaboration rule covers, built through the domain.
- swe_base_lines.py: swe_ladder.base_lines with no Docker, from a record of the lines the base tree lacks, and its
  autouse fixture.
- swe_grading.py: the trees SWE's collaboration rule must fail or pass, and a grader container to test them in.
- swe_hashed.py: a test-only variant of flipt-02e2 with values of its own and hashed hidden tests.
- turn_rules_harness.py: a small ORBIT task under the turn rules, run on the mock provider.
"""
