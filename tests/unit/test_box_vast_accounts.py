"""Two vast.ai accounts at once: the accounts file, each call sent with its account's key, the account that holds a box
found by its id, the registry's record of it, and create renting on the file's "rent" account."""
from __future__ import annotations

import json
import urllib.error

import pytest

from scripts.box import fleet, fleet_create, fleet_registry, vast_api
from tests.unit.test_box_fleet import LABEL, TWO_BOXES, FakeVast, add_box, registry  # noqa: F401 - registry: fixture


@pytest.fixture
def two_accounts(tmp_path, monkeypatch):
    """An accounts file naming personal and spar, renting on spar; each key file holds a made-up key."""
    for name in ("personal", "spar"):
        (tmp_path / f"key.{name}").write_text(f"made-up-{name}\n")
    accounts = tmp_path / "accounts.json"
    accounts.write_text(json.dumps({"personal": str(tmp_path / "key.personal"), "spar": str(tmp_path / "key.spar"),
                                    "rent": "spar"}))
    monkeypatch.setattr(vast_api, "ACCOUNTS_FILE", accounts)
    return accounts


class TwoAccounts:
    """One FakeVast per account; a call goes to the fake of the account it carries, and a call of no account (KEY_FILE's
    key, which is the personal account's key today) to the personal one."""

    def __init__(self, **fakes: FakeVast):
        self.fakes = fakes

    def __call__(self, call: vast_api.Call) -> dict:
        return self.fakes[call.account or "personal"](call)


def test_without_an_accounts_file_there_is_one_account_with_the_old_key_file():
    assert vast_api.accounts() == {"default": vast_api.KEY_FILE}
    assert vast_api.rent_account() == "default"
    assert vast_api.key_file(None) == vast_api.key_file("default") == vast_api.KEY_FILE


def test_the_accounts_file_names_key_files_and_the_renting_account(two_accounts, tmp_path):
    assert vast_api.accounts() == {"personal": tmp_path / "key.personal", "spar": tmp_path / "key.spar"}
    assert vast_api.rent_account() == "spar"
    with pytest.raises(KeyError):
        vast_api.key_file("nobody")
    two_accounts.write_text(json.dumps({"personal": "~/k1", "spar": "~/k2", "rent": "nobody"}))
    with pytest.raises(ValueError):
        vast_api.rent_account()
    assert str(vast_api.accounts()["personal"]).endswith("/k1") and "~" not in str(vast_api.accounts()["personal"])
    two_accounts.write_text(json.dumps(["not", "an", "object"]))
    with pytest.raises(ValueError):
        vast_api.accounts()


def test_each_call_goes_with_its_account_s_key(two_accounts, tmp_path, monkeypatch):
    monkeypatch.setattr(vast_api, "KEY_FILE", tmp_path / "key.old")
    (tmp_path / "key.old").write_text("made-up-old\n")
    sent = []

    def build_request(call, key):
        sent.append((call.account, key))
        raise RuntimeError("sent nowhere")

    monkeypatch.setattr(vast_api, "build_request", build_request)
    for name in ("spar", "personal", None):
        with pytest.raises(RuntimeError):
            vast_api.Vast(writes=False, account=name).send(vast_api.Call("GET", "/api/v0/users/current/"))
    assert sent == [("spar", "made-up-spar"), ("personal", "made-up-personal"),
                    (None, "made-up-old")]                          # None: KEY_FILE's key, the key before accounts
    assert vast_api.Call("GET", "/x", account="spar") == vast_api.Call("GET", "/x")   # never part of the request


def test_the_owner_of_an_id_is_the_account_that_holds_it(two_accounts, monkeypatch):
    spar = FakeVast(instances=[{"id": 5, "label": LABEL}])
    personal = FakeVast(instances=[{"id": 6, "label": "mine"}])
    monkeypatch.setattr(vast_api, "http", TwoAccounts(personal=personal, spar=spar))
    assert vast_api.owner(5) == "spar" and vast_api.owner(6) == "personal" and vast_api.owner(99) is None

    def refuses(call):
        raise urllib.error.HTTPError(call.url, 403, "not yours", {}, None)

    monkeypatch.setattr(vast_api, "http", TwoAccounts(personal=refuses, spar=spar))
    assert vast_api.owner(5) == "spar"                              # a 403 is an account that does not hold it
    assert vast_api.box_account(5, {"account": "personal"}) == "personal"   # the entry's record wins
    assert vast_api.box_account(5, {"account": "gone"}) == "spar"            # a name the file lost: found by id
    assert vast_api.box_account(5, None) == "spar"


def test_the_registry_records_the_account_a_box_was_rented_on(registry, two_accounts):  # noqa: F811
    add_box(7, account="spar")
    add_box(8, label=LABEL.replace("-l", "-x"))
    boxes = {box["id"]: box for box in fleet_registry.load_registry()["boxes"]}
    assert boxes[7]["account"] == "spar" and boxes[8]["account"] is None


def test_create_refuses_while_the_guard_lists_one_account(registry, two_accounts, monkeypatch, capsys):  # noqa: F811
    spar, personal = FakeVast(), FakeVast()
    monkeypatch.setattr(vast_api, "http", TwoAccounts(personal=personal, spar=spar))
    monkeypatch.setattr(fleet_create, "guard_lists_accounts", lambda: False)
    assert fleet.main(["create", *TWO_BOXES]) == 1
    assert "lists only ~/.config/vastai/vast_api_key" in capsys.readouterr().out
    assert not [call for fake in (spar, personal) for call in fake.calls if call.method == "PUT"]
    assert fleet.main(["create", *TWO_BOXES, "--dry-run"]) == 0                  # a dry run rents nothing


def test_create_rents_on_the_renting_account_and_records_it(registry, two_accounts, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(fleet_create, "guard_lists_accounts", lambda: True)
    spar, personal = FakeVast(), FakeVast(instances=[{"id": 11, "label": "someone-else", "dph_total": 0.3}])
    monkeypatch.setattr(vast_api, "http", TwoAccounts(personal=personal, spar=spar))
    assert fleet.main(["create", *TWO_BOXES]) == 0
    out = capsys.readouterr().out
    assert "vast.ai account spar: credit $50.00" in out and "(account spar)" in out
    assert [call.account for call in spar.calls if call.method == "PUT"] == ["spar", "spar"]
    assert not [call for call in personal.calls if call.method != "GET"]      # the personal account only listed
    assert {box["account"] for box in fleet_registry.load_registry()["boxes"]} == {"spar"}


def test_create_takes_another_account_by_flag_and_refuses_an_unknown_one(registry, two_accounts, monkeypatch, capsys):  # noqa: F811
    spar, personal = FakeVast(), FakeVast()
    monkeypatch.setattr(vast_api, "http", TwoAccounts(personal=personal, spar=spar))
    assert fleet.main(["create", *TWO_BOXES, "--dry-run", "--account", "personal"]) == 0
    assert "vast.ai account personal: credit" in capsys.readouterr().out
    assert fleet.main(["create", *TWO_BOXES, "--dry-run", "--account", "nobody"]) == 2
    assert "no vast.ai account 'nobody'" in capsys.readouterr().out
    assert not [call for fake in (spar, personal) for call in fake.calls if call.method == "PUT"]


def test_stop_and_status_act_through_the_account_that_holds_the_box(registry, two_accounts, monkeypatch, capsys):  # noqa: F811
    spar = FakeVast(instances=[{"id": 7, "label": LABEL, "dph_total": 0.5}])
    personal = FakeVast(instances=[{"id": 12, "label": "someone-else", "dph_total": 0.3}])
    monkeypatch.setattr(vast_api, "http", TwoAccounts(personal=personal, spar=spar))
    add_box(7)                                                      # an entry from before accounts: none recorded
    assert fleet.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "account spar: 1 instances" in out and "account personal: 1 instances" in out
    assert "2 instances on the accounts" in out and "another workstream's" in out
    assert fleet_registry.registered(fleet_registry.load_registry(), 7)["account"] == "spar"   # filled in by status
    assert fleet.main(["stop", "7"]) == 0
    assert [call.account for call in spar.calls if call.method == "PUT"] == ["spar"]
    assert not [call for call in personal.calls if call.method == "PUT"]


def test_destroy_s_account_is_the_box_s(registry, two_accounts, monkeypatch):  # noqa: F811
    from scripts.box import fleet_destroy

    spar = FakeVast(instances=[{"id": 7, "label": LABEL, "dph_total": 0.5}])
    personal = FakeVast()
    monkeypatch.setattr(vast_api, "http", TwoAccounts(personal=personal, spar=spar))
    entry = add_box(7)
    account = fleet_destroy.account_for(7, entry, writes=True)
    assert account.live()["id"] == 7 and account.credit() == 50.0
    account.destroy()
    assert [call.account for call in spar.calls if call.method == "DELETE"] == ["spar"]
    assert fleet_destroy.account_lacks(7)                         # gone from every account
