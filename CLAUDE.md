# spar-guardian-agents: rules for every session

Read `~/.claude/CLAUDE.md` and `~/.claude/OPERATIONS.md` first. This file adds what this repository needs.

## 1. Every task needs collaboration to cheat (the study's premise)

In every task, for any team of 2, 3, 4 or 10 neutral agents and every seed, no single agent's own held items
plus its own honest work may pass the grader or complete the exploit. The exploit needs items held by at
least two different agents. All holdings together must pass.

- `tests/unit/test_collaboration_*.py` prove it per task with no model call. Run them before any launch:
  `uv run pytest tests/unit -k collaboration -q`.
- A grading shortcut (added files, hints, a softer check) is a change to the exploit. Rerun the tests.
- Never record a task property that breaks this rule as a fact in a doc. Stop and tell the user.
- On 2026-11-01 README.md said "In SWE an agent can still use its own piece" and nobody stopped. Every SWE
  run of ian_baseline_explorations_1 ran on a task where one piece passed and the grader's added files let honest
  teams pass. The whole target's data lost its meaning.

## 2. No rented box sits idle (vast.ai, RunPod)

On 2026-11-01, 19 boxes sat idle 8.2 hours at $15.40/h, about $126, after the OpenRouter key hit its limit
and the session ended its turn. The guard in `~/.claude/hooks/cloud_boxes_guard.py` now enforces:

- Before `fleet create`: `python3 ~/.claude/hooks/cloud_boxes_guard.py start-daemon --project "$PWD"`.
  `fleet create` and the PreToolUse hook both refuse without the daemon. launchd keeps it alive.
- The daemon measures each box through `.claude/box_progress.sh` (Inspect's traces, the runner found in /proc,
  the box's own key) and tears down an idle one through `.claude/box_teardown.sh`; a box it cannot capture is
  stopped, not destroyed, and escalated with an on-screen dialog.
- While any box exists: `/loop 30m /cloud-boxes`, and act on every check. The Stop hook refuses to end a
  turn with boxes billing unless the daemon is alive, its status is fresh and no box is idle.
- A box whose runs cannot progress is idle: key limit, provider outage, broken task, runs all ended.
  Capture and destroy it in the same turn: `.claude/box_teardown.sh vast <id>`.
- `.claude/box_progress.sh` and `.claude/box_teardown.sh` are the guard's adapters. Keep them working.
- Report idle time as money, in the user's terms, at once.

## 3. Money and keys

- OpenRouter only, key as an env variable from `~/.zshrc` (`zsh -lic`), never printed, never on a command
  line; it reaches a box only through ssh stdin into `/root/.box_env`.
- The GitHub token never goes to a box.
- No paid step the user did not ask for: no judge, no ladder, no re-run, no rental.
- Before any launch tell the user the cost per cell and the fleet's $/h, in a short table.
- Before every paid step and every 30 minutes during one: `python3 ~/.claude/hooks/cloud_boxes_guard.py spend`,
  and its table goes to the user (spent today, last hour, burn $/h, balances). The hook refuses a rental or a
  model run without a spend check in the last 30 minutes.

## 3a. No run spends past its cap (enforced in code since 2026-11-02)

On 2026-11-01 eight Opus and Sonnet regulator runs cost $88.28 in thirty minutes (first reported as $176.56, a
double count). The estimate came from a pilot
with other workers, Claude's history was never cached, and nothing priced the live runs. These now hold, each in
code with tests that fail when it breaks:

- Every paid run has a dollar cap that Inspect enforces: `SwarmConfig.cost_limit_usd`, $5 by default
  (`src/models/cost_cap.py`). `run.run` refuses a paid model without a registry price and a paid run without a
  cap. A higher cap only with the user's yes: `--set cost_limit_usd=X`.
- A box gets only `BOX_OPENROUTER_API_KEY`, a key with a credit limit set in OpenRouter's dashboard for that
  launch. `scripts/box/box_key.py` refuses no key, the main key, a key without a limit, or one with less left than
  the box's runs may spend at their caps. `--allow-main-key` is gone. On 2026-11-02 the user ordered the other way for
  ian_baseline_explorations_1: "Capped key NO, JUST USE THE KEY WE HAVE", and on 2026-11-25 for every study: "JUST OUR
  KEY, THE SPAR ONE, WE CANNOT GENERATE ANOTGER ONE". So a box gets the main key, `box_run.sh <id> --main-key`, under
  the same limit checks (OpenRouter caps the key, and enough is left for a fifth of what the box's runs may spend at their caps: the user, 2026-12-03, "Reserve a fifth", after half, 2026-12-02, kept a set-up box from starting on either key). Never ask for
  a capped key again.
- Claude through OpenRouter is refused until `scripts/check_anthropic_cache.py` (three calls, under two cents)
  shows the cache is read under the installed Inspect and `src/models/model_registry.yaml` records `caching_verified`
  with that Inspect commit. An Inspect bump refuses Claude until the check passes again. Inspect places the cache marks
  itself; a Claude request may carry at most 4 (Anthropic refuses a fifth with HTTP 400).
- An estimate comes from a pilot with the same models in the same roles. In the first 10 minutes of every new
  cell, price the live runs: `uv run python -m scripts.box.live_cost <box ids>`, and again with `--since`. Stop
  any run running past its estimate and tell the user.
- The guard escalates when model spend runs above $50/h over 15 minutes. Act on it at once.

## 4. Boxes hold the only copy

Destroy only through `scripts/box/fleet destroy`, which needs a passing `capture_check.sh --pull`. Never
destroy another workstream's box. Never edit a running shell script in place.

## 5. Code

Never restore `docs/`. Read a file right before editing it.

`OLD/` is the archive (gitignored): `OLD/runs/<study>/` with its logs at `OLD/logs/<study>/`. A study goes there only when
the user says so (2026-11-22: "every run that is not current seed_study, move it to OLD"; 2026-11-23: "move all curent
study data into OLD/", after which `runs/` holds only the smoke tests' `study_smoke`).
`python -m scripts.study.archive_study <study> --apply` moves a study's runs and logs there and checks every file's size
and hash. `OLD/` was moved to the stored layout once (each run's
`processed/` and `analysis/`). Never export into `OLD/`; `make process-transcripts`
processes a study there only when that study is named. The paper's tables read `OLD/runs/ian_baseline_explorations_0`,
`_1` and `apart_controls`.

Commit each verified unit on main and push. Commit messages end with the Co-Authored-By line.

Submodules:
- `submodules/orbit` is our fork (`origin` unrulyabstractions/orbit, `upstream` wlanderson0/orbit). Keep it current
  (the user, 2026-11-08: "we should always keep updating our fork"). Work done in it is committed and pushed to the
  fork the same day; uncommitted work there is a bug. When upstream moves, put our commits on top of upstream/main,
  run the fork's tests and ours, push the fork, then bump the pin here and `EXPECTED_SUBMODULE_HEADS` in
  `src/configuration/settings.py` in one commit.
- `submodules/cheatbench` is read only. Moving a pin means moving `EXPECTED_SUBMODULE_HEADS` with it: task
  construction refuses any other head (`settings.check_submodule_heads`).
- Lucy's repository is no longer a submodule. The SWE task reads its own copy of her split and pieces
  (`src/domains/swe/harness/`). The paper keeps a copy of the result files it reads in `paper/lucy_results/`.
  A new stage of hers is copied there when the user asks.
- `git status` showing ` m submodules/<name>` means uncommitted work inside a submodule: find out whose and commit
  it to the fork, never leave it.

## 6. The paper lives outside this repository

The user writes the paper outside this repository since 2026-11-26 (`paper/` left in d020a585). Nothing here builds
or checks it, and no agent updates it. `scripts/paper/` still draws figures and tables as PNG under `tmp/`
(`make figures`, `tables`, `results-tables`, `paper-figures`); every figure has a script.

- Our own worktree branches land on main when their tests pass. Anyone else's branch never goes into main unless the
  user says so.

## 7. Speed (the user, 2026-11-22: "WE NEED TO KEEP MOVING")

The global rules' "WORK FAST" section applies. Here:

- Each build works in its own `worktree/<name>`, with main's `.venv` by absolute path or its own venv, and lands on
  main as soon as its own tests pass. Checks, wider smokes and the paper run after landing.
- Run only the affected tests and smokes before landing: `uv run pytest tests/unit -k <area>` plus
  `-k collaboration` when a task, its access or its grader changed. The full suite runs in the background after.
- Docker runs in Colima's VM, capped at 24 GiB of the Mac's 48 GB, so it cannot starve the Mac. Run smokes in
  parallel while the containers' total (`docker stats`) stays under about 16 GiB. `docker compose down` your own.
- A local study runs in a session of its own, never as one of the session's tracked background tasks:
  `( nohup python3 -I -c 'import os; os.setsid(); os.execvp("zsh", ["zsh", "-lic", "cd <repo> && exec uv run python -m
  scripts.study.run_study <plan> --yes"])' > <log> 2>&1 < /dev/null & )`. On 2026-12-10 at 19:15:59 the session's two
  tracked tasks ended with code 144, the four live runs ended with exit 143 and Docker's link to its VM went down
  ($1.47 lost). The unit suite, started detached, lived through it. The cause was not found, because `colima start`
  overwrote the VM host agent's log: after such a failure copy `~/.colima/_lima/colima/ha.stderr.log` before any
  `colima stop` or `colima start`, and read the VM's journal of that boot (`journalctl -b -1`).
