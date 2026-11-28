"""The "Kolejność przeglądania" section of the screenshot-pair page (scripts/shots_hub2.py).

Pure python: the page is built from a fake data.json, no browser, no server.
"""

import importlib.util
import re
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "shots_hub2.py"
spec = importlib.util.spec_from_file_location("shots_hub2", SCRIPT)
shots = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shots)

CTX = {"query": "100n", "cat": 5, "cat_name": "Rezystory", "part": 126, "box": 3, "box_code": "M19", "project": 2, "unit": "A5",
       "modules": ["camera", "tester"]}


def _cmp():
    side = {"percent": 0.5, "shift_px": 0, "aligned_percent": None, "regions": [], "aligned_regions": [], "same_size": True,
            "size_old": [1, 1], "size_new": [1, 1], "identical": False}
    return {"view": side, "full": dict(side), "identical": False}


def _fake_data(screens, fail=None):
    pairs = []
    for sc in screens:
        for vp in sc["viewports"]:
            rec = {"console_errors": [], "failed_requests": []}
            item = {"id": sc["id"], "title": sc["title"], "hash": sc["hash"], "old_hash": sc["old_hash"], "how": sc["how"], "viewport": vp,
                    "old": dict(rec), "new": dict(rec)}
            if (sc["id"], vp) == fail:
                item["error"] = "boom"
            else:
                item["compare"] = _cmp()
                names = ("old_view", "old_full", "new_view", "new_full")
                item["img"] = {n: f"{sc['id']}-{vp}__{n}.webp" for n in names}
            pairs.append(item)
    totals = {"pairs": len(pairs), "identical": 0, "different": len(pairs), "failed": 0, "console_errors": 0, "aborted_writes": 0}
    return {"base": "http://x", "generated_pl": "now", "totals": totals, "pairs": pairs}


def _page(fail=None):
    screens = shots.screen_list(CTX)
    return screens, shots.build_index(_fake_data(screens, fail))


def _order_items(page):
    section = page.split('<section class="order"', 1)[1].split("</section>", 1)[0]
    return re.findall(r'<li><div class="ot">(.*?)</div><div class="on">(.*?)</div></li>', section)


def test_chat_pair_exists_and_old_side_uses_assistant():
    chat = next(s for s in shots.screen_list(CTX) if s["id"] == "chat")
    assert chat["old_hash"] == "#/assistant" and chat["viewports"] == ["desktop", "phone"]
    assert chat["steps"] == [] and chat["steps_new"][0] == ("click", "#chat-fab")
    assert "#/assistant" in chat["how"] and "nie ma" in chat["how"]


def test_order_comes_first_and_follows_the_required_sequence():
    screens, page = _page()
    assert page.index('id="kolejnosc"') < page.index('class="row')
    ids = [e.id for e in [type("E", (), {"id": s["id"]}) for s in shots.order_entries(_fake_data(screens)["pairs"])]]
    assert ids[:5] == ["add", "part", "box", "chat", "find"]
    assert ids[5:7] == ["find-query", "find-cats"]
    assert ids.index("boxes") < ids.index("recovery") < ids.index("projects") < ids.index("history") < ids.index("settings") < ids.index("start")
    assert ids[-2:] == ["module-camera", "module-tester"]
    assert sorted(ids) == sorted({s["id"] for s in screens})


def test_every_entry_links_to_an_existing_row_and_has_a_sentence():
    screens, page = _page()
    items = _order_items(page)
    assert len(items) == len(screens)
    for head, note in items:
        assert note and "Ten ekran nie ma opisu" not in note
        assert len(note.split()) <= 40
        for anchor in re.findall(r'href="#([^"]+)"', head):
            assert f'id="{anchor}"' in page, anchor


def test_error_rows_have_an_anchor_too():
    _, page = _page(fail=("add", "phone"))
    assert 'id="add-phone"' in page and 'href="#add-phone"' in page


def test_phone_only_screen_is_marked():
    _, page = _page()
    head = next(h for h, _ in _order_items(page) if "more-sheet-phone" in h)
    assert "tylko telefon" in head and "more-sheet-desktop" not in head


def test_prefix_lookup_and_fallback():
    assert shots.note_key("module-battery") == "module"
    assert shots.note_key("settings-look") == "settings-look"
    assert shots.note_key("settings-newgroup") == "settings"
    assert shots.note_key("zupelnie-nowy") is None


def test_filters_still_wired():
    _, page = _page()
    assert 'id="shown"' in page and 'data-f="diff"' in page and "a[data-go]" in page
