"""fleet.py's Google Cloud side: create, status and stop for boxes that are Compute Engine Spot VMs (gcp_api.py), and
the account a destroy asks. The registry, the launch pins, the plan's assignment, the capture and the destroy's gates
are the vast.ai fleet's own; only the account differs.

create rents one Spot VM per box of the assignment in PROJECT: the smallest machine of --machine-family (c2d-standard)
that holds the box's floor, or --machine-type, priced from gcp_api's catalog prices. It checks the region's quotas
(vCPUs, the family's vCPUs, pd-balanced's SSD GB, external IPs) and the fleet's $/h cap first, tries the zones of
gcp_api.ZONES in order (a zone out of Spot capacity passes the box to the next), and registers each instance the moment
gcloud returns it, under its numeric id. An error that may have left an instance stops the launch, and the audit then
registers any instance of this launch's labels the registry lacks and fails on any other spar-screen instance outside
the registry. --dry-run does the reads and prints every create it would send; its client refuses anything else.

A Spot VM that Compute Engine preempts, or that reaches gcp_api.MAX_RUN_HOURS, stops (TERMINATED): its disk stays and
bills alone, and status says so with "!!". Its capture needs it started again by a person, which the guard counts as a
rental.
"""
from __future__ import annotations

import argparse
import re
import time

from scripts.box import gcp_api
from scripts.box.fleet_layout import box_label, is_fleet_label, label_base, new_launch, now_iso
from scripts.box.fleet_plan import Assignment, BoxPlan
from scripts.box.fleet_registry import (
    box_entry,
    load_registry,
    open_dph,
    provider_of,
    register,
    registry_lock,
    save_registry,
    write_launch,
)
from scripts.box.fleet_status import write_ssh_config
from scripts.box.gcp_api import Gcloud, GcloudError

CAPACITY = re.compile(r"ZONE_RESOURCE_POOL_EXHAUSTED|does not have enough resources|STOCKOUT", re.I)
"""A zone out of Spot capacity for the machine type: nothing was made, the next zone may have it."""
QUOTA = re.compile(r"QUOTA_EXCEEDED|Quota '[A-Z_]+' exceeded", re.I)
"""Nothing was made, and no zone of the region will take the box either."""
MADE_NOTHING = re.compile(r"Invalid value|INVALID_ARGUMENT|alreadyExists|already exists|Could not fetch resource", re.I)


def where(entry: dict) -> tuple[str, str, str]:
    """The instance's name, zone and project, as its entry records them."""
    gcp = entry.get("gcp") or {}
    return gcp.get("name") or entry["label"], gcp["zone"], gcp.get("project") or gcp_api.PROJECT


def gcp_entry(instance_id: int, label: str, assignment: Assignment, box: BoxPlan, launch: str, commit: str,
              machine: str, zone: str, project: str = gcp_api.PROJECT) -> dict:
    """The registry's record of one GCP box: the vast.ai fields of what it runs, its machine's vCPUs, RAM and price,
    and where it lives."""
    vcpus, gb = gcp_api.shape(machine)
    return box_entry(instance_id, label, assignment, box, None, launch, commit) | {
        "provider": "gcp", "dph": round(gcp_api.hourly(machine), 4), "cores": vcpus, "ram_gb": gb,
        "geolocation": zone, "gcp": {"project": project, "zone": zone, "name": label, "machine_type": machine,
                                     "disk_type": gcp_api.DISK_TYPE, "spot": True,
                                     "max_run_hours": gcp_api.MAX_RUN_HOURS}}


def try_create(gc: Gcloud, command: gcp_api.Command) -> tuple[str, dict | None, str]:
    """("created", instance, ""), ("capacity", None, why) or ("quota", None, why) when nothing was made, or ("unknown",
    None, why) when the instance may exist: any other error, or a reply without an instance."""
    try:
        reply = gc.run(command)
    except GcloudError as error:
        why = error.stderr.strip()[-300:]
        if CAPACITY.search(error.stderr):
            return "capacity", None, why
        if QUOTA.search(error.stderr):
            return "quota", None, why
        if MADE_NOTHING.search(error.stderr):
            return "rejected", None, why
        return "unknown", None, why
    except Exception as error:  # noqa: BLE001 - a timeout, a reply that is not JSON: the instance may exist
        return "unknown", None, f"{type(error).__name__}: {error}"
    instances = reply if isinstance(reply, list) else [reply] if isinstance(reply, dict) else []
    if len(instances) == 1 and instances[0].get("id"):
        return "created", instances[0], ""
    return "unknown", None, f"a reply without one instance id ({str(reply)[:200]})"


def audit(gc: Gcloud, asked: dict[str, tuple[BoxPlan, str]], assignment: Assignment, launch: str, commit: str) -> int:
    """After a launch: register any instance with one of this launch's labels that the registry lacks, then fail on any
    other spar-screen instance outside the registry, which stays unregistered."""
    live = gcp_api.list_instances(gc)
    known = {box["id"] for box in load_registry()["boxes"]}
    failures = 0
    for row in live:
        if row["id"] in known or not is_fleet_label(row["label"]):
            continue
        if row["label"] in asked:
            box, machine = asked[row["label"]]
            entry = gcp_entry(row["id"], row["label"], assignment, box, launch, commit, machine, row["zone"])
            if register(entry | {"note": "registered by the audit"}, exist_ok=True):
                print(f"   registered {row['id']} {row['label']}: the launch asked for it and did not hear back")
        else:
            print(f"!! UNREGISTERED {row['id']} {row['label']}: a spar-screen instance outside the registry, not of "
                  f"this launch")
            failures += 1
    mine = [box for box in load_registry()["boxes"] if box["label"] in asked and not box["destroyed"]]
    print(f"== audit: {len(live)} instances in {gcp_api.PROJECT}, {len(mine)} of this launch registered")
    for box in mine:
        print(f"   {box['id']} {box['label']} {box['gcp']['machine_type']} in {box['gcp']['zone']} "
              f"${box['dph'] or 0:.3f}/h")
    return 1 if failures else 0


def rent(gc: Gcloud, asked: dict[str, tuple[BoxPlan, str]], assignment: Assignment, launch: str, commit: str,
         zones: list[str], key: str, dry_run: bool) -> tuple[int, int]:
    """One instance per label, in the first zone with capacity; (exit code, creates sent)."""
    sent, placed = 0, []
    for label, (box, machine) in asked.items():
        vcpus, gb = gcp_api.shape(machine)
        for zone in zones:
            command = gcp_api.create_command(label, zone, machine, launch, key)
            if dry_run:
                print(f"   would send: {command.show()}\n      {machine} Spot in {zone}: {vcpus} vCPUs, {gb:g} GB, "
                      f"{gcp_api.DISK_GB} GB {gcp_api.DISK_TYPE}, ${gcp_api.hourly(machine):.3f}/h; other zones in "
                      f"turn when it has no Spot capacity: {', '.join(z for z in zones if z != zone) or 'none'}")
                placed.append(label)
                break
            sent += 1
            outcome, instance, why = try_create(gc, command)
            if outcome == "created":
                register(gcp_entry(int(instance["id"]), label, assignment, box, launch, commit, machine, zone))
                print(f"   created {instance['id']} {label} {machine} in {zone} ${gcp_api.hourly(machine):.3f}/h")
                placed.append(label)
                break
            print(f"   {outcome}: {label} in {zone}: {why}")
            if outcome != "capacity":
                return 1, sent
        if label not in placed:
            print(f"== no zone of {', '.join(zones)} has Spot capacity for {machine}: stopped")
            break
    unfilled = [label for label in asked if label not in placed]
    if unfilled:
        print(f"== no instance for: {', '.join(unfilled)}")
    if dry_run:
        print(f"== dry run: {len(placed)} of {len(asked)} creates printed, none sent")
    return (1 if unfilled else 0), sent


def create(args: argparse.Namespace, pin: dict, assignment: Assignment, boxes: list[BoxPlan], refused: bool) -> int:
    """fleet create --provider gcp, after the checks every provider shares (fleet_create.py)."""
    gc = Gcloud(writes=not args.dry_run)
    launch = new_launch()
    try:
        asked = {box_label(args.label_prefix, box.name, launch):
                 (box, args.machine_type or gcp_api.machine_for(box.floor, args.machine_family)) for box in boxes}
        for label, (box, machine) in asked.items():
            vcpus, gb = gcp_api.shape(machine)
            if vcpus < box.floor[0] or gb < box.floor[1]:
                raise ValueError(f"{machine} has {vcpus} vCPUs and {gb:g} GB, under {box.name}'s floor {box.floor}")
            if not gcp_api.NAME.match(label):
                raise ValueError(f"{label} cannot name an instance: lowercase letters, digits and hyphens, 63 at most")
        key = gcp_api.public_key()
    except (OSError, ValueError, KeyError) as error:
        print(f"refused: {error}")
        return 2
    bases = {label_base(label) for label in asked}
    clash = [row for row in gcp_api.list_instances(gc) if label_base(row["label"]) in bases]
    if clash:
        print("refused: the project holds these boxes already: "
              + ", ".join(f"{row['id']} {row['label']}" for row in clash))
        return 1
    print(f"== launch {launch}: commit {pin['commit']}, package list sha256 {pin['requirements_sha256'][:16]}, "
          f"Python {pin['python_version']}, uv {pin['uv_version']}")
    print(f"== GCP project {gcp_api.PROJECT}, zones {', '.join(args.zones)}; {len(asked)} Spot boxes; prices of "
          f"{gcp_api.PRICES_DATE} (Cloud Billing catalog, {gcp_api.REGION}); root's key {gcp_api.SSH_PUBLIC_KEY}")
    held = open_dph(load_registry())
    planned = sum(gcp_api.hourly(machine) for _, machine in asked.values())
    print(f"== the boxes bill ${planned:.3f}/h, the fleet with them ${held + planned:.3f}/h "
          f"(cap ${args.max_fleet_dph:.2f}/h); a preempted box bills its disk, ${gcp_api.disk_hourly():.3f}/h")
    word = "refused" if not args.dry_run else "!!"
    regions = {zone.rsplit("-", 1)[0] for zone in args.zones}
    for region in sorted(regions):
        for problem in gcp_api.quota_problems(gcp_api.quotas(gc, region), [m for _, m in asked.values()]):
            print(f"{word}: {region}: {problem}")
            refused = True
    if held + planned > args.max_fleet_dph:
        print(f"{word}: the fleet would bill ${held + planned:.3f}/h, past its cap ${args.max_fleet_dph:.2f}/h")
        refused = True
    if refused and not args.dry_run:
        return 1
    if not args.dry_run:
        print(f"== pinned in {write_launch(launch, pin)}")
    code, sent, audit_code = 1, 0, 0
    try:
        code, sent = rent(gc, asked, assignment, launch, pin["commit"], list(args.zones), key, args.dry_run)
    finally:
        if sent:
            audit_code = audit(gc, asked, assignment, launch, pin["commit"])
    if args.dry_run:
        return 1 if code or refused else 0
    return code or audit_code


def check_box(box: dict, row: dict | None, preempted: dict[int, str]) -> tuple[int, float]:
    """Hold one registered GCP box to its row of the project, updating the box's record; its failures and what it bills
    per hour."""
    if box["destroyed"]:
        if row is None:
            return 0, 0.0
        print(f"!! {box['id']} {box['label']}: marked destroyed at {box['destroyed']}, still in the project "
              f"({row['status']}, ${row['dph_total']:.3f}/h)")
        return 1, 0.0
    if row is None:
        if box.get("destroy_sent"):
            box["destroyed"] = now_iso()
            print(f"   {box['id']} {box['label']}: gone from the project since the delete sent at "
                  f"{box['destroy_sent']}; marked destroyed")
            return 0, 0.0
        print(f"!! {box['id']} {box['label']}: registered, not in the project")
        return 1, 0.0
    failures = 0
    if box.get("destroy_sent"):
        print(f"!! {box['id']} {box['label']}: delete sent at {box['destroy_sent']}, still in the project")
        failures += 1
    if row["label"] != box["label"]:
        print(f"!! {box['id']}: the project names it {row['label']!r}, the registry {box['label']!r}")
        failures += 1
    if row["stopped"]:
        why = f"preempted at {preempted[row['id']]}" if row["id"] in preempted else "stopped"
        box["gcp_stopped"] = why
        print(f"!! {box['id']} {box['label']}: is stopped ({row['status']}, {why}); its disk holds the runs and bills "
              f"${row['dph_total']:.3f}/h. Start it to capture it (gcloud compute instances start {row['name']} "
              f"--zone {row['zone']} --project {gcp_api.PROJECT}), run fleet status --provider gcp again for its new "
              f"IP, then capture_check.sh --pull and destroy")
        failures += 1
    box["ssh"] = gcp_api.ssh_endpoint(row) or box["ssh"]
    if box["ssh"] and not row["stopped"]:
        write_ssh_config(box["id"], box["ssh"])
    target = box["ssh"] and box["ssh"]["direct"]
    age_h = (time.time() - row["start_date"]) / 3600 if row.get("start_date") else 0
    where_ = f"{target['host']}:{target['port']}" if target and not row["stopped"] else "no ssh"
    print(f"   {box['id']:>20} {box['label']:60s} {row['status']:10s} ${row['dph_total']:.3f}/h {age_h:5.1f} h  "
          f"{row['zone']} {where_}")
    return failures, row["dph_total"]


def cmd_status(args: argparse.Namespace) -> int:
    """fleet status --provider gcp: the project's instances joined with the registry's GCP boxes."""
    gc = Gcloud(writes=False)
    live = {row["id"]: row for row in gcp_api.list_instances(gc)}
    stops = gcp_api.preempted(gc)
    failures, billing = 0, 0.0
    with registry_lock():
        registry = load_registry()
        mine = [box for box in registry["boxes"] if provider_of(box) == "gcp"]
        print(f"== {len(live)} instances in {gcp_api.PROJECT}; {sum(not box['destroyed'] for box in mine)} GCP boxes "
              f"in the registry not destroyed")
        for box in mine:
            box_failures, rate = check_box(box, live.get(box["id"]), stops)
            failures += box_failures
            billing += rate
        save_registry(registry)
    known = {box["id"] for box in registry["boxes"]}
    for row in live.values():
        if row["id"] in known:
            continue
        if is_fleet_label(row["label"]):
            print(f"!! UNREGISTERED {row['id']} {row['label']}")
            failures += 1
        else:
            print(f"   {row['id']:>20} {row['label']:60s} another workstream's; never touched")
    print(f"== the registered GCP boxes bill ${billing:.3f}/h")
    return 1 if failures else 0


def live(gc: Gcloud, entry: dict) -> dict | None:
    """The registered box as the project holds it now, None when the project lacks it. An instance of the same name
    with another id is not the box: its label then says so, which no identity check takes."""
    name, zone, project = where(entry)
    row = gcp_api.describe(gc, name, zone, project)
    if row is not None and row["id"] != entry["id"]:
        row["label"] = f"(instance {row['id']} under the name {name})"
    return row


def stop(entry: dict) -> tuple[bool, str]:
    """Compute Engine's stop: the disk stays and bills alone."""
    name, zone, project = where(entry)
    try:
        Gcloud(writes=True).run(gcp_api.stop_command(name, zone, project))
    except (GcloudError, OSError) as error:
        return False, str(error)[:300]
    return True, ""
