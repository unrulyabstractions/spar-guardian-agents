# scripts/box

These scripts run a study's plan (`studies/plans/<study>.yaml`, with its gated spec in `studies/gated/` when it has
one) on rented vast.ai boxes. Each box runs the Mac's own launcher, `scripts/study/run_study.py`, on some of the plan's
targets, and its runs come back into this machine's `runs/<study>/` and `logs/<study>/` as if they had run here.
A box bills by the hour and holds the only copy of what it makes. Every instance enters the registry
(`runs/boxes.json`) the moment it exists, and a box is destroyed only after a check proves this machine holds every
file it made.

## The commands, in order

```
python3 ~/.claude/hooks/cloud_boxes_guard.py start-daemon --project "$PWD"     # 1. the guard; create refuses without it
python3 ~/.claude/hooks/cloud_boxes_guard.py status
python3 ~/.claude/hooks/cloud_boxes_guard.py spend                            #    spent today, last hour, $/h, balances
uv run python -m scripts.box.fleet plan <plan> [--gates <spec>] --boxes N     # 2. the assignment; sends nothing
uv run python -m scripts.box.fleet offers                                     # 3. what can hold a box, cheapest first
uv run python -m scripts.box.fleet create --plan <plan> [--gates <spec>] --boxes N --dry-run
uv run python -m scripts.box.fleet create --plan <plan> [--gates <spec>] --boxes N
uv run python -m scripts.box.fleet status                                     # 4. the account; writes each ssh config
scripts/box/box_setup.sh <id>                                                 # 5. per box: clone, .venv, kernel, build
scripts/box/box_run.sh <id> --mock                                            # 6. the mock check: no key, no spend
scripts/box/watch.sh --once <id>
scripts/box/box_run.sh <id> --main-key                                        # 7. the real runs, on the main key
scripts/box/watch.sh                                                          # 8. pulls runs/ and logs/ every 3 min
uv run python -m scripts.box.live_cost <id> ... --save snap.json              #    the live runs' cost so far
uv run python -m scripts.box.live_cost <id> ... --since snap.json             #    and each run's $/h since then
scripts/box/capture_check.sh <id> --pull                                      # 9. every file here, by bytes
uv run python -m scripts.box.fleet destroy <id>                               # 10. snapshot, then destroy
uv run python -m scripts.box.fleet stop <id>                                  #     a stop alone: the disk stays
```

`fleet plan` prints each box: its groups of targets, its runs, its agents at once and the sum of its runs' dollar caps,
then the study's total. A gate (the spec's `when`) joins its arms onto one box, since it reads its earlier arm's stored
run there. Groups go to the boxes heaviest first, each to the box with the fewest agents. A box's agents at once are
`--max-agents`, else the smaller of 1.4 per core (the Mac's figure; no box has measured it) and 60% of its memory over
the plan's `limits.needs.<task>.memory_gb` per agent.

`--min-cores <N>` and `--min-ram-gb <G>` (create) raise the floor of a launch's boxes for runs that need more than their task's floor: five teams of 16 at once want about a core per agent, and one long Luna team of 16 held 80 GB.

`--seeds <k> ...` (plan and create) gives the boxes of a launch only those seeds of their targets: their runs, caps and
names are those seeds' alone (`study-s1s2-1` for seeds 1 and 2). One target's seeds go to several boxes by one launch
per set of seeds:

```
uv run python -m scripts.box.fleet create --plan <plan> --boxes 1 --seeds 1 2
uv run python -m scripts.box.fleet create --plan <plan> --boxes 1 --seeds 3 4 5
```

`keep-seeds <id> --seeds <k> ... --launcher-ended` narrows an open box to some of the seeds it holds, in the registry
alone. It serves a box whose launcher has ended with failed runs: set those attempts aside on the box (the runs' and
logs' `attempts/` group), narrow the box to the seeds it stored, and another launch may make the failed seeds again
while the first box is still captured.

`create` pins the commit first and reads the assignment, the caps and the keys from the plan and spec as that commit
holds them, since that is what the boxes clone. It rents the assignment's boxes and records, per box, the study, the
plan, the spec, its targets, its seeds (none recorded: every seed), its agents at once, its runs, their caps and the
commit. `box_run.sh` reads them back and starts, under `nohup setsid` with `/root/.box_env` sourced:

```
.venv/bin/python -m scripts.study.run_study <plan> --yes [--gates <spec>] --only <its targets> [--seeds <its seeds>]
    --limit max_agents=<N>
```

`--mock` adds `--mock`: every model is Inspect's mock model, the runs go to `<study>_mock` under names that end in
`_mock`, so no tool that matches names can take a rehearsal for a real run, and no key goes to the box. The launcher
decides no gates under `--mock`, so a mock launch drops `--gates` and names only the box's targets the pinned plan
holds. Running `box_run.sh` again after the launcher ended starts the runs the box does not store.

A run is made on the Mac or on one box, never both. A run is a target, a pack and a seed; a box makes every pack of
its targets, of every seed or of its own seeds. `create` refuses a box when another open box of the study would make
one of its runs, and names those runs, so two boxes may hold one target with seeds apart. `create` and `box_run.sh`
refuse while a launcher of the study lives on the Mac, and a launcher started on the Mac leaves out every run an open
box of the study makes (its header names each box, its targets and their seeds). A run name with any trace on the Mac
(its run folder, an eval log, its console log) is refused by both before any rent or launch; set the old attempt aside
first.

Every study's boxes take the main key (CLAUDE.md §3a): `--main-key` sends `OPENROUTER_API_KEY` from the shell's
environment, so run `box_run.sh` from a terminal that reads `~/.zshrc`, or as `zsh -lic 'scripts/box/box_run.sh <id>
--main-key'`. `box_key.py` checks first that OpenRouter caps the key and that enough is left for every run of every
open box that holds it, this one included, at its cap, each box's runs taken from its pinned commit; it prints the
Mac's own live runs' caps beside that, and records that the box holds the key. Without `--main-key` the box gets
`BOX_OPENROUTER_API_KEY`, a key made for the launch. `repin` sets each box's runs, caps and key files to the new
commit's.

A box holds the OpenRouter key and, when its runs need it, the Anthropic key file. A model whose registry provider names
a `key_file` (Claude called straight at Anthropic, such as `claude-haiku-5-5`) takes its key from that file, not from a
variable. `create` records in the box's entry the key files under the home its runs need (`key_files`), and `plan` and
`create` refuse such a model when this machine lacks the file or would refuse it (open to group or others, or not one
line of the key; its workspace file likewise). `box_run.sh` asks the box first: `/root/box_id` must name the instance
and no launcher may be alive, since a live launcher's runs read these files as each starts. It then sends each one, its
links resolved, to the same path under `/root` (`/root/.config/spar-guardian-agents/anthropic_key`), and the workspace
file beside it (`anthropic_key.workspace`) when this machine has one. Both go like the OpenRouter key: through ssh's
standard input, under `umask 077`, to a `.new` file that `mv` puts in place, never on a command line, never printed. The
box checks the mode and prints only the length. The capture never pulls these files and counts them as excluded.

`capture_check.sh --pull` brings the box's `runs/` and `logs/` into the same folders here, its launcher output and the
plan copy it rewrote as gates opened into `logs/<study>/boxes/<id>/`, and every other file into
`logs/boxes/<id>/files/<its path>`, each compared by size and sha256. `destroy` needs that capture from the last 10
minutes, runs it once more, snapshots the captured files and reads the snapshot back. Its record goes to
`logs/boxes/destroyed.jsonl` for `VERIFICATION_LOG.md`.

`uv run python -m scripts.box.drop_captures` lists, and with `--apply` removes, `files/` and `docker_direct*/` of every box
that `destroyed.jsonl` records as gone from the account. Nothing else holds those files, so it runs only at the user's
word. Each box's records stay, and each removal is written to `logs/boxes/dropped.jsonl` first.

## Google Cloud

`--provider gcp` rents Compute Engine Spot VMs in the project `subtle-creek-434901-b7` instead of vast.ai offers. Only
`offers`, `create` and `status` take the flag; every other command and script reads the box's provider from its
registry entry, and takes the instance's numeric id as its box id.

```
uv run python -m scripts.box.fleet offers --provider gcp                       # machine types at Spot prices, quotas
uv run python -m scripts.box.fleet create --provider gcp --plan <plan> --boxes N --dry-run
uv run python -m scripts.box.fleet create --provider gcp --plan <plan> --boxes N [--machine-type T] [--zones Z ...]
uv run python -m scripts.box.fleet status --provider gcp                       # writes each box's ssh_config
```

A GCP box is the smallest c2d-standard machine that holds the box's floor (c2d-standard-32 for SWE: 32 vCPUs, 128 GB),
a 200 GB pd-balanced boot disk and Ubuntu 24.04 LTS. It has no service account. Compute Engine stops it, and keeps its
disk, when it preempts the VM or 48 hours after its start. Root logs in with this machine's `~/.ssh/id_ed25519`: the
public key goes in the instance's metadata and `gcp_startup.sh` installs it at every boot. `create` tries the zones of
us-central1 in turn and moves on from a zone without Spot capacity. It checks the region's quotas first. On 2026-12-02
they held two SWE boxes in us-central1: 500 GB of SSD-backed disk, which pd-balanced draws on, is the tightest; 100 C2D
vCPUs hold three.

`gcp_api.py` prices a box from the Cloud Billing catalog's Spot rates of 2026-12-02: $0.725/h for c2d-standard-32 with
its disk and IP, $0.027/h for the disk alone. A preempted box reads `!! <id> <label>: is stopped` in `status`. Start it
by hand (a rental the guard gates), then capture it and destroy it as any box. `destroy` deletes the instance with its
disks.

`create --provider gcp` refuses until the guard watches GCP: `cloud_boxes_guard.py watches --provider gcp --project
<checkout>` exits 0 once the installed guard lists GCP, `.claude/box_providers` lists gcp and `.claude/gcp_projects`
names the project.

## The guard

launchd keeps the guard's daemon alive (`local.cloud-boxes-guard`). Every 5 minutes it asks `.claude/box_progress.sh`,
which sends `scripts/box/box_probe.py` to the box: the launcher and its cells by their command lines in `/proc`, the
newest write under the clone's `runs/` and `logs/` and Inspect's traces, the setup, the box's own key. A live setup
reads `progress` of its log's age, and a failed one `ended setup-failed`. A box whose launcher and cells have ended
reads `ended`; one that writes nothing reads `progress` of a growing age. A launcher that cannot launch ends by itself
after 30 minutes. A box idle for 30 minutes goes through `.claude/box_teardown.sh`: the capture, then the destroy. When
the capture cannot tell what Docker holds, the teardown restarts Docker once and sweeps again; when Docker still cannot
answer, it stops the box (`fleet stop`). A box it cannot capture is stopped, not destroyed. While any box exists,
`/loop 30m /cloud-boxes` runs the same check.

## What each refusal means

| refusal | meaning, and what to do |
|---|---|
| `no cloud box guard daemon` | start the daemon (step 1); a dry run needs none |
| `is not on origin/main` | the boxes clone from GitHub: push first, or pin `--commit origin/main` |
| `N groups of targets for M boxes` | fewer boxes, since a box would run nothing |
| `no memory need per agent` | add `limits.needs.<task>.memory_gb` to the plan, or pass `--max-agents` |
| `needs OPENAI_API_KEY, and a box holds only OPENROUTER_API_KEY and the key files this machine holds` | a run's model, a role's too, must route through OpenRouter or take its key from a key file |
| `takes its key from ~/<key file>, which this machine lacks` | write the key to that file here (chmod 600) |
| `is open to group or others`, `must hold the key alone on one line` | `chmod 600` the file, or write the key alone on one line |
| `which its entry does not record` (run-args) | an entry older than `key_files`: `repin` it to its commit |
| `<plan> here differs from commit <sha>` | commit and push the file, or restore it: the boxes run the commit's |
| `<run> has traces here` | a run folder, eval log or console log of the name is here: set it aside first |
| `a launcher of <study> is live on this machine` | stop it; one started later leaves out the boxes' targets |
| `box <id> of <study> makes <runs> already` | two boxes of one study never make the same run: take other `--seeds` |
| `the fleet would bill $X/h, past its cap` | `--max-fleet-dph` (15 $/h) holds the open boxes and this launch |
| `the account holds these boxes already` | a box of this name is live: destroy it, or rent under another `--label-prefix` |
| `the cloud box guard does not watch gcp` | install a guard that lists GCP and restart its daemon; the checkout lists gcp and its project |
| `quota <metric>: ... these boxes need N more` (gcp) | fewer boxes, other `--zones` of another region, or a quota increase |
| `no zone of ... has Spot capacity` (gcp) | try later, other `--zones`, or another `--machine-type` |
| `is stopped (TERMINATED, preempted at ...)` (gcp status) | start the instance, capture it, destroy it |
| `vast.ai cannot start it` (status) | destroy it with `--accept-loss`, then `create --plan <plan> [--gates <spec>] --boxes N --only <box> --label-prefix spar-screen-retry` |
| `the box needs N cores` (setup) | the VM came up smaller than its offer: capture, destroy, rent with `--skip-machine <machine>` |
| `<run> has traces here` (run-args) | a failed box run's pulled traces count too: set them aside |
| `no longer holds the box's targets` (run-args, repin) | pin a commit whose plan holds them whole |
| `no box key`, `no credit limit`, `less than the $X the runs of the boxes that hold it may spend` | the key needs a cap in OpenRouter and room for every run of every open box that holds it |
| `a launcher is alive` | the box runs already, and no key went to it: watch it |
| `/root/box_id names ...` | the endpoint reaches another box: run `fleet status` |
| `this machine holds another run of <run>` (capture) | an eval log here, or the one a run.json here names, is not the box's: nothing is pulled; set the local run aside first |
| `Docker holds ... containers` (capture) | a stopped run's workspace: `box_teardown.sh` saves it under `/root/docker_saved` and passes `--accept-docker` |
| `cannot tell what Docker holds` (capture) | the teardown restarts Docker once, then stops the box for a person |
| `STUCK nothing runs and ...` (launcher) | it ended with 3: memory or disk unreadable, or a floor above the disk |
| `box <id> runs <targets> [(seeds ...)]: left out here` (launcher) | the Mac leaves those runs to their box |

## Checks on one box

`box_setup_remote.sh` runs `proc_hiding_check.py`, which proves the runs' `/proc` hiding on the box's kernel and
refuses the box when it fails. `network_trace_check.sh` says which way of recording the agents' network calls works
there (eBPF or the socket tables). It tests in `cbtask:python311`, which a box builds only for creative_writing or
protein_design; a SWE box builds it first with the first line below (the SWE image has no bash):

```
scripts/box/box_ssh.sh <id> "cd /root/work && .venv/bin/python -c \
  'from src.sandbox.machines import agent_machines; agent_machines.ensure_image()'"
scripts/box/box_scp.sh <id> scripts/box/network_trace_check.sh box:/root/ship/
scripts/box/box_ssh.sh <id> bash /root/ship/network_trace_check.sh --json /root/network_trace_check.json
```
