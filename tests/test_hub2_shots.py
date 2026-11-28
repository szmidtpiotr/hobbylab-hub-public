# ruff: noqa: F811
"""The screenshot-pair page (/hub2-shots/): static files from `<data dir>/hub2-shots/`.

The test app's data dir is the folder that holds hub.db, i.e. `tmp_path`
(see the `client` fixture in test_hub_ui.py), so a dummy page can be put there.
"""

from tests.test_hub_ui import client  # noqa: F401  (fixture, used by name)


def test_shots_page_is_404_with_a_message_when_nothing_is_generated(client):
    got = client.get("/hub2-shots/")
    assert got.status_code == 404
    assert "No screenshot pairs" in got.text


def test_shots_are_served_when_present(client, tmp_path):
    shots = tmp_path / "hub2-shots"
    (shots / "img").mkdir(parents=True)
    (shots / "index.html").write_text("<html>pairs</html>", encoding="utf-8")
    (shots / "img" / "a.png").write_bytes(b"\x89PNG-dummy")
    page = client.get("/hub2-shots/")
    assert page.status_code == 200 and "pairs" in page.text
    assert page.headers["cache-control"] == "no-cache"
    image = client.get("/hub2-shots/img/a.png")
    assert image.status_code == 200 and image.content == b"\x89PNG-dummy"
    assert image.headers["cache-control"] == "no-cache"
    assert client.get("/hub2-shots/img/missing.png").status_code == 404


def test_shots_without_slash_redirect(client):
    got = client.get("/hub2-shots", follow_redirects=False)
    assert got.status_code == 301 and got.headers["location"] == "/hub2-shots/"


def test_shots_path_traversal_is_404(client, tmp_path):
    (tmp_path / "hub2-shots").mkdir()
    (tmp_path / "hub2-shots" / "index.html").write_text("x", encoding="utf-8")
    # hub.db sits next to the shots directory: it must not be reachable.
    assert (tmp_path / "hub.db").exists()
    assert client.get("/hub2-shots/../hub.db").status_code == 404
    assert client.get("/hub2-shots/%2e%2e/hub.db").status_code == 404
    assert client.get("/hub2-shots/..%2fhub.db").status_code == 404
    assert client.get("/hub2-shots/%2e%2e/%2e%2e/bom_agent/web.py").status_code == 404


def test_old_and_new_hub_routes_still_answer(client):
    assert client.get("/hub/").status_code == 200
    assert client.get("/hub2/").status_code == 200
    assert client.get("/hub2/core.js").status_code == 200
    assert client.get("/hub", follow_redirects=False).headers["location"] == "/hub/"
    assert client.get("/hub2", follow_redirects=False).headers["location"] == "/hub2/"
