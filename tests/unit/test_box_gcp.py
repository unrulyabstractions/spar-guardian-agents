"""The GCP side of the fleet with a stand-in gcloud: the Spot create, its dry run, the zones, the quotas, the audit,
status and its ssh config, a preempted box, the destroy and the stop; and the guard's adapters for provider gcp. No
gcloud runs and nothing is rented."""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

import pytest

from scripts.box import fleet, fleet_create, fleet_destroy, fleet_layout, fleet_registry, gcp_api, gcp_fleet, vast_api
from scripts.box.fleet_layout import ROOT
from scripts.study import run_study
from tests.unit.test_box_fleet import ASSIGNMENT, BOX, LAUNCH, PIN, PLAN, FakeVast, fresh_marker, working_copy

TWO_BOXES = ("create", "--provider", "gcp", "--plan", str(PLAN), "--boxes", "2")
KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFakeKeyForTheTestsOnly0000000000000000000"
GCP_ID = 4_711_000_000_000_000_007
LABEL = f"spar-screen-{BOX.name}-{LAUNCH}"


def instance(id_: int, name: str, status: str = "RUNNING", zone: str = "us-central1-a",
             machine: str = "c2d-standard-32", ip: str | None = "34.10.20.30") -> dict:
    """An instance as `gcloud compute instances list --format=json` prints it, cut to the fields the fleet reads."""
    base = "https://www.googleapis.com/compute/v1/projects/p"
    return {"id": str(id_), "name": name, "zone": f"{base}/zones/{zone}", "status": status,
            "machineType": f"{base}/zones/{zone}/machineTypes/{machine}",
            "scheduling": {"provisioningModel": "SPOT", "instanceTerminationAction": "STOP"},
            "networkInterfaces": [{"accessConfigs": [{"natIP": ip}] if ip else []}],
            "disks": [{"diskSizeGb": "200"}], "labels": {"spar-fleet": "spar-screen"},
            "creationTimestamp": "2026-12-02T05:00:00.000-08:00"}


def quota(metric: str, limit: float, usage: float = 0.0) -> dict:
    return {"metric": metric, "limit": limit, "usage": usage}


class FakeGcloud:
    """gcloud's replies for the commands the fleet runs; every command is recorded. A zone in no_capacity answers a
    create with Compute Engine's stockout; fail_create raises after the instance exists (a timeout, say)."""

    def __init__(self, instances=(), no_capacity=(), fail_create=None, quotas=None, preemptions=()):
        self.instances, self.commands, self.next_id = list(instances), [], GCP_ID
        self.no_capacity, self.fail_create, self.preemptions = set(no_capacity), fail_create, list(preemptions)
        self.quotas = quotas if quotas is not None else [quota("CPUS", 200), quota("C2D_CPUS", 100),
                                                         quota("SSD_TOTAL_GB", 500), quota("IN_USE_ADDRESSES", 8)]

    def __call__(self, command: gcp_api.Command):
        self.commands.append(command)
        args = list(command.args)
        verb = " ".join(args[:3])
        assert args[args.index("--project") + 1] == gcp_api.PROJECT, "every command names the fleet's project"
        if verb == "compute instances list":
            return [dict(i) for i in self.instances]
        if verb == "compute regions describe":
            return {"quotas": self.quotas}
        if verb == "compute project-info describe":
            return {"quotas": [quota("CPUS_ALL_REGIONS", 256)]}
        if verb == "compute operations list":
            return self.preemptions
        name, zone = args[3], args[args.index("--zone") + 1]
        found = next((i for i in self.instances if i["name"] == name and i["zone"].endswith(zone)), None)
        if verb == "compute instances create":
            if zone in self.no_capacity:
                raise gcp_api.GcloudError(command, 1, "ERROR: (gcloud.compute.instances.create) Could not create: "
                                                      "ZONE_RESOURCE_POOL_EXHAUSTED: The zone does not have enough "
                                                      "resources available to fulfill the request.")
            self.next_id += 1
            made = instance(self.next_id, name, zone=zone, machine=args[args.index("--machine-type") + 1])
            self.instances.append(made)
            if self.fail_create:
                raise gcp_api.GcloudError(command, 1, self.fail_create)
            return [made]
        if found is None:
            raise gcp_api.GcloudError(command, 1, f"ERROR: The resource 'projects/p/zones/{zone}/instances/{name}' "
                                                  f"was not found")
        if verb == "compute instances describe":
            return dict(found)
        if verb == "compute instances delete":
            self.instances.remove(found)
            return None
        if verb == "compute instances stop":
            found["status"] = "TERMINATED"
            return [found]
        raise AssertionError(f"unexpected command {command.show()}")

    def writes(self) -> list[str]:
        return [c.show() for c in self.commands if not c.reads]


@pytest.fixture
def gcloud(tmp_path, monkeypatch):
    """The registry and box folders in tmp_path as test_box_fleet's registry fixture sets them, a stand-in gcloud, a
    public key, and a guard that watches gcp."""
    monkeypatch.setattr(fleet_registry, "REGISTRY", tmp_path / "runs" / "boxes.json")
    monkeypatch.setattr(fleet_registry, "BOXES", tmp_path / "boxes")
    monkeypatch.setattr(fleet_destroy.box_capture, "BOXES", tmp_path / "boxes")
    monkeypatch.setattr(fleet_registry, "fleet_pin", lambda commit="HEAD": dict(PIN))
    monkeypatch.setattr(fleet_create, "guard_alive", lambda: True)   # the cloud box guard's daemon, never the real one
    monkeypatch.setattr(run_study, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(run_study, "LOGS", tmp_path / "logs")
    monkeypatch.setattr(run_study.HOST, "process_lines", list)
    monkeypatch.setattr(fleet_layout, "committed", working_copy, raising=False)
    key = tmp_path / "id_ed25519.pub"
    key.write_text(KEY + " someone@a-mac, with a comma\n")
    monkeypatch.setattr(gcp_api, "SSH_PUBLIC_KEY", key)
    monkeypatch.setattr(fleet_create, "guard_watches", lambda provider: True)
    fake = FakeGcloud()
    monkeypatch.setattr(gcp_api, "run_gcloud", fake)
    return fake


def add_gcp_box(instance_id=GCP_ID, label=LABEL, zone="us-central1-a", **fields) -> dict:
    if not fleet_registry.launch_dir(LAUNCH).exists():
        fleet_registry.write_launch(LAUNCH, dict(PIN))
    entry = gcp_fleet.gcp_entry(instance_id, label, ASSIGNMENT, BOX, LAUNCH, PIN["commit"], "c2d-standard-32", zone)
    fleet_registry.register(entry | fields)
    return entry


# ---- prices, shapes and the request ----

def test_machines_take_the_smallest_shape_that_holds_the_floor_at_catalog_prices():
    assert gcp_api.shape("c2d-standard-32") == (32, 128.0) and gcp_api.shape("c2d-highcpu-32") == (32, 64.0)
    assert gcp_api.shape("n2d-custom-8-16384") == (8, 16.0)
    with pytest.raises(ValueError):
        gcp_api.shape("a3-highgpu-8g")
    assert gcp_api.machine_for(fleet_layout.floor_of(["swe"])) == "c2d-standard-32"
    assert gcp_api.machine_for(fleet_layout.floor_of(["creative_writing"])) == "c2d-standard-16"
    disk = 200 * 0.10 / 730
    assert gcp_api.hourly("c2d-standard-32") == pytest.approx(32 * 0.01415 + 128 * 0.001895 + disk + 0.0025)
    assert gcp_api.hourly("c2d-standard-32", running=False) == pytest.approx(disk)
    assert gcp_api.hourly("c2d-standard-32", spot=False) > 2 * gcp_api.hourly("c2d-standard-32") - 0.1


def test_a_preempted_instance_reads_as_stopped_and_bills_its_disk_alone():
    row = gcp_api.row(instance(GCP_ID, LABEL, status="TERMINATED", ip=None))
    assert row["id"] == GCP_ID and row["label"] == LABEL and row["zone"] == "us-central1-a"
    assert row["stopped"] and row["dph_total"] == pytest.approx(200 * 0.10 / 730, abs=1e-4)
    assert gcp_api.ssh_endpoint(row) is None
    running = gcp_api.row(instance(GCP_ID, LABEL))
    assert not running["stopped"] and running["dph_total"] == pytest.approx(gcp_api.hourly("c2d-standard-32"),
                                                                             abs=1e-4)
    assert gcp_api.ssh_endpoint(running) == {"direct": {"host": "34.10.20.30", "port": 22}, "proxy": None}
    stopping = gcp_api.row(instance(GCP_ID, LABEL, status="STOPPING"))
    assert not stopping["stopped"]                                       # STOPPING still bills in full
    odd = gcp_api.row(instance(GCP_ID, LABEL, machine="a3-highgpu-8g"))
    assert odd["price_unknown"] and odd["dph_total"] >= gcp_api.UNPRICED_DPH   # an unpriced type: an upper bound


def test_a_client_without_writes_refuses_create_stop_and_delete():
    fake = FakeGcloud()
    gc = gcp_api.Gcloud(writes=False, transport=fake)
    for command in (gcp_api.create_command(LABEL, "us-central1-a", "c2d-standard-32", LAUNCH, KEY),
                    gcp_api.stop_command(LABEL, "us-central1-a"), gcp_api.delete_command(LABEL, "us-central1-a")):
        with pytest.raises(PermissionError):
            gc.run(command)
    assert fake.commands == []
    assert gc.run(gcp_api.list_command()) == []


def test_the_create_is_a_spot_vm_that_stops_and_keeps_its_disk_with_root_s_key_and_no_service_account(tmp_path):
    args = gcp_api.create_command(LABEL, "us-central1-b", "c2d-standard-32", LAUNCH, KEY).args
    for flag in ("--provisioning-model=SPOT", "--instance-termination-action=STOP", "--max-run-duration=48h",
                 "--boot-disk-size=200GB", "--boot-disk-type=pd-balanced", "--boot-disk-auto-delete",
                 "--no-service-account", "--no-scopes", f"--labels=spar-fleet=spar-screen,spar-launch={LAUNCH}",
                 f"--metadata=enable-oslogin=FALSE,block-project-ssh-keys=TRUE,spar-root-key={KEY}",
                 f"--metadata-from-file=startup-script={gcp_api.STARTUP_SCRIPT}"):
        assert flag in args, flag
    assert args[:4] == ("compute", "instances", "create", LABEL) and "ubuntu-2404-lts-amd64" in args
    with pytest.raises(ValueError):
        gcp_api.create_command("Spar_Screen", "us-central1-a", "c2d-standard-32", LAUNCH, KEY)
    key = tmp_path / "k.pub"
    key.write_text(KEY + " me@mac,with,commas\n")
    assert gcp_api.public_key(key) == KEY
    key.write_text("not a key\n")
    with pytest.raises(ValueError):
        gcp_api.public_key(key)


def test_the_startup_script_gives_root_the_metadata_key_alone():
    text = gcp_api.STARTUP_SCRIPT.read_text()
    assert "instance/attributes/spar-root-key" in text and "/root/.ssh/authorized_keys" in text
    assert "PermitRootLogin prohibit-password" in text and os.access(gcp_api.STARTUP_SCRIPT, os.X_OK)
    assert subprocess.run(["bash", "-n", str(gcp_api.STARTUP_SCRIPT)]).returncode == 0


def test_quotas_refuse_boxes_the_region_cannot_take():
    held = {"CPUS": (200, 0), "C2D_CPUS": (100, 80), "SSD_TOTAL_GB": (500, 400), "IN_USE_ADDRESSES": (8, 0)}
    problems = gcp_api.quota_problems(held, ["c2d-standard-32"])
    assert sorted(problem.split(":")[0] for problem in problems) == ["quota C2D_CPUS", "quota SSD_TOTAL_GB"]
    assert gcp_api.quota_problems({"CPUS": (200, 0)}, ["c2d-standard-32"] * 6) == []
    assert gcp_api.quota_problems({"CPUS": (200, 0)}, ["c2d-standard-32"] * 7) == [
        "quota CPUS: 0 in use of 200, and these boxes need 224 more"]


# ---- create ----

def test_the_gcp_dry_run_prints_each_create_and_sends_none(gcloud, capsys):
    assert fleet.main([*TWO_BOXES, "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert out.count("would send: gcloud compute instances create spar-screen-") == 2
    assert "--provisioning-model=SPOT" in out and "== dry run: 2 of 2 creates printed, none sent" in out
    assert gcloud.writes() == [] and not fleet_registry.REGISTRY.exists()
    assert not list(fleet_registry.BOXES.glob("launch-*"))               # a dry run pins nothing


def test_create_registers_each_gcp_box_under_its_numeric_id_and_passes_its_audit(gcloud, capsys):
    assert fleet.main(list(TWO_BOXES)) == 0
    out = capsys.readouterr().out
    boxes = json.loads(fleet_registry.REGISTRY.read_text())["boxes"]
    assert [b["id"] for b in boxes] == [GCP_ID + 1, GCP_ID + 2] and all(b["provider"] == "gcp" for b in boxes)
    assert boxes[0]["gcp"]["zone"] == "us-central1-a" and boxes[0]["gcp"]["machine_type"] == "c2d-standard-32"
    assert boxes[0]["dph"] == pytest.approx(gcp_api.hourly("c2d-standard-32"), abs=1e-4)
    assert boxes[0]["cores"] == 32 and boxes[0]["ram_gb"] == 128.0 and boxes[0]["label"] == boxes[0]["gcp"]["name"]
    assert len(gcloud.writes()) == 2 and "== audit: 2 instances" in out and "UNREGISTERED" not in out
    assert fleet.main(["entry", str(GCP_ID + 1), "provider"]) == 0 and capsys.readouterr().out == "gcp\n"


def test_create_moves_to_the_next_zone_when_one_has_no_spot_capacity(gcloud, monkeypatch, capsys):
    gcloud.no_capacity = {"us-central1-a"}
    assert fleet.main([*TWO_BOXES, "--only", BOX.name]) == 0
    out = capsys.readouterr().out
    assert "capacity: " in out and "us-central1-a" in out
    assert json.loads(fleet_registry.REGISTRY.read_text())["boxes"][0]["gcp"]["zone"] == "us-central1-b"


def test_a_create_that_may_have_made_an_instance_stops_the_launch_and_the_audit_registers_it(gcloud, capsys):
    gcloud.fail_create = "ERROR: (gcloud.compute.instances.create) The read operation timed out"
    assert fleet.main(list(TWO_BOXES)) == 1
    out = capsys.readouterr().out
    assert "unknown: " in out and "registered by the audit" not in out           # the note, not the line
    boxes = json.loads(fleet_registry.REGISTRY.read_text())["boxes"]
    assert len(boxes) == 1 and boxes[0]["note"] == "registered by the audit" and boxes[0]["provider"] == "gcp"
    assert len(gcloud.writes()) == 1                                          # the second box was never asked for


def test_create_refuses_without_a_guard_that_watches_gcp(gcloud, monkeypatch, capsys):
    monkeypatch.setattr(fleet_create, "guard_watches", lambda provider: False)
    assert fleet.main(list(TWO_BOXES)) == 1
    assert "does not watch gcp" in capsys.readouterr().out and gcloud.commands == []


def test_create_refuses_past_the_region_s_quota_and_the_fleet_s_cap(gcloud, capsys):
    gcloud.quotas = [quota("C2D_CPUS", 100, 80)]
    assert fleet.main(list(TWO_BOXES)) == 1
    assert "refused: us-central1: quota C2D_CPUS" in capsys.readouterr().out and gcloud.writes() == []
    gcloud.quotas = []
    assert fleet.main([*TWO_BOXES, "--max-fleet-dph", "1"]) == 1
    assert "past its cap $1.00/h" in capsys.readouterr().out and gcloud.writes() == []


def test_create_refuses_a_box_the_project_holds_already(gcloud, capsys):
    gcloud.instances.append(instance(GCP_ID, f"spar-screen-{BOX.name}-l999999"))
    assert fleet.main(list(TWO_BOXES)) == 1
    assert "the project holds these boxes already" in capsys.readouterr().out and gcloud.writes() == []


# ---- status, stop and destroy ----

def test_status_writes_the_ssh_config_and_flags_a_preempted_box(gcloud, capsys):
    add_gcp_box()
    gcloud.instances.append(instance(GCP_ID, LABEL))
    assert fleet.main(["status", "--provider", "gcp"]) == 0
    config = (fleet_registry.BOXES / str(GCP_ID) / "ssh_config").read_text()
    assert "HostName 34.10.20.30" in config and "Port 22" in config and "User root" in config
    gcloud.instances[0]["status"] = "TERMINATED"
    gcloud.preemptions = [{"targetId": str(GCP_ID), "insertTime": "2026-12-02T09:00:00.000-08:00"}]
    assert fleet.main(["status", "--provider", "gcp"]) == 1
    out = capsys.readouterr().out
    assert f"!! {GCP_ID} {LABEL}: is stopped (TERMINATED, preempted at 2026-12-02T09:00" in out
    assert "gcloud compute instances start" in out


def test_status_flags_a_registered_box_the_project_lacks_and_a_stranger_spar_screen_instance(gcloud, capsys):
    add_gcp_box()
    gcloud.instances.append(instance(99, "spar-screen-someone-l0000aa"))
    gcloud.instances.append(instance(98, "lucy-dev-vm"))
    assert fleet.main(["status", "--provider", "gcp"]) == 1
    out = capsys.readouterr().out
    assert f"!! {GCP_ID} {LABEL}: registered, not in the project" in out
    assert "!! UNREGISTERED 99 spar-screen-someone-l0000aa" in out and "lucy-dev-vm" in out


def test_vast_status_leaves_gcp_boxes_alone(gcloud, monkeypatch, capsys):
    add_gcp_box()
    monkeypatch.setattr(vast_api, "http", FakeVast(instances=[]))
    assert fleet.main(["status"]) == 0
    assert "registered, not on the account" not in capsys.readouterr().out


def test_a_gcp_destroy_deletes_the_instance_and_its_disk_once_its_capture_holds(gcloud, capsys, monkeypatch):
    marker = fresh_marker(id=GCP_ID, epoch=time.time(), time="now", captured=12, excluded={}, docker_accepted=None)
    monkeypatch.setattr(fleet_destroy.box_capture, "read_marker", lambda instance_id: marker)
    monkeypatch.setattr(fleet_destroy.box_capture, "check", lambda instance_id, pull, accept_docker=None: marker)
    monkeypatch.setattr(fleet_destroy.box_capture, "snapshot", lambda instance_id: {"path": "s.tar.gz", "files": 12})
    monkeypatch.setattr(fleet_destroy, "DESTROY_WAIT_S", 0)
    add_gcp_box()
    gcloud.instances.append(instance(GCP_ID, LABEL))
    assert fleet.main(["destroy", str(GCP_ID), "--dry-run"]) == 0
    assert "dry run: would send gcloud compute instances delete" in capsys.readouterr().out
    assert gcloud.writes() == []
    assert fleet.main(["destroy", str(GCP_ID)]) == 0
    assert gcloud.writes() == [gcp_api.delete_command(LABEL, "us-central1-a").show()]
    assert "--delete-disks=all" in gcloud.writes()[0]
    assert fleet_registry.registered(fleet_registry.load_registry(), GCP_ID)["destroyed"]
    log = json.loads((fleet_registry.BOXES / "destroyed.jsonl").read_text())
    assert log["provider"] == "gcp" and log["gone_from_account"] and log["files_lost"] == 0
    assert fleet_destroy.account_lacks(GCP_ID)


def test_a_gcp_destroy_refuses_without_a_marker_or_for_another_instance_of_the_name(gcloud, capsys):
    add_gcp_box()
    gcloud.instances.append(instance(GCP_ID + 50, LABEL))                    # the name, another instance
    assert fleet.main(["destroy", str(GCP_ID)]) == 1
    out = capsys.readouterr().out
    assert "not a box of this fleet" in out and "GCP labels" in out and gcloud.writes() == []
    gcloud.instances[0]["id"] = str(GCP_ID)
    assert fleet.main(["destroy", str(GCP_ID)]) == 1
    assert "no capture marker" in capsys.readouterr().out and gcloud.writes() == []


def test_stop_sends_compute_engine_s_stop_to_a_registered_gcp_box(gcloud, capsys):
    add_gcp_box()
    gcloud.instances.append(instance(GCP_ID, LABEL))
    assert fleet.main(["stop", str(GCP_ID)]) == 0
    assert gcloud.writes() == [gcp_api.stop_command(LABEL, "us-central1-a").show()]
    assert fleet_registry.registered(fleet_registry.load_registry(), GCP_ID)["stopped"]
    assert gcp_api.row(gcloud.instances[0])["stopped"]


# ---- the guard's adapters ----

def stand_in_repo(tmp_path, boxes: list[dict]) -> tuple:
    root, bin_dir = tmp_path / "repo", tmp_path / "bin"
    for folder in (root / ".claude", root / "scripts" / "box", root / "runs", bin_dir):
        folder.mkdir(parents=True, exist_ok=True)
    for rel in (".claude/box_progress.sh", ".claude/box_teardown.sh", "scripts/box/box_probe.py"):
        (root / rel).write_bytes((ROOT / rel).read_bytes())
    (root / "runs" / "boxes.json").write_text(json.dumps({"boxes": boxes}))
    calls = tmp_path / "calls"
    (bin_dir / "uv").write_text(f'#!/bin/sh\necho "uv $*" >> {calls}\n')
    (bin_dir / "uv").chmod(0o755)
    env = os.environ | {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    return root, env, calls


def test_box_progress_takes_a_registered_gcp_box_and_refreshes_gcp_s_status(tmp_path):
    root, env, calls = stand_in_repo(tmp_path, [{"id": GCP_ID, "provider": "gcp", "destroyed": None},
                                                {"id": 7, "destroyed": None}])

    def said(provider: str, box_id) -> str:
        return subprocess.run(["bash", str(root / ".claude" / "box_progress.sh"), provider, str(box_id)], env=env,
                              capture_output=True, text=True, timeout=60).stdout.strip()

    assert said("gcp", GCP_ID) == "unreachable no-ssh-config"
    assert "status --provider gcp" in calls.read_text()
    assert said("vast", GCP_ID) == "unknown"                                 # registered under gcp, not vast
    assert said("gcp", 7) == "unknown"                                       # an entry without a provider is vast's
    assert said("azure", GCP_ID) == "unknown"
    assert said("vast", 7) == "unreachable no-ssh-config"


def test_box_progress_refreshes_a_gcp_box_s_endpoint_once_when_ssh_cannot_reach_it(tmp_path):
    """A GCP box that starts again has a new external IP: an ssh that cannot connect refreshes the ssh config once."""
    root, env, calls = stand_in_repo(tmp_path, [{"id": GCP_ID, "provider": "gcp", "destroyed": None},
                                                {"id": 7, "destroyed": None}])
    for box_id in (GCP_ID, 7):
        (root / "logs" / "boxes" / str(box_id)).mkdir(parents=True)
        (root / "logs" / "boxes" / str(box_id) / "ssh_config").write_text("Host box\n")
    ssh = Path(env["PATH"].split(os.pathsep)[0]) / "ssh"
    ssh.write_text(f'#!/bin/sh\necho "ssh" >> {calls}\nexit 255\n')
    ssh.chmod(0o755)

    def said(provider: str, box_id) -> str:
        return subprocess.run(["bash", str(root / ".claude" / "box_progress.sh"), provider, str(box_id)], env=env,
                              capture_output=True, text=True, timeout=60).stdout.strip()

    assert said("gcp", GCP_ID) == "unreachable ssh-rc-255"
    assert calls.read_text().splitlines() == ["ssh", "uv run python -m scripts.box.fleet status --provider gcp", "ssh"]
    calls.unlink()
    assert said("vast", 7) == "unreachable ssh-rc-255"
    assert calls.read_text().splitlines() == ["ssh"]                          # a vast.ai box: no refresh, as before


def test_box_teardown_refuses_a_box_registered_under_another_provider(tmp_path):
    root, env, calls = stand_in_repo(tmp_path, [{"id": 7, "destroyed": None}])
    done = subprocess.run(["bash", str(root / ".claude" / "box_teardown.sh"), "gcp", "7"], env=env,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and "is a vast box in the registry, not gcp" in done.stdout
    assert not calls.exists()
    done = subprocess.run(["bash", str(root / ".claude" / "box_teardown.sh"), "azure", "7"], env=env,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and "knows only vast.ai and GCP boxes" in done.stdout


def test_box_teardown_captures_then_destroys_a_gcp_box(tmp_path):
    root, env, calls = stand_in_repo(tmp_path, [{"id": GCP_ID, "provider": "gcp", "destroyed": None}])
    capture = root / "scripts" / "box" / "capture_check.sh"
    capture.write_text(f'#!/bin/sh\necho "capture $*" >> {calls}\necho "== the capture check passes"\n')
    capture.chmod(0o755)
    done = subprocess.run(["bash", str(root / ".claude" / "box_teardown.sh"), "gcp", str(GCP_ID)], env=env,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr
    assert calls.read_text().splitlines() == [f"capture {GCP_ID} --pull",
                                              f"uv run python -m scripts.box.fleet destroy {GCP_ID}"]


def test_the_checkout_lists_gcp_for_the_guard():
    assert set((ROOT / ".claude" / "box_providers").read_text().split()) == {"vast", "gcp"}
    assert (ROOT / ".claude" / "gcp_projects").read_text().split() == [gcp_api.PROJECT]
