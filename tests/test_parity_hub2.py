"""The parity checker between pwa/hub and pwa/hub2 (scripts/parity_hub2.py).

Runs it on the real directories, and proves on temporary copies of hub2 that it
really notices a missing screen, window, action, form or text, that an
intentional-changes entry silences exactly that, and that a stale entry fails.
"""

import json
import re
import shutil
import subprocess
import sys

import pytest

from scripts import parity_hub2 as parity

GONE = "zzz-moved"  # the name an item gets when a test "removes" it from the copy


def run(capsys, *args):
    code = parity.main([str(a) for a in args])
    return code, capsys.readouterr().out


@pytest.fixture
def new_copy(tmp_path):
    """A writable copy of hub2 to damage."""
    target = tmp_path / "hub2"
    shutil.copytree(parity.NEW_DIR, target)
    return target


def baseline():
    """The entries P3.1 made in the real ledger (it took four confirm sheets and
    some texts out of hub2 on purpose). Every test ledger starts with them, so
    an undamaged copy of hub2 is clean and a test sees only what it breaks."""
    entries = json.loads(parity.LEDGER_JSON.read_text(encoding="utf-8"))["entries"]
    return entries


@pytest.fixture
def empty_ledger(tmp_path):
    path = tmp_path / "celowe.json"
    path.write_text(json.dumps({"entries": baseline()}), encoding="utf-8")
    return path


def write_ledger(tmp_path, *entries):
    path = tmp_path / "celowe-wpisy.json"
    path.write_text(json.dumps({"entries": [*baseline(), *entries]}), encoding="utf-8")
    return path


def rename(directory, old, new=GONE, files="*.js"):
    """Remove `old` from the copy: every quoted spelling of it gets another name."""
    for path in directory.glob(files):
        text = path.read_text(encoding="utf-8")
        changed = re.sub(rf"""(['"`]){re.escape(old)}\1""", rf"\g<1>{new}\g<1>", text)
        if changed != text:
            path.write_text(changed, encoding="utf-8")


def entry(typ, name, status="usunięta celowo", **more):
    return {"type": typ, "name": name, "status": status, "proposal": "P9.9",
            "reason": "Test: zmiana celowa.", **more}


# --- the real directories --------------------------------------------------------------


def test_real_hub2_has_everything_the_old_hub_has(capsys):
    code, out = run(capsys)
    assert code == 0, out
    assert "Bez błędów" in out and "BŁĄD" not in out


def test_committed_ledger_is_up_to_date(capsys):
    code, out = run(capsys, "--check-ledger")
    assert code == 0, out


def test_command_line_entry_point_works():
    done = subprocess.run(  # noqa: S603
        [sys.executable, str(parity.ROOT / "scripts" / "parity_hub2.py"), "--check-ledger"],
        capture_output=True, text=True, check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_stale_ledger_markdown_is_detected(tmp_path, capsys):
    stale = tmp_path / "zgodnosc.md"
    stale.write_text(parity.LEDGER_MD.read_text(encoding="utf-8") + "\nRęczny dopisek.\n", encoding="utf-8")
    code, out = run(capsys, "--check-ledger", "--md", stale)
    assert code == 1 and "nieaktualny" in out
    run(capsys, "--write-ledger", "--md", stale)
    assert run(capsys, "--check-ledger", "--md", stale)[0] == 0
    assert stale.read_text(encoding="utf-8") == parity.LEDGER_MD.read_text(encoding="utf-8")


def test_inventory_is_not_empty_and_knows_known_items():
    inv = parity.build_inventory(parity.OLD_DIR)
    floors = {"route": 33, "sheet": 74, "action": 465, "form": 70, "i18n": 2350}
    for typ, floor in floors.items():
        assert len(inv[typ]) >= floor, f"{typ}: only {len(inv[typ])}"
    # Routes: the router, a bench module and a camera sub-screen.
    assert {"find", "part", "sort", "module/camera/photos", "module/battery", "settings/modules"} <= set(inv["route"])
    # Sheets and forms come from tables as well as from kind: '…' / data-form="…".
    assert {"approve-all", "find-filters", "thing", "more"} <= set(inv["sheet"])
    assert {"manual", "prop-reanalyse", "add-place-new", "series"} <= set(inv["form"])
    # Actions: a table entry, a mere data-act (the camera window) and both roles.
    assert set(inv["action"]["cat-pick"]["roles"]) == {"defined", "used"}
    assert set(inv["action"]["grid"]["roles"]) == {"used"}
    # i18n: literal, ternary, key table and computed prefix.
    assert "notfound.title" in inv["i18n"] and "add.order.arrived" in inv["i18n"]
    assert "nav.tip.find" in inv["i18n"] and "nav.*" in inv["i18n"]
    assert set(inv["i18n"]["nav.find"]["roles"]) >= {"used", "def:en", "def:pl"}


def test_every_old_file_belongs_to_a_named_screen():
    inv = parity.build_inventory(parity.OLD_DIR)
    stray = {i["module"] for t in parity.TYPES for i in inv[t].values() if parity.group_of(i) == parity.GROUP_OTHER}
    assert not stray, stray


def test_json_dump_is_valid(capsys):
    code, out = run(capsys, "--json")
    data = json.loads(out)
    assert code == 0 and data["errors"] == [] and len(data["old"]["action"]) >= 465


# --- failure detection on damaged copies ----------------------------------------------------


@pytest.mark.parametrize(
    ("typ", "name", "files"),
    [
        ("action", "cat-pick", "*.js"),  # table entries and data-act uses
        ("sheet", "approve-all", "*.js"),  # table entry and the kind: '…' that opens it
        ("form", "prop-reanalyse", "*.js"),  # table entry and data-form
        ("route", "sort", "hub.js"),  # the router and the screen switch
        ("i18n", "notfound.title", "*.js"),  # the use in the code...
    ],
)
def test_a_removed_item_fails_with_its_name(typ, name, files, new_copy, empty_ledger, capsys):
    rename(new_copy, name, files=files)
    if typ == "i18n":  # ...and its texts in both languages
        rename(new_copy / "i18n", name, files="*.json")
    code, out = run(capsys, "--new", new_copy, "--ledger", empty_ledger)
    assert code == 1, out
    assert f"[{typ}] {name} —" in out, out


def test_a_text_removed_only_from_the_json_fails(new_copy, empty_ledger, capsys):
    path = new_copy / "i18n" / "pl.json"
    texts = json.loads(path.read_text(encoding="utf-8"))
    del texts["nav.history"]
    path.write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
    code, out = run(capsys, "--new", new_copy, "--ledger", empty_ledger)
    assert code == 1 and "nav.history" in out and "pl.json" in out


def test_a_window_that_is_no_longer_opened_fails(new_copy, empty_ledger, capsys):
    # The table entry stays, but nothing opens the window any more.
    text = (new_copy / "add.js").read_text(encoding="utf-8")
    assert "{kind: 'approve-all'}" in text
    (new_copy / "add.js").write_text(text.replace("{kind: 'approve-all'}", "null"), encoding="utf-8")
    code, out = run(capsys, "--new", new_copy, "--ledger", empty_ledger)
    assert code == 1 and "approve-all" in out and "nigdzie otwierane" in out


@pytest.mark.parametrize(
    ("typ", "name", "files"),
    [("action", "cat-pick", "*.js"), ("sheet", "approve-all", "*.js"),
     ("form", "prop-reanalyse", "*.js"), ("route", "sort", "hub.js")],
)
def test_an_intentional_entry_silences_exactly_that_removal(typ, name, files, new_copy, tmp_path, capsys):
    rename(new_copy, name, files=files)
    ledger = write_ledger(tmp_path, entry(typ, name))
    code, out = run(capsys, "--new", new_copy, "--ledger", ledger)
    assert code == 0, out
    # a renamed item: "changed on purpose" with replaced_by pointing at the new name
    ledger = write_ledger(tmp_path, entry(typ, name, "zmieniona celowo", replaced_by=GONE))
    assert run(capsys, "--new", new_copy, "--ledger", ledger)[0] == 0
    # ... which must name something that really exists in hub2
    ledger = write_ledger(tmp_path, entry(typ, name, "zmieniona celowo", replaced_by="nie-ma-takiego"))
    code, out = run(capsys, "--new", new_copy, "--ledger", ledger)
    assert code == 1 and "nie-ma-takiego" in out
    # ... and an entry for another item does not hide this removal
    ledger = write_ledger(tmp_path, entry("action", "find-reset"))
    code, out = run(capsys, "--new", new_copy, "--ledger", ledger)
    assert code == 1 and name in out


def test_a_text_removed_on_purpose_passes_with_an_entry(new_copy, tmp_path, capsys):
    rename(new_copy, "notfound.title")
    rename(new_copy / "i18n", "notfound.title", files="*.json")
    ledger = write_ledger(tmp_path, entry("i18n", "notfound.title"))
    assert run(capsys, "--new", new_copy, "--ledger", ledger)[0] == 0


@pytest.mark.parametrize(
    ("bad", "expect"),
    [
        (entry("action", "no-such-action-anywhere"), "no-such-action-anywhere"),  # stale: not in old hub
        (entry("action", "cat-pick"), "nadal istnieje"),  # "removed" but still in hub2
        (entry("action", "cat-pick", "zmieniona celowo", replaced_by="nie-ma-takiego"), "nie-ma-takiego"),
        (entry("action", "cat-pick", "usunięta jakoś"), "status"),  # unknown status
        ({**entry("action", "cat-pick"), "proposal": ""}, "propozycji"),  # no proposal number
        ({**entry("action", "cat-pick"), "reason": ""}, "powodu"),  # no reason
        (entry("widget", "cat-pick"), "typ"),  # unknown type
    ],
)
def test_a_stale_or_malformed_ledger_entry_fails(bad, expect, tmp_path, capsys):
    code, out = run(capsys, "--ledger", write_ledger(tmp_path, bad))
    assert code == 1 and expect in out, out


def test_a_duplicate_entry_fails(tmp_path, capsys):
    ledger = write_ledger(tmp_path, entry("action", "no-such-action-anywhere"), entry("action", "no-such-action-anywhere"))
    code, out = run(capsys, "--ledger", ledger)
    assert code == 1 and "dwa razy" in out


def test_an_intentional_change_that_keeps_the_item_is_allowed(tmp_path, capsys):
    ledger = write_ledger(tmp_path, entry("action", "cat-pick", "zmieniona celowo"))
    code, out = run(capsys, "--ledger", ledger)
    assert code == 0, out
    md = tmp_path / "z.md"
    run(capsys, "--ledger", ledger, "--write-ledger", "--md", md)
    assert "zmieniona celowo (P9.9)" in md.read_text(encoding="utf-8")


def test_new_items_in_hub2_are_informational_only(new_copy, empty_ledger, capsys):
    path = new_copy / "i18n" / "en.json"
    texts = json.loads(path.read_text(encoding="utf-8"))
    texts["brand.new_key"] = "A new text"
    path.write_text(json.dumps(texts), encoding="utf-8")
    code, out = run(capsys, "--new", new_copy, "--ledger", empty_ledger)
    assert code == 0, out
