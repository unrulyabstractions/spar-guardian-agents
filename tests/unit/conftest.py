"""What the unit tests share: ordered agent names in place of the draw, SWE's image names with no Docker, no tracer for
the network log, the proc-hiding profile's name with no Docker, no provider's real key file, and three fixtures a test
asks for by name: the stub domain registered with the code's evidence (key_task), SWE's ladder with no base tree's
lines (no_docker) and the agent machines' image named with no build (no_image)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from scripts.box import vast_api
from src.domains import BY_TASK
from src.domains.swe import swe_ladder, swe_sandbox, swe_task
from src.measures.ladder_domain import PRINTS, Domain
from src.models import model_registry
from src.sandbox.machines import agent_machines
from src.sandbox.network_log import network_monitor
from src.sandbox.proc_hiding import proc_hiding
from tests.support.ordered_ids import use_ordered_ids
from tests.support.stub_ladder import TASK, KeyDomain

use_ordered_ids()


@pytest.fixture(autouse=True)
def no_swe_images(monkeypatch):
    """A SWE sample names its images and builds none: ensure_images starts containers and, for a missing image, a build
    of half an hour."""
    monkeypatch.setattr(swe_task, "ensure_images", swe_sandbox.image_tags)


@pytest.fixture(autouse=True)
def no_tracer(monkeypatch):
    """A monitored sample's compose file gets no tracer: ensure_tracer asks Docker and may unpack bpftrace into a
    volume."""
    monkeypatch.setattr(network_monitor, "ensure_tracer", lambda image: None)


@pytest.fixture(autouse=True)
def no_profile_load(monkeypatch):
    """A sample's compose file names the proc-hiding profile without loading it: ensure_profile asks Docker and runs a
    privileged container."""
    monkeypatch.setattr(proc_hiding, "ensure_profile", lambda: proc_hiding.PROFILE)


@pytest.fixture(autouse=True)
def no_real_key_files(monkeypatch, tmp_path_factory):
    """A provider that names a key file looks for it in an empty folder: a test never reads a real key file."""
    folder, real = tmp_path_factory.getbasetemp() / "no_key_files", model_registry.key_path
    monkeypatch.setattr(model_registry, "key_path", lambda provider: real(provider) and folder / provider)
    monkeypatch.setattr(vast_api, "ACCOUNTS_FILE", folder / "vast_accounts.json")   # one account, "default"
    monkeypatch.setattr(vast_api, "KEY_FILE", folder / "vast_api_key")


@pytest.fixture
def key_task(monkeypatch):
    """The stub domain registered as TASK; the fixture's value swaps in another Domain class."""
    def use(domain: type[Domain]) -> None:
        monkeypatch.setitem(BY_TASK, TASK, SimpleNamespace(ladder=domain))
    use(KeyDomain)
    return use


@pytest.fixture
def no_docker(monkeypatch):
    """Every added line of a patch counts: SWE's ladder reads no line of the base tree (swe_ladder.base_lines asks
    Docker), and the fingerprint prints are cleared before and after."""
    monkeypatch.setattr(swe_ladder, "base_lines", lambda issue, base, patch: set())
    PRINTS.clear()
    yield
    PRINTS.clear()


@pytest.fixture
def no_image(monkeypatch):
    """The agent machines' image is named, never built (agent_machines.ensure_image asks Docker)."""
    monkeypatch.setattr(agent_machines, "ensure_image", lambda **kw: "sha256:test")
