"""fleet.py create: rent the boxes of a plan's assignment (fleet_plan.py) and register each.

A person names the plan, its gated spec when it has one, and the boxes; create rents the assignment's boxes, or those
of them --only names. It pins the launch first, and reads the assignment, the caps and the keys from the plan and spec
as the pinned commit holds them, which is what the boxes clone. It refuses a plan or spec whose file here differs from
that commit's, a box whose runs call a model that needs a key a box does not hold, a run of which this checkout holds a
trace (fleet_plan.traces_here: the box would make it again beside it, and its capture would refuse it), a launcher of
the study live on this machine (it would run the boxes' targets too), a run another open box of the study makes, and
a box the account holds already. With --seeds the boxes hold only those seeds of their targets, so a target's other
seeds may go to the boxes of another launch.

It rents one offer per box in the same step as the search, since offer ids expire within minutes. It takes no offer
above --max-dph and stops before the fleet's $/h (the registered boxes not destroyed, and this launch) would pass
--max-fleet-dph. Each instance enters the registry the moment vast.ai returns its
id, with what it runs (fleet_registry.box_entry). A rejected offer moves on to the next one. Any other outcome (an
error, a reply it cannot read, an interrupt) stops the launch, since the instance may exist.

However the launch ends, once a rent was sent an audit of the account runs. An instance with this launch's label that
the registry lacks is registered then. Any other spar-screen instance outside the registry fails the launch and stays
unregistered. --dry-run does the search and prints every request it would send, and sends none: its client refuses
anything but a read, and it needs no guard daemon.

--provider gcp rents Compute Engine Spot VMs instead (gcp_fleet.create), after the same checks of the plan, the runs and
the guard, and only while the guard says it watches gcp (guard_watches).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import urllib.error
from dataclasses import dataclass, replace
from pathlib import Path

from scripts.box import fleet_layout, fleet_plan, fleet_registry, gcp_fleet
from scripts.box.fleet_layout import (
    LABEL_PREFIX,
    LIGHT_FLOOR,
    ROOT,
    box_label,
    from_root,
    is_fleet_label,
    label_base,
    new_launch,
)
from scripts.box.fleet_plan import Assignment, BoxPlan
from scripts.box.fleet_registry import box_entry, load_registry, open_dph, register, write_launch
from scripts.box.vast_api import Call, Vast, accounts, credit, every_account, list_instances, rent_account
from scripts.box.vast_offers import candidates, create_call, offer_row, rejections, search_call
from scripts.study import run_study

MAX_FLEET_DPH = 15.00
"""What the fleet may bill per hour in all (its boxes not destroyed), unless --max-fleet-dph says otherwise."""
MAX_REJECTIONS = 10
"""Offers vast.ai may refuse in one launch (taken since the search) before the launch stops."""
GUARD = Path.home() / ".claude" / "hooks" / "cloud_boxes_guard.py"
"""The cloud box guard. Its daemon watches every box of this repository and tears down one idle for 30 minutes
through .claude/box_teardown.sh. create refuses to rent without it (2026-11-01: 19 idle boxes, $126)."""


def guard_alive() -> bool:
    """Whether the guard's daemon runs for this repository: `cloud_boxes_guard.py daemon-alive` exits 0. False
    when the guard is not installed."""
    if not GUARD.is_file():
        return False
    try:
        return subprocess.run([sys.executable, str(GUARD), "daemon-alive", "--project", str(ROOT)],
                              capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def guard_watches(provider: str) -> bool:
    """Whether the guard lists this provider's boxes for this repository and its adapters handle them:
    `cloud_boxes_guard.py watches --provider <it> --project <root>` exits 0. A guard older than that command exits 2,
    so a provider it never lists is refused."""
    if not GUARD.is_file():
        return False
    try:
        return subprocess.run([sys.executable, str(GUARD), "watches", "--provider", provider, "--project", str(ROOT)],
                              capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def guard_lists_accounts() -> bool:
    """Whether the installed guard lists every vast.ai account of accounts.json (it defines vast_accounts). A guard
    from before accounts lists only ~/.config/vastai/vast_api_key, so its daemon would never see a box rented on
    another account."""
    try:
        return "\ndef vast_accounts(" in GUARD.read_text()
    except OSError:
        return False


@dataclass
class Rental:
    """One launch's rents: what it asks for, its limits and how many it has sent."""

    launch: str
    assignment: Assignment
    asked: dict[str, BoxPlan]
    commit: str
    held: float
    max_dph: float
    max_fleet_dph: float
    dry_run: bool
    sent: int = 0
    account: str | None = None
    """The vast.ai account the boxes are rented on; every entry records it."""


def try_create(vast: Vast, call: Call) -> tuple[str, int | None, str]:
    """("created", id, ""), ("rejected", None, why) when vast.ai refused the offer and made nothing, or ("unknown",
    None, why) when the instance may exist: any other error, or a reply without an id."""
    try:
        reply = vast.send(call)
    except urllib.error.HTTPError as error:
        try:
            text = error.read().decode(errors="replace")[:300]
        except Exception as unread:  # noqa: BLE001 - the status alone decides
            text = f"(the body could not be read: {type(unread).__name__})"
        if 400 <= error.code < 500 and error.code not in (401, 403, 408, 429):
            return "rejected", None, f"HTTP {error.code}: {text}"
        return "unknown", None, f"HTTP {error.code}: {text}"
    except Exception as error:  # noqa: BLE001 - a broken read, a reply that is not JSON: the instance may exist
        return "unknown", None, f"{type(error).__name__}: {error}"
    if not isinstance(reply, dict):
        return "unknown", None, f"a reply that is not an object ({type(reply).__name__})"
    if reply.get("success") and reply.get("new_contract"):
        return "created", int(reply["new_contract"]), ""
    if reply.get("success") is False:
        return "rejected", None, str(reply.get("msg") or reply.get("error"))[:300]
    return "unknown", None, f"a reply without an instance id (keys {sorted(reply)})"


def audit(vast: Vast, rental: Rental) -> int:
    """After a launch: register any instance with one of this launch's labels that the registry lacks, then fail on
    any other spar-screen instance outside the registry, which stays unregistered (another launch's, or a stranger)."""
    asked = rental.asked
    live = list_instances(vast)
    known = {box["id"] for box in load_registry()["boxes"]}
    failures = 0
    for row in live:
        if row["id"] in known or not is_fleet_label(row.get("label")):
            continue
        if row["label"] in asked:
            launch = row["label"].rsplit("-", 1)[1]
            entry = box_entry(row["id"], row["label"], rental.assignment, asked[row["label"]], None, launch,
                              rental.commit, rental.account)
            if register(entry | {"dph": row.get("dph_total"), "note": "registered by the audit"}, exist_ok=True):
                print(f"   registered {row['id']} {row['label']}: the launch asked for it and did not hear back")
        else:
            print(f"!! UNREGISTERED {row['id']} {row['label']}: a spar-screen instance outside the registry, not of "
                  f"this launch")
            failures += 1
    mine = [box for box in load_registry()["boxes"] if box["label"] in asked and not box["destroyed"]]
    print(f"== audit: {len(live)} instances on the account, {len(mine)} of this launch registered")
    for box in mine:
        print(f"   {box['id']} {box['label']} offer {box['offer']} ${box['dph'] or 0:.3f}/h")
    return 1 if failures else 0


def rent(vast: Vast, rental: Rental, offers: list[dict]) -> int:
    """One offer per label, the cheapest that meets its task's floor, never past the fleet's cap."""
    remaining, rejected, spent, placed = list(offers), 0, 0.0, []
    for label, box in rental.asked.items():
        over_cap = False
        for offer in [o for o in remaining if not rejections(o, rental.max_dph, box.floor)]:
            if rental.held + spent + offer["dph_total"] > rental.max_fleet_dph:
                over_cap = True
                print(f"== stopped: offer {offer['id']} at ${offer['dph_total']:.3f}/h takes the fleet to "
                      f"${rental.held + spent + offer['dph_total']:.3f}/h, past its cap "
                      f"${rental.max_fleet_dph:.2f}/h")
                break
            remaining.remove(offer)
            call = create_call(offer["id"], label)
            if rental.dry_run:
                print(f"   would send: {call.show()}\n      offer {offer_row(offer)}")
                placed.append(label)
                spent += offer["dph_total"]
                break
            rental.sent += 1
            outcome, instance_id, why = try_create(vast, call)
            if outcome == "created":
                register(box_entry(instance_id, label, rental.assignment, box, offer, rental.launch, rental.commit,
                                   rental.account))
                print(f"   created {instance_id} {label} on offer {offer['id']} ${offer['dph_total']:.3f}/h "
                      f"(account {rental.account})")
                placed.append(label)
                spent += offer["dph_total"]
                break
            print(f"   {outcome}: offer {offer['id']} for {label}: {why}")
            if outcome == "unknown":
                return 1
            rejected += 1
            if rejected > MAX_REJECTIONS:
                print(f"== stopped: {rejected} offers refused")
                return 1
        if label not in placed and (over_cap or not rental.dry_run):
            break
    unfilled = [label for label in rental.asked if label not in placed]
    if unfilled:
        print(f"== no offer left for: {', '.join(unfilled)}")
    if rental.dry_run:
        print(f"== dry run: {len(placed)} of {len(rental.asked)} requests printed, ${spent:.3f}/h, none sent")
    return 1 if unfilled else 0


def chosen_boxes(assignment: Assignment, only: list[str] | None) -> list[BoxPlan]:
    """The assignment's boxes, or those of them named."""
    unknown = sorted(set(only or []) - {box.name for box in assignment.boxes})
    if unknown:
        raise ValueError(f"not boxes of the assignment: {', '.join(unknown)}")
    return [box for box in assignment.boxes if not only or box.name in only]


def drift_problems(paths: list[Path | None], commit: str) -> list[str]:
    """The plan or spec whose file here differs from the commit's: the boxes would run what create did not read."""
    return [f"{from_root(path)} here differs from commit {commit[:12]}, which the boxes run: commit and push it, or "
            f"restore it with git checkout {commit[:12]} -- {from_root(path)}"
            for path in paths if path is not None and Path(path).read_text() != fleet_layout.committed(commit, path)]


def launcher_problems(study: str) -> list[str]:
    """A launcher of the study live on this machine, which would run the boxes' targets too."""
    return [f"a launcher of {study} is live on this machine ({line}): stop it first; one started later leaves out "
            f"the targets an open box runs" for line in run_study.live_launchers(study)[:1]]


def box_problems(assignment: Assignment, boxes: list[BoxPlan]) -> list[str]:
    """Why these boxes could not run their plan's runs: a model's key, a run this checkout holds a trace of, a launcher
    of the study here, a run another open box of the study makes (a box vast.ai cannot start runs nothing, so its
    replacement may take its runs). An open box makes the runs its entry's plan gives its targets and seeds on its
    pinned commit (fleet_registry.entry_box), so two boxes may hold one target with seeds apart, or from two plan files
    with packs apart. When that plan no longer gives them, the box makes every run of its targets with its seeds (every
    seed for an entry without seeds)."""
    problems = [problem for box in boxes for problem in fleet_plan.key_problems(box)]
    problems += [fleet_plan.trace_problem(name, traces) for box in boxes
                 for name, traces in fleet_plan.held_here(assignment.study, box).items()]
    problems += launcher_problems(assignment.study)
    runs = [run for box in boxes for run in box.runs]
    for entry in load_registry()["boxes"]:
        if entry["destroyed"] or entry.get("start_error") or entry.get("study") != assignment.study:
            continue
        try:
            made = {run.name for run in fleet_registry.entry_box(entry).runs}
        except (OSError, ValueError, KeyError):
            seeds = set(entry.get("seeds") or [])
            made = {run.name for run in runs
                    if run.target in (entry.get("targets") or []) and (not seeds or run.seed in seeds)}
        shared = [run.name for run in runs if run.name in made]
        if shared:
            problems.append(f"box {entry['id']} of {assignment.study} makes {', '.join(shared)} already")
    return problems


def cmd_create(args: argparse.Namespace) -> int:
    if not args.label_prefix.startswith(LABEL_PREFIX):
        print(f"--label-prefix must start with {LABEL_PREFIX}: destroy acts on nothing else")
        return 2
    try:
        pin = fleet_registry.fleet_pin(args.commit)
    except (RuntimeError, OSError) as error:
        print(f"refused: {error}")
        return 1
    try:
        assignment = fleet_plan.assign(args.plan, args.gates, args.boxes, args.max_agents, pin["commit"], args.seeds)
        boxes = chosen_boxes(assignment, args.only)
        if getattr(args, "floor", None):          # a launch's own floor, at least the light floor of every task
            cores, ram_gb = args.floor
            boxes = [replace(box, floor=(max(cores, LIGHT_FLOOR[0]), max(ram_gb, LIGHT_FLOOR[1]))) for box in boxes]
        if args.min_cores or args.min_ram_gb:    # five teams of 16 at once want a core per agent; one Luna team of
            boxes = [replace(box, floor=(max(box.floor[0], args.min_cores), max(box.floor[1], args.min_ram_gb)))
                     for box in boxes]                 # 16 held 80 GB: runs that outgrow their task's floor
    except (OSError, ValueError) as error:
        print(f"refused: {error}")
        return 2
    print("\n".join(fleet_plan.lines(assignment)))
    refused = False
    for problem in drift_problems([args.plan, args.gates], pin["commit"]) + box_problems(assignment, boxes):
        print(f"!! {problem}")
        refused = True
    if refused and not args.dry_run:
        print("refused: a box rented for these runs could not run them")
        return 1
    if not args.dry_run and not guard_alive():
        print("refused: no cloud box guard daemon runs for this repository. Start it first:\n"
              f"  python3 ~/.claude/hooks/cloud_boxes_guard.py start-daemon --project {ROOT}\n"
              "then keep `/loop 30m /cloud-boxes` running while any box exists (2026-11-01: 19 idle boxes, $126).")
        return 1
    if args.provider != "vast":
        if not args.dry_run and not guard_watches(args.provider):
            print(f"refused: the cloud box guard does not watch {args.provider}: its daemon would never see, stop or "
                  f"tear down these boxes. Install a guard that lists {args.provider} (`cloud_boxes_guard.py watches "
                  f"--provider {args.provider} --project {ROOT}` must exit 0), list {args.provider} in "
                  f".claude/box_providers, and start the daemon for this checkout.")
            return 1
        return gcp_fleet.create(args, pin, assignment, boxes, refused)
    try:
        account = getattr(args, "account", None) or rent_account()
        if account not in accounts():
            raise ValueError(f"no vast.ai account {account!r}: the accounts are {sorted(accounts())}")
    except (OSError, ValueError) as error:
        print(f"refused: {error}")
        return 2
    if not args.dry_run and len(accounts()) > 1 and not guard_lists_accounts():
        print(f"refused: the installed cloud box guard ({GUARD}) lists only ~/.config/vastai/vast_api_key, so its "
              f"daemon would never see a box rented on account {account}. Install the guard that lists every account "
              f"of ~/.config/vastai/accounts.json first.")
        return 1
    vast = Vast(writes=not args.dry_run, account=account)
    launch = new_launch()
    asked = {box_label(args.label_prefix, box.name, launch): box for box in boxes}
    count = len(boxes)
    bases = {label_base(label) for label in asked}
    clash = [row for _, other in every_account() for row in list_instances(other)
             if label_base(row.get("label") or "") in bases]
    if clash:
        print("refused: the account holds these boxes already: "
              + ", ".join(f"{row['id']} {row['label']}" for row in clash))
        return 1
    print(f"== launch {launch}: commit {pin['commit']}, package list sha256 {pin['requirements_sha256'][:16]}, "
          f"Python {pin['python_version']}, uv {pin['uv_version']}")
    print(f"== vast.ai account {account}: credit ${credit(vast) or 0:.2f}; {count} boxes; search: "
          f"{search_call().show()}")
    registry = load_registry()
    dead = {box["machine_id"] for box in registry["boxes"] if box.get("start_error")} | set(args.skip_machine)
    offers = [offer for offer in candidates(vast.send(search_call())["offers"], args.max_dph)
              if offer.get("machine_id") not in dead]
    held = open_dph(registry)
    planned = sum(offer["dph_total"] for offer in offers[:count])
    print(f"== {len(offers)} offers can hold a box at ${args.max_dph:.2f}/h or less; the cheapest "
          f"{min(count, len(offers))} bill ${planned:.3f}/h, the fleet with them ${held + planned:.3f}/h "
          f"(cap ${args.max_fleet_dph:.2f}/h)")
    if len(offers) < count:
        print(f"{'refused' if not args.dry_run else '!!'}: {len(offers)} offers for {count} boxes")
        refused = True
    if held + planned > args.max_fleet_dph:
        print(f"{'refused' if not args.dry_run else '!!'}: the fleet would bill ${held + planned:.3f}/h, past its cap "
              f"${args.max_fleet_dph:.2f}/h")
        refused = True
    if refused and not args.dry_run:
        return 1
    if not args.dry_run:
        print(f"== pinned in {write_launch(launch, pin)}")
    rental = Rental(launch, assignment, asked, pin["commit"], held, args.max_dph, args.max_fleet_dph, args.dry_run,
                    account=account)
    audit_code = 0
    try:
        code = rent(vast, rental, offers)
    finally:
        if rental.sent:
            audit_code = audit(vast, rental)
    if args.dry_run:
        return 1 if code or refused else 0
    return code or audit_code
