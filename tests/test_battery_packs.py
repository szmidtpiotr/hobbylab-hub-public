"""Self-discharge and packs (stage 14.4)."""

from datetime import UTC, datetime, timedelta

import pytest

from bom_agent import battery_packs as bpk
from tests.test_battery_profiles import hub  # noqa: F401 — the fixture

CELLS = [("A1", 1526), ("A2", 1433), ("A3", 1407), ("A5", 1630), ("A6", 1639), ("A7", 1566), ("A8", 1509)]


def cells():
    return [{"label": label, "mah": mah} for label, mah in CELLS]


def test_3s_makes_two_acceptable_packs_rather_than_one_great_and_one_poor():
    out = bpk.packs(cells(), 3)
    assert [sorted(p["cells"]) for p in out["packs"]] == [["A5", "A6", "A7"], ["A1", "A2", "A8"]]
    assert all(p["spread_pct"] <= 10 for p in out["packs"]) and out["left"] == ["A3"]


def test_2s_and_3s2p():
    assert len(bpk.packs(cells(), 2)["packs"]) == 3
    p = bpk.packs(cells(), 3, 2)["packs"][0]
    assert len(p["groups"]) == 3 and all(len(g) == 2 for g in p["groups"]) and p["spread_pct"] < 5


def test_no_pack_when_cells_differ_too_much():
    out = bpk.packs([{"label": "A1", "mah": 1000}, {"label": "A2", "mah": 2000}], 2)
    assert out["packs"] == [] and out["left"] == ["A1", "A2"]


def series(start, checks):
    def m(i, at, ph, **vals):
        params = [{"key": "phase", "text": ph}] + [{"key": k, "value_num": v} for k, v in vals.items()]
        return {"id": i, "kind": "self_discharge", "taken_at": at.isoformat(), "params": params}

    out = [m(1, start, "start", start_v=4.18)]
    out += [m(10 + d, start + timedelta(days=d), "check", now_v=4.15, drop_mv_day=2.1) for d in checks]
    return out


def test_reminders_after_7_and_14_days():
    start = datetime(2026, 11, 19, 10, 0, tzinfo=UTC)
    assert bpk.self_discharge_state([], start) is None
    s = bpk.self_discharge_state(series(start, []), start + timedelta(days=3))
    assert s["due"]["day"] == 7 and not s["due_now"]
    s = bpk.self_discharge_state(series(start, []), start + timedelta(days=7, minutes=1))
    assert s["due"]["day"] == 7 and s["due_now"]
    s = bpk.self_discharge_state(series(start, [7]), start + timedelta(days=8))
    assert s["due"]["day"] == 14 and not s["due_now"]
    s = bpk.self_discharge_state(series(start, [7, 14]), start + timedelta(days=15))
    assert s["finished"] and s["due"] is None


@pytest.mark.parametrize(("now_v", "state"), [(4.16, "good"), (4.10, "weak"), (3.90, "bad")])
def test_self_discharge_verdict(now_v, state):
    assert bpk.check_values("liion", 1, 4.18, now_v, 14)["state"] == state


def test_api_start_check_due_and_packs(hub):  # noqa: F811
    client, dev, a1, a2, part = hub
    dev.mv = 3900
    res = client.post(f"/api/hub/battery/units/{a2['id']}/self-discharge", json={"phase": "start"})
    assert res.status_code == 409  # not charged: no point
    dev.mv = 4180
    out = client.post(f"/api/hub/battery/units/{a2['id']}/self-discharge", json={"phase": "start"}).json()
    assert out["state"]["start_v"] == 4.18 and out["state"]["due"]["day"] == 7
    due = client.get("/api/hub/battery/due").json()["due"]
    assert due[0]["label"] == "A2" and not due[0]["due_now"]
    dev.mv = 4100  # 80 mV in under a day: a damaged cell
    out = client.post(f"/api/hub/battery/units/{a2['id']}/self-discharge", json={"phase": "check"}).json()
    assert out["values"]["state"] == "bad"
    assert client.get(f"/api/hub/units/{a2['id']}").json()["status"] == "bad"
    packs = client.get(f"/api/hub/battery/parts/{part.id}/packs", params={"series": 1}).json()
    assert [p["cells"] for p in packs["packs"]] == [["A1"]]  # A2 is bad and has no capacity
    assert {s["label"] for s in packs["skipped"]} == {"A2"}
