"""Klient ic-testera (ADR-026): adresy, nagłówki, błędy — bez sieci."""

import httpx
import pytest

from bom_agent import tester_client
from bom_agent.tester_client import TesterClient, TesterError


@pytest.fixture
def transport(monkeypatch):
    seen: list[httpx.Request] = []
    replies: dict[str, httpx.Response] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return replies[request.url.path]

    real = httpx.AsyncClient

    def fake(*args, **kwargs):
        return real(*args, transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(tester_client.httpx, "AsyncClient", fake)
    return seen, replies


async def test_measure_sends_token_and_source(transport):
    seen, replies = transport
    replies["/api/component"] = httpx.Response(200, json={"part": "none", "ok": False})
    result = await TesterClient("http://ict.test:8098", token="t0k").measure()
    assert result["part"] == "none"
    request = seen[0]
    assert request.method == "POST" and request.url.params["lang"] == "pl"
    assert request.headers["authorization"] == "Bearer t0k"
    assert request.headers["x-ic-source"] == "bom-agent"


async def test_rejected_token_is_named(transport):
    _, replies = transport
    replies["/api/status"] = httpx.Response(401, json={"detail": "auth"})
    with pytest.raises(TesterError, match="TESTER_TOKEN"):
        await TesterClient("http://ict.test", token="zly").status()


async def test_device_error_detail_is_passed_on(transport):
    _, replies = transport
    replies["/api/component"] = httpx.Response(
        503, json={"detail": "Mega nie odpowiada"}
    )
    with pytest.raises(TesterError, match="Mega nie odpowiada"):
        await TesterClient("http://ict.test").measure()


async def test_unconfigured_client_refuses():
    with pytest.raises(TesterError, match="TESTER_URL"):
        await TesterClient("").measure()


def test_settings_read_token_and_hide_it():
    from bom_agent.config import load_settings

    settings = load_settings(
        {
            "PARTDB_API_TOKEN": "t",
            "TESTER_URL": "http://192.0.2.170:8098/",
            "TESTER_TOKEN": "t0k",
        }
    )
    assert settings.tester_url == "http://192.0.2.170:8098"
    assert settings.tester_token == "t0k" and "t0k" not in repr(settings)


def test_ic_in_socket_is_not_a_part():
    from bom_agent import measurement
    m = measurement.from_tester({"kind": "component", "part": "ic", "ok": False, "pins_linked": [2, 3], "id": 5})
    assert m["ok"] is False
    assert m["hint"] == measurement.IC_HINT
    assert "Układ scalony" in m["summary"]


def test_ic_identified_right_away_is_attachable():
    from bom_agent import measurement
    raw = {"kind": "component", "part": "ic", "ok": True, "id": 7,
           "identified": {"id": 8, "ok": True, "pins": 14, "names": ["40106", "7414"]}}
    m = measurement.from_tester(raw)
    assert m["ok"] is True and m["chip_names"] == ["40106", "7414"]
    assert "40106 albo 7414" in m["summary"] and "hint" not in m
    names = [p["name"] for p in measurement.parameters(m)]
    assert "Rozpoznany układ (tester)" in names
    assert measurement.from_tester(m)["chip_names"] == ["40106", "7414"]  # idempotent
