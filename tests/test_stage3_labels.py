"""P3.6 — one label sheet: the defaults a unit's label sheet starts from."""

from tests.test_labels_api import FakeRelay, client  # noqa: F401  (the fixture)


def _unit(client, label="S9"):  # noqa: F811
    (unit,) = client.post("/api/hub/parts/126/units", json={"labels": [label]}).json()[
        "added"
    ]
    return unit


def test_unit_defaults_have_the_shape_of_the_part_defaults(client):  # noqa: F811
    unit = _unit(client)
    part = client.get("/api/hub/labels/defaults", params={"part_id": 126}).json()
    out = client.get(f"/api/hub/units/{unit['id']}/label/defaults").json()
    assert set(part) <= set(out)  # everything the sheet reads from the part's defaults
    assert out["label"] == "S9"
    assert set(out["fields"]) == set(part["fields"])
    assert "S9" in out["fields"]["number"]
    assert [t["id"] for t in out["templates"]] == ["strip", "bag"]
    assert {t["id"]: t["tape_mm"] for t in out["templates"]} == {"strip": 12, "bag": 29}
    assert out["labeled"] is None
    assert (
        out["printer"] is None and out["suggested"] == "strip"
    )  # no bench in the test


def test_unit_defaults_follow_the_loaded_roll(client):  # noqa: F811
    unit = _unit(client)

    async def relay(module, method, path, query, headers, body):
        async def chunks():
            yield b'{"media": "29"}'

        return 200, {"content-type": "application/json"}, chunks()

    client.app.state.benches.relay = relay
    out = client.get(f"/api/hub/units/{unit['id']}/label/defaults").json()
    assert out["printer"] == {"media": "29"} and out["suggested"] == "bag"

    # a roll no unit template fits (the 62 mm one): still a unit template
    async def wide(module, method, path, query, headers, body):
        async def chunks():
            yield b'{"media": "62"}'

        return 200, {"content-type": "application/json"}, chunks()

    client.app.state.benches.relay = wide
    assert (
        client.get(f"/api/hub/units/{unit['id']}/label/defaults").json()["suggested"]
        == "strip"
    )


def test_unit_defaults_missing_unit_is_404(client):  # noqa: F811
    assert client.get("/api/hub/units/999999/label/defaults").status_code == 404


def test_existing_label_endpoints_are_unchanged(client):  # noqa: F811
    unit = _unit(client, "S8")
    relay = FakeRelay()
    client.app.state.benches.relay = relay
    part = client.get("/api/hub/labels/defaults", params={"part_id": 126}).json()
    assert {t["id"] for t in part["templates"]} == {"strip", "bag", "large"}
    # the unit endpoints still take only {template}
    assert client.post(
        f"/api/hub/units/{unit['id']}/label/print", json={"template": "bag"}
    ).json() == {"ok": True}
    assert (
        client.post(
            f"/api/hub/units/{unit['id']}/label/preview", json={"template": "large"}
        ).status_code
        == 422
    )
    assert client.post(
        "/api/hub/labels/print", json={"part_id": 126, "template": "bag"}
    ).json()["ok"]
