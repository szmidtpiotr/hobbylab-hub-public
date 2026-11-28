"""P9.5 in hub2: external agents' card fixes on the part card, as a summary + review in the chat and
as a filter on the list.

Browser tests against the throw-away server of stage 1. The proposal routes and the questions'
answer/undo routes are mocked in the browser (`FixMock`, shaped like the server's `fix_proposals` and
`questions.view`); the server side is proven in `tests/test_fix_proposals.py`. Skipped when Chromium
is missing."""

import json
import re
from pathlib import Path

import pytest

from tests.test_hub2_chat import ChatMock, go, open_chat
from tests.test_hub2_stage1 import browser, server  # noqa: F401  (fixtures are used by name)

HUB2 = Path(__file__).resolve().parent.parent / "pwa" / "hub2"

FIX_TEXTS = [
    "fix.title", "fix.block", "fix.source", "fix.note", "fix.empty", "fix.becomes", "fix.add",
    "fix.changes", "fix.do", "fix.no", "fix.skip", "fix.done", "fix.done_plain", "fix.refused",
    "fix.undone", "fix.summary", "fix.review", "fix.review_label", "fix.position", "fix.ready",
    "fix.ready_stats", "fix.close", "lists.fix_proposals",
]

LONG_URL = ("https://www.tme.eu/pl/details/ecr-100-25-pan-long-product-code-with-a-very-long-slug/"
            "kondensatory-elektrolityczne-tht/panasonic/ee-fr1e101p-extra-long-tail-segment-0123456789abcdef/"
            "?utm_source=hub&utm_medium=agent&utm_campaign=card-fix")
LONG_NAME = "Kondensator elektrolityczny 100 uF 25 V Panasonic FR serii low ESR z bardzo długą nazwą handlową"


def proposal(qid, part=126, agent=("Perplexity", 1), rows=None, name=LONG_NAME, url=LONG_URL):
    rows = rows if rows is not None else [
        {"field": "name", "label": "Nazwa", "before": "Kondensator 100u", "after": LONG_NAME + " " + "x" * 120, "kind": "change"},
        {"field": "manufacturer", "label": "Producent", "before": "", "after": "Panasonic", "kind": "change"},
        {"field": "datasheet_url", "label": "Karta katalogowa", "before": "", "after": url, "kind": "add", "url": url},
        {"field": "shops", "label": "Sklep", "before": "", "after": "TME (ECR-100)", "kind": "add", "url": url},
        {"field": "substitutes", "label": "Zamienniki", "before": "", "after": "AM312; RCWL-0516", "kind": "add"},
    ]
    return {"id": qid, "created_at": "2026-11-27T12:00:00+00:00",
            "agent": {"key": agent[1], "name": agent[0], "prefix": "hlk_abc"},
            "part": {"id": part, "code": f"#{part}", "href": f"#/part/{part}", "gone": False, "name": name, "labels": ["P412"]},
            "source": {"url": url, "domain": "tme.eu"}, "note": "Dane z karty katalogowej producenta.",
            "rows": rows, "answers": ["Zrób", "Nie"]}


def own_question(qid=3):
    return {"id": qid, "created_at": "2026-11-27T11:00:00+00:00", "source": "mcp", "job_id": None, "origin": None,
            "text": "Czy to ta sama część co #126?", "answers": ["Jedna taśma", "Osobne części"], "allow_other": False,
            "confirms": None, "status": "open", "answer": None, "answer_index": None, "answered_at": None,
            "withdrawn_reason": None, "things": [{"kind": "part", "id": 126, "code": "#126", "label": "Część · #126",
                                                   "href": "#/part/126", "gone": False}],
            "collective": False, "action": None, "effect": None, "can_undo": False}


def as_question(p):
    """The same proposal as the questions endpoint lists it (the old shape the chat must now leave out)."""
    return {"id": p["id"], "created_at": p["created_at"], "source": f"ext:{p['agent']['key']}", "job_id": None,
            "origin": {"kind": "external", "name": p["agent"]["name"], "prefix": "hlk_abc"},
            "text": f"Propozycja od „{p['agent']['name']}”: poprawić kartę #{p['part']['id']}", "answers": p["answers"],
            "allow_other": False, "confirms": None, "status": "open", "answer": None, "answer_index": None,
            "answered_at": None, "withdrawn_reason": None,
            "things": [{"kind": "part", "id": p["part"]["id"], "code": p["part"]["code"], "label": p["part"]["name"],
                        "href": p["part"]["href"], "gone": False}],
            "collective": False, "action": {"kind": "card_fix", "title": "Poprawić kartę", "lines": ["x"]},
            "effect": None, "can_undo": False}


class FixMock:
    """The proposal routes and the questions routes, answered inside the browser."""

    def __init__(self, proposals, own=(), honor_exclude=True):
        self.honor_exclude = honor_exclude
        self.urls = []  # every questions URL asked
        self.proposals = list(proposals)
        self.own = list(own)
        self.undoable = {}  # id -> proposal that was answered with "Zrób"
        self.calls = []  # (method, path, body)

    def install(self, page):
        page.route("**/api/hub/fix-proposals**", self._fixes)
        page.route("**/api/hub/parts/*/fix-proposals**", self._part)
        page.route("**/api/hub/questions**", self._questions)
        return self

    def posts(self, suffix):
        return [b for m, p, b in self.calls if m == "POST" and p.endswith(suffix)]

    @staticmethod
    def _json(route, data, status=200):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(data))

    def _fixes(self, route):
        detail = "detail=0" not in route.request.url
        agents = {}
        for p in self.proposals:
            a = agents.setdefault(p["agent"]["key"], {**p["agent"], "count": 0})
            a["count"] += 1
        out = {"total": len(self.proposals), "agents": list(agents.values()), "ids": [p["id"] for p in self.proposals],
               "part_ids": sorted({p["part"]["id"] for p in self.proposals})}
        if detail:
            out["proposals"] = self.proposals
        self._json(route, out)

    def _part(self, route):
        pid = int(re.search(r"/parts/(\d+)/", route.request.url).group(1))
        self._json(route, {"part": pid, "proposals": [p for p in self.proposals if p["part"]["id"] == pid]})

    def _questions(self, route):
        req = route.request
        path = req.url.split("/api/hub/questions", 1)[1].split("?")[0]
        body = json.loads(req.post_data) if req.post_data else None
        self.calls.append((req.method, path, body))
        self.urls.append(req.url)
        total = len(self.own) + len(self.proposals)
        if path == "/count":
            return self._json(route, {"open": total})
        if not path:
            skip = self.honor_exclude and "exclude=fix_proposals" in req.url
            items = self.own + ([] if skip else [as_question(p) for p in self.proposals])
            return self._json(route, {"open": total, "questions": items, "fixes": len(self.proposals)})
        qid, verb = re.fullmatch(r"/(\d+)/(\w+)", path).groups()
        qid = int(qid)
        if verb == "answer":
            found = next((p for p in self.proposals if p["id"] == qid), None)
            if found is None:
                return self._json(route, {"detail": "Na to pytanie już odpowiedziano."}, 409)
            self.proposals.remove(found)
            if body["choice"] == 0:
                self.undoable[qid] = found
            done = {**as_question(found), "status": "answered", "answer_index": body["choice"],
                    "answer": found["answers"][body["choice"]], "can_undo": body["choice"] == 0,
                    "effect": {"state": "done", "text": "Zrobione."}}
            return self._json(route, {"question": done, "open": len(self.own) + len(self.proposals)})
        if verb == "undo":
            back = self.undoable.pop(qid)
            self.proposals.append(back)
            self.proposals.sort(key=lambda p: p["id"])
            return self._json(route, {"question": as_question(back), "open": len(self.own) + len(self.proposals)})
        return self._json(route, {"detail": "unknown"}, 404)


def texts(code):
    return json.loads((HUB2 / "i18n" / f"{code}.json").read_text(encoding="utf-8"))


def make_page(browser, server, phone=False):  # noqa: F811
    opts = ({"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True} if phone
            else {"viewport": {"width": 1440, "height": 900}})
    page = browser.new_context(locale="pl-PL", **opts).new_page()
    page.base = server["base"] + "/hub2/"
    return page


def no_sideways(page, *selectors):
    m = page.evaluate(
        """(sels) => ({page: [document.documentElement.scrollWidth, innerWidth],
          els: sels.map((s) => { const e = document.querySelector(s); return e ? [s, e.scrollWidth, e.clientWidth] : [s, 0, 0]; })})""",
        list(selectors))
    assert m["page"][0] <= m["page"][1], m
    for sel, sw, cw in m["els"]:
        assert sw <= cw, (sel, sw, cw)


# --- static ---------------------------------------------------------------------------------------


def test_texts_exist_in_both_languages_and_the_summary_has_polish_plurals():
    pl, en = texts("pl"), texts("en")
    for key in FIX_TEXTS:
        assert key in pl and key in en, key
    assert pl["fix.title"] == "Propozycja poprawek od {name}"
    assert set(pl["fix.summary"]) == {"one", "few", "many", "other"} and set(en["fix.summary"]) == {"one", "other"}
    assert pl["fix.review"] == "Przejrzyj" and pl["lists.fix_proposals"] == "Z propozycją poprawek"
    assert re.findall(r"\?v=(\d+)", (HUB2 / "index.html").read_text(encoding="utf-8")) == ["235", "235"]


# --- the card block ---------------------------------------------------------------------------------


@pytest.mark.parametrize("is_phone", [False, True], ids=["desk", "phone"])
def test_card_block_shows_was_will_be_source_and_answers_through_the_questions_endpoint(browser, server, is_phone):  # noqa: F811
    page = make_page(browser, server, is_phone)
    mock = FixMock([proposal(7), proposal(8, part=127, agent=("Gemini", 2))]).install(page)
    go(page, "#/part/126", ChatMock())
    block = page.locator('.fix-item[data-qid="7"]')
    block.wait_for()
    assert block.locator(".fix-title").inner_text() == "Propozycja poprawek od Perplexity"
    assert page.locator(".fix-item").count() == 1  # only this part's proposal
    rows = block.locator(".fix-row")
    assert rows.count() == 5
    name = rows.nth(0)
    assert name.locator(".f").inner_text() == "Nazwa"
    assert name.locator(".fix-was").inner_text() == "Kondensator 100u" and "→" in name.locator(".fix-chg").inner_text()
    assert name.locator(".fix-will").inner_text().startswith("Kondensator elektrolityczny")
    assert rows.nth(1).locator(".fix-was").inner_text() == "(puste)"  # an empty field says so
    # datasheet, shop and substitutes are additions with a plus, not "was -> will be"
    for i in (2, 3, 4):
        assert "add" in rows.nth(i).get_attribute("class") and rows.nth(i).locator(".fix-plus").count() == 1
        assert rows.nth(i).locator(".fix-was").count() == 0
    ds = rows.nth(2).locator("a")
    assert ds.inner_text() == "tme.eu" and ds.get_attribute("href") == LONG_URL and ds.get_attribute("target") == "_blank"
    # the source: domain only, the whole address in the link
    src = block.locator(".fix-src a")
    assert src.inner_text() == "tme.eu" and src.get_attribute("href") == LONG_URL
    assert "noopener" in src.get_attribute("rel") and "http" not in block.locator(".fix-src").inner_text()
    no_sideways(page, "#view", ".fixes")  # (the card header has its own pre-existing 4 px overshoot on a phone)
    # "Nie": the same endpoint, choice 1; the block goes away
    block.get_by_role("button", name="Nie", exact=True).click()
    page.wait_for_function("() => !document.querySelector('.fix-item')")
    assert mock.posts("/7/answer") == [{"choice": 1, "lang": "pl"}]
    assert page.locator(".fixes").count() == 0
    page.context.close()


def test_card_do_it_applies_with_undo_and_undo_brings_the_block_back(browser, server):  # noqa: F811
    page = make_page(browser, server)
    mock = FixMock([proposal(7)]).install(page)
    go(page, "#/part/126", ChatMock())
    page.locator('.fix-item[data-qid="7"]').get_by_role("button", name="Zrób", exact=True).click()
    page.wait_for_function("() => !document.querySelector('.fix-item')")
    assert mock.posts("/7/answer") == [{"choice": 0, "lang": "pl"}]
    toast = page.locator("#toast")
    toast.get_by_role("button", name="Cofnij").click()
    page.wait_for_selector('.fix-item[data-qid="7"]')  # the proposal is open again
    assert mock.posts("/7/undo")
    page.context.close()


# --- the chat -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("is_phone", [False, True], ids=["desk", "phone"])
def test_chat_shows_one_summary_line_per_agent_and_no_card_per_proposal(browser, server, is_phone):  # noqa: F811
    page = make_page(browser, server, is_phone)
    FixMock([proposal(7), proposal(8, part=127), proposal(9, part=126, agent=("Gemini", 2))], own=[own_question()]).install(page)
    go(page, "#/find", ChatMock())
    open_chat(page)
    page.wait_for_selector(".chat-fixsum")
    lines = page.locator(".chat-fixsum")
    assert lines.count() == 2
    assert lines.nth(0).locator(".chat-fixsum-t").inner_text() == "Perplexity: 2 propozycje poprawek kart"
    assert lines.nth(1).locator(".chat-fixsum-t").inner_text() == "Gemini: 1 propozycja poprawek kart"
    assert lines.nth(0).get_by_role("button", name="Przejrzyj").count() == 1
    # the assistant's own question keeps its card; no card of a proposal
    assert page.locator('.chat-q[data-qid="3"] .chat-card-t').inner_text() == "Czy to ta sama część co #126?"
    assert page.locator(".chat-q").count() == 1
    assert "Pytania asystenta (1)" in page.locator("#chat-qs .sechead").inner_text()
    no_sideways(page, "#chat-panel", "#chat-qs")
    page.context.close()


def test_chat_filters_proposals_out_even_when_the_server_lists_them(browser, server):  # noqa: F811
    page = make_page(browser, server)
    mock = FixMock([proposal(7)], own=[own_question()], honor_exclude=False).install(page)  # an older server
    go(page, "#/find", ChatMock())
    open_chat(page)
    page.wait_for_selector(".chat-fixsum")
    assert page.locator(".chat-q").count() == 1 and page.locator('.chat-q[data-qid="3"]').count() == 1
    assert any("status=open" in u and "exclude=fix_proposals" in u for u in mock.urls)  # the chat asks for them to be left out
    page.context.close()


@pytest.mark.parametrize("is_phone", [False, True], ids=["desk", "phone"])
def test_review_goes_one_proposal_at_a_time_with_do_no_skip_and_ends_with_ready(browser, server, is_phone):  # noqa: F811
    page = make_page(browser, server, is_phone)
    mock = FixMock([proposal(7), proposal(8, part=127), proposal(9, part=128), proposal(10, part=129, agent=("Gemini", 2))]).install(page)
    go(page, "#/find", ChatMock())
    open_chat(page)
    page.locator('.chat-fixsum[data-agent="1"]').get_by_role("button", name="Przejrzyj").click()
    review = page.locator(".chat-review")
    review.wait_for()
    assert review.locator(".chat-card-t").inner_text() == "Perplexity proponuje poprawki karty #126"
    assert review.locator(".chat-card-sub").inner_text() == "1 z 3"
    assert review.locator(".chat-q-part .chat-link").get_attribute("href") == "#/part/126"
    assert review.locator(".fix-row").count() == 5 and review.locator(".fix-was").first.inner_text() == "Kondensator 100u"
    src = review.locator(".fix-src a")
    assert src.inner_text() == "tme.eu" and src.get_attribute("target") == "_blank" and "noopener" in src.get_attribute("rel")
    # the buttons are in view and inside the window, nothing scrolls sideways
    vw, vh = page.evaluate("[innerWidth, innerHeight]")
    panel = page.locator("#chat-panel").bounding_box()
    for name in ("Zrób", "Nie", "Pomiń"):
        b = review.get_by_role("button", name=name, exact=True).bounding_box()
        assert b["x"] >= 0 and b["x"] + b["width"] <= min(vw, panel["x"] + panel["width"] + 0.5), (name, b)
    no_sideways(page, "#chat-panel", "#chat-qs")
    # "Pomiń": next one, nothing sent
    review.get_by_role("button", name="Pomiń", exact=True).click()
    assert review.locator(".chat-card-sub").inner_text() == "2 z 3"
    assert review.locator(".chat-card-t").inner_text() == "Perplexity proponuje poprawki karty #127"
    assert not mock.posts("/7/answer")
    # "Zrób": the questions' endpoint, then the next one
    review.get_by_role("button", name="Zrób", exact=True).click()
    page.wait_for_function("() => document.querySelector('.chat-review .chat-card-sub')?.textContent === '3 z 3'")
    assert mock.posts("/8/answer") == [{"choice": 0, "lang": "pl"}]
    # "Nie" on the last one: the end state
    review.get_by_role("button", name="Nie", exact=True).click()
    page.wait_for_selector('.chat-review[data-state="done"]')
    assert mock.posts("/9/answer") == [{"choice": 1, "lang": "pl"}]
    assert review.locator(".chat-card-t").inner_text() == "Wszystkie przejrzane"
    assert review.locator(".chat-card-res").inner_text() == "Zrobione: 1, odrzucone: 1, pominięte: 1."
    # the skipped one is still waiting: its line stays; the review closes
    review.get_by_role("button", name="Zamknij").click()
    page.wait_for_function("() => !document.querySelector('.chat-review')")
    assert page.locator('.chat-fixsum[data-agent="1"] .chat-fixsum-t').inner_text() == "Perplexity: 1 propozycja poprawek kart"
    assert page.locator('.chat-fixsum[data-agent="2"]').count() == 1
    page.context.close()


def test_review_moves_on_when_a_proposal_was_answered_elsewhere(browser, server):  # noqa: F811
    page = make_page(browser, server)
    mock = FixMock([proposal(7), proposal(8, part=127)]).install(page)
    go(page, "#/find", ChatMock())
    open_chat(page)
    page.get_by_role("button", name="Przejrzyj").click()
    page.wait_for_selector(".chat-review")
    mock.proposals.pop(0)  # answered in another tab: the endpoint says 409
    page.locator(".chat-review").get_by_role("button", name="Zrób", exact=True).click()
    page.wait_for_selector(".chat-review .chat-card-sub")
    assert page.locator(".chat-review .chat-card-sub").inner_text() == "2 z 2"
    page.context.close()


# --- the list filter ----------------------------------------------------------------------------------


def test_list_filter_shows_only_parts_with_a_proposal_and_hides_when_there_is_none(browser, server):  # noqa: F811
    page = make_page(browser, server)
    FixMock([proposal(7, part=126), proposal(8, part=127)]).install(page)
    go(page, "#/find", ChatMock())
    btn = page.locator('.side .lists .wl[data-v="fix_proposals"]')
    btn.wait_for()
    assert btn.inner_text().replace("\n", " ").startswith("Z propozycją poprawek") and btn.locator(".ct").inner_text() == "2"
    btn.click()
    page.wait_for_function("() => location.hash.includes('list=fix_proposals')")
    page.wait_for_selector('#view a[href^="#/part/"]')
    ids = page.evaluate("() => [...document.querySelectorAll('#view a[href^=\"#/part/\"]')].map((a) => a.getAttribute('href'))")
    assert set(ids) <= {"#/part/126", "#/part/127"} and ids
    page.context.close()

    page = make_page(browser, server)
    FixMock([]).install(page)
    go(page, "#/find", ChatMock())
    page.wait_for_selector(".side .lists .wl")
    assert page.locator('.wl[data-v="fix_proposals"]').count() == 0
    page.context.close()


def test_list_filter_on_the_phone_is_a_chip_and_nothing_scrolls_sideways(browser, server):  # noqa: F811
    page = make_page(browser, server, phone=True)
    FixMock([proposal(7, part=126)]).install(page)
    go(page, "#/find", ChatMock())
    chip = page.locator('.wlrow .wlchip[data-v="fix_proposals"]')
    chip.wait_for()
    chip.tap()
    page.wait_for_function("() => location.hash.includes('list=fix_proposals')")
    m = page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
    assert m[0] <= m[1]
    page.context.close()
