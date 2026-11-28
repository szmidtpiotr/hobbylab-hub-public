"""The second copy of the hub frontend (pwa/hub2, served at /hub2/).

It runs next to the frozen /hub/ against the same API. These tests keep it
self-contained (no path points back to /hub/ except the one deliberate link),
keep its browser-side state apart from the old copy where it has to be apart,
and keep its texts complete.
"""

import json
import re
from pathlib import Path

from tests.test_hub2_chat import NEW_TEXTS as STAGE2_TEXTS
from tests.test_hub2_stage1 import NEW_TEXTS as STAGE1_TEXTS
from tests.test_hub2_stage3 import NEW_TEXTS as STAGE3_TEXTS
from tests.test_hub2_stage3b import NEW_KEYS as STAGE3B_TEXTS
from tests.test_hub2_stage3b_add import NEW_KEYS as STAGE3B_ADD_TEXTS
from tests.test_hub2_stage3b_lists import NEW_KEYS as STAGE3B_LISTS_TEXTS
from tests.test_hub2_stage3b_rest import NEW_KEYS as STAGE3B_REST_TEXTS
from tests.test_hub2_stage4_photo import NEW_KEYS as STAGE4_PHOTO_TEXTS
from tests.test_hub2_stage4_photo_sites import NEW_KEYS as STAGE4_SITES_TEXTS
from tests.test_hub2_stage4_part import NEW_KEYS as STAGE4_PART_TEXTS
from tests.test_hub2_stage4_cat import NEW_KEYS as STAGE4_CAT_TEXTS
from tests.test_hub2_stage4_place import NEW_KEYS as STAGE4_PLACE_TEXTS
from tests.test_hub2_stage4_cards import NEW_KEYS as STAGE4_CARDS_TEXTS
from tests.test_hub2_stage5_form import NEW_KEYS as STAGE5_FORM_TEXTS
from tests.test_hub2_stage5_direct import NEW_KEYS as STAGE5_DIRECT_TEXTS
from tests.test_hub2_stage5_places import NEW_KEYS as STAGE5_PLACES_TEXTS
from tests.test_hub2_stage5_approve import NEW_KEYS as STAGE5_APPROVE_TEXTS
from tests.test_hub2_stage5_manual import NEW_KEYS as STAGE5_MANUAL_TEXTS
from tests.test_hub2_stage5_project import NEW_KEYS as STAGE5_PROJECT_TEXTS
from tests.test_hub2_stage6_look import NEW_KEYS as STAGE6_LOOK_TEXTS
from tests.test_hub2_project_box import NEW_KEYS as PROJECT_BOX_TEXTS
from tests.test_hub2_orders_place import ORDER_PLACE_TEXTS
from tests.test_hub2_agent_keys_ui import AGENT_KEYS_TEXTS
from tests.test_hub2_chat_stage9 import NEW_KEYS as STAGE9_CHAT_TEXTS
from tests.test_hub2_fix_proposals_ui import FIX_TEXTS
from tests.test_hub2_recovery_order import RECOVERY_ORDER_TEXTS
from tests.test_hub2_stage6b_theme import NEW_KEYS as STAGE6B_THEME_TEXTS
from tests.test_hub2_stage6b_add_phone import NEW_KEYS as STAGE6B_PHONE_TEXTS
from tests.test_hub2_stale_version import NEW_KEYS as STALE_VERSION_TEXTS
from tests.test_hub2_stage7_motion import NEW_KEYS as STAGE7_MOTION_TEXTS
from tests.test_hub_ui import (  # noqa: F401  (client is a fixture, used by name)
    HUB,
    check_no_action_defined_twice,
    check_no_action_in_two_tables,
    client,
)

# Texts added by stage 8C (P8.7 IC test, P8.8 job lock, P8.9a blog marks, P8.9b shopping list, P8.11 whole box).
STAGE8C_TEXTS = [
    "blog.caption",
    "blog.copied",
    "blog.copy",
    "blog.download",
    "blog.entry",
    "blog.export_failed",
    "blog.exported",
    "blog.f.bench",
    "blog.f.part",
    "blog.f.project",
    "blog.filter",
    "blog.hint",
    "blog.k.bench",
    "blog.k.part",
    "blog.k.project",
    "blog.mark",
    "blog.mark_photo",
    "blog.marked",
    "blog.none",
    "blog.none_filtered",
    "blog.only_new",
    "blog.title",
    "blog.undo",
    "blog.unmark",
    "blog.unmarked",
    "card.ast_stamp",
    "card.ast_stamp_tip",
    "card.job_busy",
    "hist.entity.assistant_question",
    "hist.question",
    "ictest.as",
    "ictest.more",
    "ictest.no_chip",
    "ictest.older",
    "ictest.test_again",
    "ictest.title",
    "ictest.unit",
    "ictest.v.bad",
    "ictest.v.good",
    "ictest.v.unknown",
    "menu.ic_test",
    "shop.copy_lcsc",
    "shop.copy_tme",
    "shop.csv",
    "shop.hint",
    "shop.needed",
    "shop.none",
    "shop.nothing_missing",
    "shop.shop",
    "shop.stock",
    "shop.to_buy",
    "tst.save_note",
    "tst.save_pick",
    "tst.save_row",
    "tst.save_title",
    "tst.save_to",
    "tst.saved_at",
    "tst.saved_toast",
    "tst.unit_none",
    "tst.unit_note",
    "tst.unit_title",
    "unit.kind.ic_test",
    "wb.add",
    "wb.badge",
    "wb.corners_unset",
    "wb.done",
    "wb.error_set",
    "wb.fix",
    "wb.handle",
    "wb.handle1",
    "wb.help",
    "wb.label",
    "wb.load_failed",
    "wb.off",
    "wb.off_done",
    "wb.other",
    "wb.photo_alt",
    "wb.pick_note",
    "wb.pick_title",
    "wb.plain",
    "wb.preview",
    "wb.preview_alt",
    "wb.preview_hint",
    "wb.problem",
    "wb.save",
    "wb.saved",
    "wb.stage",
    "wb.thing_set",
    "wb.title",
    "wb.upload_failed",
]

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"


def _texts(directory: Path, code: str) -> dict:
    return json.loads((directory / "i18n" / f"{code}.json").read_text(encoding="utf-8"))


def _read(name: str) -> str:
    return (HUB2 / name).read_text(encoding="utf-8")


# --- served like /hub/ -------------------------------------------------------


def test_hub2_page_is_served_and_not_cached(client):  # noqa: F811
    page = client.get("/hub2/")
    assert page.status_code == 200 and "HobbyLab Hub" in page.text
    assert page.headers["cache-control"] == "no-cache"
    assert client.get("/hub2", follow_redirects=False).headers["location"] == "/hub2/"
    assert client.get("/hub2/i18n/pl.json").status_code == 200
    assert client.get("/hub2/i18n/en.json").status_code == 200
    module = client.get("/hub2/core.js")
    assert module.status_code == 200 and module.headers["cache-control"] == "no-cache"
    assert client.get("/hub2/../../bom_agent/web.py").status_code == 404
    assert client.get("/hub2/%2e%2e/%2e%2e/bom_agent/web.py").status_code == 404
    assert client.get("/hub2/%2e%2e/hub/core.js").status_code == 404
    assert client.get("/hub2/nope.js").status_code == 404


def test_old_hub_is_still_served_by_its_own_routes(client):  # noqa: F811
    assert client.get("/hub/").status_code == 200
    assert client.get("/hub", follow_redirects=False).headers["location"] == "/hub/"
    assert client.get("/hub/core.js").status_code == 200


# --- every asset resolves ----------------------------------------------------


def _local_urls(text: str) -> list[str]:
    urls = re.findall(r"""(?:href|src)=["']([^"']+)["']""", text)
    return [u for u in urls if u.startswith("/") and not u.startswith("//")]


def test_every_asset_of_the_pages_and_the_manifest_resolves(client):  # noqa: F811
    urls: list[str] = []
    for name in ("index.html", "cam-window.html"):
        urls += _local_urls(_read(name))
    manifest = json.loads(_read("manifest.webmanifest"))
    urls += [manifest["start_url"], manifest["scope"]]
    urls += [icon["src"] for icon in manifest["icons"]]
    assert len(urls) > 8
    for url in urls:
        assert client.get(url).status_code == 200, url


def test_every_module_import_points_to_a_file_in_hub2():
    pattern = re.compile(
        r"""(?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s+)['"](\.{1,2}/[^'"]+)['"]"""
    )
    count = 0
    for path in HUB2.glob("*.js"):
        for target in pattern.findall(path.read_text(encoding="utf-8")):
            count += 1
            assert (HUB2 / target).resolve().parent == HUB2.resolve(), (
                f"{path.name}: {target} leaves hub2"
            )
            assert (HUB2 / target).is_file(), f"{path.name}: {target}"
    assert count > 100


def test_every_url_in_the_stylesheet_resolves(client):  # noqa: F811
    css = _read("hub.css")
    urls = re.findall(r"url\(['\"]?([^)'\"]+)['\"]?\)", css)
    assert len(urls) >= 14
    for url in urls:
        if url.startswith("data:"):
            continue
        target = url if url.startswith("/") else f"/hub2/{url}"
        assert client.get(target).status_code == 200, url


# --- no way back to the old location ----------------------------------------


def test_hub2_has_no_leftover_old_location_except_the_one_link():
    found = []
    for path in sorted(HUB2.rglob("*")):
        # base.js is the one place that names both bases (`/hub2/` and `/hub/`).
        if not path.is_file() or path.suffix in {".woff2", ".png"} or path.name == "base.js":
            continue
        text = path.read_text(encoding="utf-8").replace("/api/hub/", "")
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)  # comments explain, they do not address
        found += [
            f"{path.name}: {m.group(0)}"
            for m in re.finditer(r"/hub/[^\s`'\"]*", text)
        ]
    # Nothing hardcodes `/hub/` any more: the "old interface" link (hub.js) is
    # built from OLD_BASE (`/hub/` under /hub2/, `/hub-stary/` under /hub/),
    # in two spellings of one idea: the markup when the shell is drawn, and the
    # refresh at click time.
    assert found == [], found
    base = _read("base.js")
    assert "'/hub2/' : '/hub/'" in base and "BASE === '/hub2/' ? '/hub/' : '/hub-stary/'" in base
    shell = _read("hub.js")
    assert 'href="${OLD_BASE}${esc(location.hash)}"' in shell
    assert "`${OLD_BASE}${location.hash}`" in shell


def test_hub2_worker_uses_only_its_own_cache_family():
    sw = _read("sw.js")
    # Comments may name the frozen worker's caches; the code must not.
    code = re.sub(r"/\*.*?\*/", "", sw, flags=re.S)
    assert "hub-shell" not in code.replace("hub2-shell", "")
    # one cache for all versions; each versioned file is kept under its full
    # address (P6.9, docs/pamiec-podreczna-hub2.md)
    assert "const CACHE = 'hub2-files'" in sw


def _ours(source: str, name: str) -> bool:
    """Evaluate the worker's `ours()` rule the way the JavaScript does."""
    pattern = r"name === '([\w-]+)' \|\| name\.startsWith\('([\w-]+)'\)"
    exact, prefix = re.search(pattern, source).groups()
    return name == exact or name.startswith(prefix)


def test_the_two_workers_never_touch_each_others_caches():
    old, new = (HUB / "sw.js").read_text(encoding="utf-8"), _read("sw.js")
    old_names = ["hub-shell", "hub-shell-v199", "hub-shell-v0"]
    new_names = ["hub2-shell", "hub2-shell-v200", "hub2-shell-v0"]
    assert all(_ours(old, n) for n in old_names)
    assert all(_ours(new, n) for n in new_names)
    assert not any(_ours(old, n) for n in new_names)
    assert not any(_ours(new, n) for n in old_names)


def test_hub2_manifest_and_share_target_are_separate_and_match_the_worker(client):  # noqa: F811
    manifest = json.loads(_read("manifest.webmanifest"))
    old = json.loads((HUB / "manifest.webmanifest").read_text(encoding="utf-8"))
    sw = _read("sw.js")
    share = manifest["share_target"]
    for key in ("id", "start_url", "scope"):
        assert manifest[key] == "/hub2/" and old[key] == "/hub/"
    assert share["action"] == "/hub2/share" and share["method"] == "POST"
    # The worker builds the address from its scope: BASE + 'share'; under
    # /hub2/ that is exactly the manifest's action.
    assert "const BASE = new URL(self.registration.scope).pathname" in sw
    assert "pathname === `${BASE}share`" in sw
    assert share["action"] == "/hub2/" + "share"
    assert f"form.getAll('{share['params']['files'][0]['name']}')" in sw
    assert "new URL(BASE, self.location.origin)" in sw
    assert "importScripts('/outbox.js')" in sw and "startsWith('/api/')" in sw
    assert manifest["name"] == "HobbyLab Hub (new)"
    assert manifest["short_name"] == "HobbyLab new"
    assert manifest["name"] != old["name"]
    assert manifest["short_name"] != old["short_name"]
    index = _read("index.html")
    assert '<link rel="manifest" href="/hub2/manifest.webmanifest">' in index
    assert client.get("/hub2/sw.js").status_code == 200


def test_hub2_registers_its_worker_in_its_own_scope_with_the_shell_version():
    reg = _read("outbox-hub.js")
    assert "import {BASE} from './base.js'" in reg
    assert "${BASE}sw.js${v ? `?v=" in reg and "scope: BASE" in reg
    assert 'script[src*="${BASE}hub.js"]' in reg
    # The history entry keeps its state (the navigation index of P3.3).
    assert "history.replaceState(history.state, '', `${BASE}#/add`)" in reg


def test_hub2_popup_window_has_its_own_name_and_page():
    core = _read("cam-core.js")
    assert "window.open(`${BASE}cam-window.html`, 'hub2-cam-window'" in core
    assert "hub-cam-window" not in core
    assert "'hub-cam-window'" in (HUB / "cam-core.js").read_text(encoding="utf-8")


def test_hub2_share_links_and_language_files_point_into_hub2():
    assert _read("card.js").count("${location.origin}${BASE}#/part/") == 2
    assert "fetch(`${BASE}i18n/${code}.json`" in _read("i18n.js")
    # ...and BASE is /hub2/ wherever the page lives under /hub2/.
    base = _read("base.js")
    assert "location.pathname.startsWith('/hub2/') ? '/hub2/' : '/hub/'" in base


def test_hub2_shell_version_is_one_number_everywhere():
    index = _read("index.html")
    versions = re.findall(r"\?v=(\d+)", index)
    # One number in both places; it grows with every deploy (it started at 200).
    assert len(versions) == 2 and len(set(versions)) == 1
    assert int(versions[0]) >= 200


# --- shared browser storage stays shared where decided ----------------------


def test_preference_and_snapshot_keys_are_the_same_as_in_the_old_frontend():
    """Language, theme, snapshot and the like are shared on purpose; a rename in
    hub2 must go together with a new format (see docs/hub2-obok-starego.md)."""
    def keys(directory: Path) -> set[str]:
        code = "\n".join(f.read_text(encoding="utf-8") for f in directory.glob("*.js"))
        pattern = r"""(?:_KEY|LS|PREFIX|KEY)\w*\s*=\s*['"]([\w.-]+)['"]"""
        return set(re.findall(pattern, code))

    old = keys(HUB)
    assert {"hub-lang", "hub-theme", "hub-snapshot"} <= old
    # A key may differ only by the hub2- prefix, which a stage adds when it
    # changes a stored value's format (rule in docs/hub2-obok-starego.md).
    # ("hub2.chat.window": the key P9.4 names with a dot, new in hub2 as well)
    assert all(k in old or k.startswith(("hub2-", "hub2.")) for k in keys(HUB2))
    renamed = {k for k in old if f"hub2-{k[4:]}" in keys(HUB2)}
    assert {"hub-lang", "hub-theme", "hub-snapshot"} <= keys(HUB2) | renamed


# --- texts -------------------------------------------------------------------


def test_hub2_languages_have_the_same_keys():
    base = _texts(HUB2, "en")
    for path in (HUB2 / "i18n").glob("*.json"):
        assert set(json.loads(path.read_text(encoding="utf-8"))) == set(base), path.name


def test_every_key_used_in_hub2_code_exists_in_english():
    base = _texts(HUB2, "en")
    code = "\n".join(f.read_text(encoding="utf-8") for f in HUB2.glob("*.js"))
    used = set(re.findall(r"""\bt\(['"]([a-z_.0-9]+)['"]""", code))
    prefixes = set(re.findall(r"""\bt\(`([a-z_.]+)\$\{""", code))
    assert used and prefixes
    assert used - set(base) == set()
    for prefix in prefixes:
        assert any(k.startswith(prefix) for k in base), prefix


def _removed_on_purpose() -> set[str]:
    """Texts the ledger marks "usunięta celowo": the new interface no longer has the key."""
    ledger = json.loads(
        (Path(__file__).resolve().parent.parent / "docs" / "zgodnosc-hub2-celowe.json").read_text(
            encoding="utf-8"
        )
    )
    return {
        e["name"]
        for e in ledger["entries"]
        if e["type"] == "i18n" and e["status"] == "usunięta celowo"
    }


def _reworded_on_purpose() -> set[str]:
    ledger = json.loads(
        (Path(__file__).resolve().parent.parent / "docs" / "zgodnosc-hub2-celowe.json").read_text(
            encoding="utf-8"
        )
    )
    return {
        e["name"]
        for e in ledger["entries"]
        if e["type"] == "i18n" and e["status"] == "zmieniona celowo"
    }


def test_hub2_texts_extend_the_old_ones_and_only_hub2_has_the_new_keys():
    # Each stage adds its own texts (stage 1: tests/test_hub2_stage1.py,
    # stage 2: tests/test_hub2_chat.py, stage 3: tests/test_hub2_stage3.py).
    new_keys = {
        "shell.new_badge",
        "shell.open_old",
        *STAGE1_TEXTS,
        *STAGE2_TEXTS,
        *STAGE3_TEXTS,
        *(set(STAGE3B_TEXTS) - {"common.tap_again"}),  # that one exists in the old interface
        *STAGE3B_LISTS_TEXTS,
*STAGE3B_ADD_TEXTS,
        *STAGE3B_REST_TEXTS,
        *STAGE4_PHOTO_TEXTS,
        *STAGE4_SITES_TEXTS,
        *STAGE4_PART_TEXTS,
        *STAGE4_CAT_TEXTS,
        *STAGE4_PLACE_TEXTS,
        *STAGE4_CARDS_TEXTS,
        *STAGE5_FORM_TEXTS,
        *STAGE5_MANUAL_TEXTS,
        *STAGE5_DIRECT_TEXTS,
        *STAGE5_PLACES_TEXTS,
        *STAGE5_APPROVE_TEXTS,
        *STAGE5_PROJECT_TEXTS,
        *STAGE6_LOOK_TEXTS,
        *PROJECT_BOX_TEXTS,
        *ORDER_PLACE_TEXTS,
        *AGENT_KEYS_TEXTS,
        *STAGE9_CHAT_TEXTS,
        *FIX_TEXTS,  # P9.5
        *RECOVERY_ORDER_TEXTS,
        *STAGE6B_THEME_TEXTS,
        *STAGE6B_PHONE_TEXTS,
        *STALE_VERSION_TEXTS,
        *STAGE7_MOTION_TEXTS,
        *STAGE8C_TEXTS,
    }
    for code in ("pl", "en"):
        old, new = _texts(HUB, code), _texts(HUB2, code)
        assert set(old) - _removed_on_purpose() <= set(new) and set(new) - set(old) == new_keys
        assert not new_keys & set(old)
        # Nothing is silently reworded: an old text may differ only when the
        # ledger says so on purpose (docs/zgodnosc-hub2-celowe.json).
        reworded = {k for k in old if k in new and old[k] != new[k]}
        assert reworded <= _reworded_on_purpose(), sorted(reworded - _reworded_on_purpose())
    assert _texts(HUB2, "pl")["shell.new_badge"] == "nowy"
    assert _texts(HUB2, "en")["shell.new_badge"] == "new"
    assert _texts(HUB2, "pl")["shell.open_old"] == "stary interfejs"
    shell = _read("hub.js")
    assert "t('shell.new_badge')" in shell and "t('shell.open_old')" in shell


def test_no_polish_text_hardcoded_in_hub2_code():
    for f in HUB2.glob("*.js"):
        code = f.read_text(encoding="utf-8")
        code = re.sub(r"//.*|/\*[\s\S]*?\*/", "", code)
        code = code.replace("ł/g, 'l'", "")
        assert not re.search(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", code), f.name


def test_no_action_name_is_defined_twice_in_hub2():
    check_no_action_defined_twice(HUB2)


def test_no_action_name_is_defined_in_two_action_tables_in_hub2():
    # no wrapper is left in hub2 (the project's "more" sheet that pb-reset closed is gone)
    check_no_action_in_two_tables(HUB2, allowed={})
