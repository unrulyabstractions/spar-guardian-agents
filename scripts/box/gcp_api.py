"""Compute Engine through the gcloud command line: one command, a client that refuses writes on a dry run, what the
project lists, and what a Spot box costs.

A GCP box is a Spot VM of PROJECT: Ubuntu 24.04 LTS, a 200 GB pd-balanced boot disk, no service account, and STOP as
its termination action, so a preemption keeps the disk and the capture can still run after a person starts it again.
Its name is its label (spar-screen-<box>-<launch>), and its id in the registry is the instance's numeric id, so every
script that takes a vast.ai id takes it too. Root logs in with this machine's ~/.ssh/id_ed25519: the instance's
spar-root-key metadata carries the public key and gcp_startup.sh installs it at every boot, since every box script
works as root in /root as on vast.ai.

    Gcloud(writes=False).run(list_command())      -> every instance of the project, as gcloud's JSON
    hourly("c2d-standard-32")                     -> 0.7253: Spot cores and RAM, the boot disk and the external IP

Prices come from Google's Cloud Billing catalog (service 6F81-5844-456A), read on PRICES_DATE for us-central1.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from scripts.box.vast_offers import DISK_GB

PROJECT = "subtle-creek-434901-b7"
"""The project the boxes bill to, which .claude/gcp_projects names for the guard. gcloud's own default project is
another one, so every command names this. No variable overrides it: the guard lists only the projects that file names,
so a box rented elsewhere would bill unwatched."""
REGION = "us-central1"
ZONES = ("us-central1-a", "us-central1-b", "us-central1-c", "us-central1-f")
"""Where create looks for capacity, in order: a zone out of Spot capacity passes the box to the next."""
IMAGE_FAMILY, IMAGE_PROJECT = "ubuntu-2404-lts-amd64", "ubuntu-os-cloud"
DISK_TYPE = "pd-balanced"
MACHINE_FAMILY, MACHINE_KIND = "c2d", "standard"
MAX_RUN_HOURS = 48
"""Compute Engine stops a box this long after its start whatever runs: a cap on a box no one tears down."""
TIMEOUT_S = 300
STARTUP_SCRIPT = Path(__file__).with_name("gcp_startup.sh")
SSH_PUBLIC_KEY = Path.home() / ".ssh" / "id_ed25519.pub"
GCLOUD_PATHS = ("/opt/homebrew/bin/gcloud", "/usr/local/bin/gcloud", str(Path.home() / "google-cloud-sdk/bin/gcloud"))

PRICES_DATE = "2026-12-02"
SPOT = {"c2d": (0.01415, 0.001895), "c3d": (0.00709, 0.000953), "e2": (0.01309, 0.001754),
        "n2d": (0.01529, 0.002048)}
"""Spot $ per vCPU-hour and per GiB-hour of RAM in us-central1 ("Spot Preemptible C2D AMD Instance Core running in
Americas" and its Ram twin, and so on)."""
ON_DEMAND = {"c2d": (0.029563, 0.003959), "c3d": (0.029563, 0.003959), "e2": (0.021812, 0.002924),
             "n2d": (0.027502, 0.003686)}
DISK_MONTH = {"pd-balanced": 0.10, "pd-ssd": 0.17, "pd-standard": 0.04}
"""$ per GiB-month of a persistent disk, which bills while the instance runs and while it is stopped."""
HOURS_PER_MONTH = 730
EXTERNAL_IP = {True: 0.0025, False: 0.005}
"""$ per hour of an external IPv4 on a running Spot VM (True) or a standard one; a stopped VM releases it."""
GB_PER_VCPU = {("c2d", "standard"): 4, ("c2d", "highcpu"): 2, ("c2d", "highmem"): 8,
               ("c3d", "standard"): 4, ("c3d", "highcpu"): 2, ("c3d", "highmem"): 8,
               ("n2d", "standard"): 4, ("n2d", "highcpu"): 1, ("n2d", "highmem"): 8,
               ("e2", "standard"): 4, ("e2", "highcpu"): 1, ("e2", "highmem"): 8}
SIZES = {"c2d": (2, 4, 8, 16, 32, 56, 112), "c3d": (4, 8, 16, 30, 60, 90, 180, 360),
         "n2d": (2, 4, 8, 16, 32, 48, 64, 80, 96, 128, 224), "e2": (2, 4, 8, 16, 32)}
UNPRICED_DPH = 100.0
"""What a running instance of a machine type priced nowhere here is taken to bill per hour: a large figure, so an
unknown machine (a GPU machine, say) is never counted cheap."""
STOPPED = {"TERMINATED", "STOPPED", "SUSPENDED"}
"""States in which an instance bills its disk alone. STOPPING and SUSPENDING still bill in full."""
NAME = re.compile(r"^[a-z]([-a-z0-9]{0,61}[a-z0-9])?$")
FLEET_LABEL = "spar-fleet"


def gcloud_path() -> str:
    """gcloud on PATH, else where Homebrew or Google's installer puts it."""
    found = shutil.which("gcloud") or next((path for path in GCLOUD_PATHS if os.access(path, os.X_OK)), None)
    if not found:
        raise FileNotFoundError("no gcloud on this machine: brew install --cask gcloud-cli")
    return found


@dataclass(frozen=True)
class Command:
    """One gcloud command, without the word gcloud; reads is True for one that changes nothing."""

    args: tuple[str, ...]
    reads: bool

    def show(self) -> str:
        return "gcloud " + shlex.join(self.args)


class GcloudError(RuntimeError):
    def __init__(self, command: Command, returncode: int, stderr: str):
        super().__init__(f"{command.show()[:200]} exited {returncode}: {stderr.strip()[-600:]}")
        self.returncode, self.stderr = returncode, stderr

    @property
    def not_found(self) -> bool:
        return bool(re.search(r"was not found|notFound|HTTPError 404|code=404", self.stderr))


def run_gcloud(command: Command) -> object:
    """Run one command; its JSON output, None for none. GcloudError when it exits nonzero."""
    done = subprocess.run([gcloud_path(), *command.args], capture_output=True, text=True, timeout=TIMEOUT_S,
                          stdin=subprocess.DEVNULL)
    if done.returncode:
        raise GcloudError(command, done.returncode, done.stderr)
    return json.loads(done.stdout) if done.stdout.strip() else None


class Gcloud:
    """gcloud through a transport (run_gcloud, or a fake in the tests). A client built without writes refuses every
    command but a read, so a dry run cannot create, start, stop or delete anything."""

    def __init__(self, writes: bool, transport: Callable[[Command], object] | None = None):
        self.writes = writes
        self.transport = transport or run_gcloud

    def run(self, command: Command) -> object:
        if not (self.writes or command.reads):
            raise PermissionError(f"refused {command.show()[:120]}: this client only reads")
        return self.transport(command)


def _scoped(*args: str, project: str = PROJECT) -> tuple[str, ...]:
    return (*args, "--project", project, "--format=json", "--quiet")


def list_command(project: str = PROJECT) -> Command:
    return Command(_scoped("compute", "instances", "list", project=project), reads=True)


def describe_command(name: str, zone: str, project: str = PROJECT) -> Command:
    return Command(_scoped("compute", "instances", "describe", name, "--zone", zone, project=project), reads=True)


def region_command(region: str = REGION, project: str = PROJECT) -> Command:
    return Command(_scoped("compute", "regions", "describe", region, project=project), reads=True)


def project_command(project: str = PROJECT) -> Command:
    return Command(_scoped("compute", "project-info", "describe", project=project), reads=True)


def preemptions_command(project: str = PROJECT) -> Command:
    return Command(_scoped("compute", "operations", "list", "--filter",
                           "operationType=compute.instances.preempted", project=project), reads=True)


def stop_command(name: str, zone: str, project: str = PROJECT) -> Command:
    return Command(_scoped("compute", "instances", "stop", name, "--zone", zone, project=project), reads=False)


def delete_command(name: str, zone: str, project: str = PROJECT) -> Command:
    return Command(_scoped("compute", "instances", "delete", name, "--zone", zone, "--delete-disks=all",
                           project=project), reads=False)


def public_key(path: Path | None = None) -> str:
    """The key's type and body alone (a comment may hold a comma, which gcloud's --metadata splits on)."""
    path = path or SSH_PUBLIC_KEY
    parts = path.read_text().split()
    if len(parts) < 2 or not re.fullmatch(r"ssh-(ed25519|rsa)|ecdsa-sha2-nistp\d+", parts[0]) \
            or not re.fullmatch(r"[A-Za-z0-9+/=]+", parts[1]):
        raise ValueError(f"{path} is not one ssh public key")
    return f"{parts[0]} {parts[1]}"


def create_command(name: str, zone: str, machine: str, launch: str, key: str, project: str = PROJECT,
                   max_run_hours: int = MAX_RUN_HOURS, startup_script: Path = STARTUP_SCRIPT) -> Command:
    """The rent: a Spot VM that stops (keeping its disk) when preempted or past max_run_hours, the Ubuntu image, its
    boot disk deleted with it, no service account, the fleet's labels, root's key and the startup script. Secure Boot
    stays off, gcloud's default, so box_kernel.sh may kexec a kernel."""
    if not NAME.match(name):
        raise ValueError(f"{name!r} is no instance name: lowercase letters, digits and hyphens, 63 at most")
    return Command(_scoped(
        "compute", "instances", "create", name, "--zone", zone, "--machine-type", machine,
        "--provisioning-model=SPOT", "--instance-termination-action=STOP", f"--max-run-duration={max_run_hours}h",
        "--image-family", IMAGE_FAMILY, "--image-project", IMAGE_PROJECT,
        f"--boot-disk-size={DISK_GB}GB", f"--boot-disk-type={DISK_TYPE}", "--boot-disk-auto-delete",
        "--no-service-account", "--no-scopes",
        f"--labels={FLEET_LABEL}=spar-screen,spar-launch={launch}",
        f"--metadata=enable-oslogin=FALSE,block-project-ssh-keys=TRUE,spar-root-key={key}",
        f"--metadata-from-file=startup-script={startup_script}", project=project), reads=False)


def shape(machine: str) -> tuple[int, float]:
    """A machine type's vCPUs and GiB of RAM: <family>-<kind>-<vCPUs>, or <family>-custom-<vCPUs>-<MiB>. ValueError for
    a type outside the families priced here."""
    custom = re.fullmatch(r"([a-z0-9]+)-custom-(\d+)-(\d+)", machine)
    if custom and custom.group(1) in SPOT:
        return int(custom.group(2)), int(custom.group(3)) / 1024
    named = re.fullmatch(r"([a-z0-9]+)-(standard|highcpu|highmem)-(\d+)", machine)
    if not named or (named.group(1), named.group(2)) not in GB_PER_VCPU:
        raise ValueError(f"{machine}: not a machine type of {', '.join(sorted(SPOT))} priced here")
    vcpus = int(named.group(3))
    return vcpus, float(vcpus * GB_PER_VCPU[(named.group(1), named.group(2))])


def family(machine: str) -> str:
    return machine.split("-", 1)[0]


def machine_for(floor: tuple[int, int], family_name: str = MACHINE_FAMILY, kind: str = MACHINE_KIND) -> str:
    """The smallest machine of the family and kind with the floor's vCPUs and GB of RAM."""
    cores, ram_gb = floor
    for size in SIZES[family_name]:
        machine = f"{family_name}-{kind}-{size}"
        vcpus, gb = shape(machine)
        if vcpus >= cores and gb >= ram_gb:
            return machine
    raise ValueError(f"no {family_name}-{kind} machine holds {cores} vCPUs and {ram_gb} GB")


def disk_hourly(disk_gb: float = DISK_GB, disk_type: str = DISK_TYPE) -> float:
    return disk_gb * DISK_MONTH[disk_type] / HOURS_PER_MONTH


def hourly(machine: str, spot: bool = True, running: bool = True, disk_gb: float = DISK_GB,
           disk_type: str = DISK_TYPE) -> float:
    """What a box bills per hour: running, its cores, RAM, disk and external IP; stopped, its disk alone."""
    if not running:
        return disk_hourly(disk_gb, disk_type)
    vcpus, gb = shape(machine)
    per_vcpu, per_gb = (SPOT if spot else ON_DEMAND)[family(machine)]
    return vcpus * per_vcpu + gb * per_gb + disk_hourly(disk_gb, disk_type) + EXTERNAL_IP[spot]


def last(url: str | None) -> str:
    """The last part of a resource URL (zones/us-central1-a -> us-central1-a)."""
    return (url or "").rsplit("/", 1)[-1]


def epoch(stamp: str | None) -> float | None:
    try:
        return datetime.fromisoformat(stamp).timestamp() if stamp else None
    except ValueError:
        return None


def external_ip(instance: dict) -> str | None:
    for interface in instance.get("networkInterfaces") or []:
        for config in interface.get("accessConfigs") or []:
            if config.get("natIP"):
                return config["natIP"]
    return None


def row(instance: dict) -> dict:
    """One instance as the fleet reads it: id (the numeric id), label (the name), zone, status, machine type, Spot or
    not, external IP, start (epoch), stopped, and what it bills per hour (dph_total; the disk alone when stopped). A
    running machine type outside the priced families (a GPU machine, say) bills UNPRICED_DPH, an upper bound, and
    says so in price_unknown."""
    machine = last(instance.get("machineType"))
    spot = ((instance.get("scheduling") or {}).get("provisioningModel") or "") == "SPOT"
    status = instance.get("status") or "?"
    stopped = status in STOPPED
    disk_gb = sum(float(disk.get("diskSizeGb") or 0) for disk in instance.get("disks") or [])
    price_unknown = False
    try:
        dph = hourly(machine, spot=spot, running=not stopped, disk_gb=disk_gb)
    except (ValueError, KeyError):
        price_unknown = not stopped
        dph = disk_hourly(disk_gb, "pd-ssd") + (0 if stopped else UNPRICED_DPH)
    return {"id": int(instance["id"]), "label": instance.get("name") or "", "name": instance.get("name") or "",
            "zone": last(instance.get("zone")), "status": status, "machine_type": machine, "spot": spot,
            "ip": external_ip(instance), "labels": instance.get("labels") or {},
            "start_date": epoch(instance.get("lastStartTimestamp") or instance.get("creationTimestamp")),
            "stopped": stopped, "dph_total": round(dph, 4), "price_unknown": price_unknown}


def list_instances(gc: Gcloud, project: str = PROJECT) -> list[dict]:
    """Every instance of the project, in every zone, as rows."""
    return [row(instance) for instance in gc.run(list_command(project)) or []]


def describe(gc: Gcloud, name: str, zone: str, project: str = PROJECT) -> dict | None:
    """One instance as a row, None when the project holds no instance of that name in that zone."""
    try:
        return row(gc.run(describe_command(name, zone, project)))
    except GcloudError as error:
        if error.not_found:
            return None
        raise


def preempted(gc: Gcloud, project: str = PROJECT) -> dict[int, str]:
    """When Compute Engine last preempted each instance, by numeric id: its preemption operations."""
    out: dict[int, str] = {}
    for operation in gc.run(preemptions_command(project)) or []:
        target = operation.get("targetId")
        if target:
            out[int(target)] = max(out.get(int(target), ""), operation.get("insertTime") or "")
    return out


def ssh_endpoint(row_: dict) -> dict | None:
    """Direct ssh at the external IP; a GCP box has no proxy."""
    return {"direct": {"host": row_["ip"], "port": 22}, "proxy": None} if row_.get("ip") else None


def quotas(gc: Gcloud, region: str = REGION, project: str = PROJECT) -> dict[str, tuple[float, float]]:
    """The region's quotas and the project's CPUS_ALL_REGIONS: metric -> (limit, usage)."""
    out = {q["metric"]: (float(q["limit"]), float(q["usage"]))
           for q in (gc.run(region_command(region, project)) or {}).get("quotas") or []}
    for q in (gc.run(project_command(project)) or {}).get("quotas") or []:
        if q["metric"] == "CPUS_ALL_REGIONS":
            out["CPUS_ALL_REGIONS"] = (float(q["limit"]), float(q["usage"]))
    return out


def quota_problems(held: dict[str, tuple[float, float]], machines: list[str]) -> list[str]:
    """Why the region cannot take these boxes now: vCPUs (all, the family's and every region's), the SSD-backed disk
    GB pd-balanced draws on, and the external IPs. A metric the region does not report is not checked."""
    vcpus = sum(shape(machine)[0] for machine in machines)
    need: dict[str, float] = {"CPUS": vcpus, "CPUS_ALL_REGIONS": vcpus, "IN_USE_ADDRESSES": len(machines),
                              ("SSD_TOTAL_GB" if DISK_TYPE in ("pd-balanced", "pd-ssd") else "DISKS_TOTAL_GB"):
                                  DISK_GB * len(machines)}
    for machine in machines:
        metric = f"{family(machine).upper()}_CPUS"
        need[metric] = need.get(metric, 0) + shape(machine)[0]
    problems = []
    for metric, amount in need.items():
        if metric in held and held[metric][1] + amount > held[metric][0]:
            limit, usage = held[metric]
            problems.append(f"quota {metric}: {usage:g} in use of {limit:g}, and these boxes need {amount:g} more")
    return problems
