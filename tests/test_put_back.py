"""P1.3 — "Put back 1": the mirror of "Took 1" (`POST …/take`), same rules."""

from tests.test_hub_ui import client  # noqa: F401  (client is a fixture, used by name)


def _q(client, part):  # noqa: F811
    return client.get(f"/api/warsztat/parts/{part}").json()["row"]["q"]


def test_put_back_adds_one_piece_and_carries_its_batch(client):  # noqa: F811
    before = _q(client, 126)
    out = client.post("/api/warsztat/parts/126/put-back")
    assert out.status_code == 200
    body = out.json()
    assert body["row"]["q"] == {"k": "exact", "n": before["n"] + 1}
    # The same history mechanism as every card write: "Undo" takes it back.
    assert body["batch"]
    assert client.post(f"/api/history/{body['batch']}/undo").status_code == 200
    assert _q(client, 126) == before


def test_take_then_put_back_returns_to_the_same_amount(client):  # noqa: F811
    before = _q(client, 126)
    client.post("/api/warsztat/parts/126/take")
    client.post("/api/warsztat/parts/126/put-back")
    assert _q(client, 126) == before


def test_a_piece_can_be_put_back_when_all_were_taken(client):  # noqa: F811
    # Exact zero is "all taken", not "no stock": the part is still there to
    # return a piece to.
    n = _q(client, 126)["n"]
    for _ in range(n):
        assert client.post("/api/warsztat/parts/126/take").status_code == 200
    assert _q(client, 126) == {"k": "exact", "n": 0}
    out = client.post("/api/warsztat/parts/126/put-back")
    assert out.status_code == 200 and out.json()["row"]["q"] == {"k": "exact", "n": 1}


def test_put_back_follows_the_quantity_kinds_of_taking(client):  # noqa: F811
    # An approximate amount ("about 200") has no count to add to — taking
    # refuses it, and so does putting back.
    assert client.post("/api/warsztat/parts/127/take").status_code == 409
    refused = client.post("/api/warsztat/parts/127/put-back")
    assert refused.status_code == 409
    assert "co do sztuki" in refused.json()["detail"]
    assert _q(client, 127)["k"] == "approx"
    # A catalogue entry with no stock at all: nothing to return a piece to.
    assert client.post("/api/warsztat/parts/128/take").status_code == 409
    assert client.post("/api/warsztat/parts/128/put-back").status_code == 409
    assert _q(client, 128)["k"] == "none"
