"""SPA fallback must serve the app without shadowing APIs, missing assets, or ops endpoints."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from c2o_common.spa import mount_spa


@pytest.fixture
def client(tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<!doctype html><title>app</title>", encoding="utf-8")
    (static / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("outside the static root", encoding="utf-8")

    app = FastAPI()

    @app.get("/v2/ping")
    def ping():
        return {"ok": True}

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    mount_spa(app, static)
    return TestClient(app)


def test_root_and_client_routes_serve_index_without_cache(client):
    root = client.get("/")
    assert root.status_code == 200 and "<title>app</title>" in root.text
    assert root.headers["cache-control"] == "no-cache"

    route = client.get("/orders/ORD-10245")
    assert route.status_code == 200 and "<title>app</title>" in route.text


def test_explicit_routes_win_over_the_fallback(client):
    assert client.get("/v2/ping").json() == {"ok": True}
    assert client.get("/healthz").json() == {"status": "ok"}


@pytest.mark.parametrize("path", ["/v2/typo", "/v1/unknown", "/api/missing", "/docs/nothing", "/metrics/extra"])
def test_reserved_prefixes_are_json_404_never_index(client, path):
    response = client.get(path)
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert "<title>" not in response.text


def test_missing_asset_is_json_404(client):
    response = client.get("/assets/does-not-exist.js")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")


def test_existing_asset_is_served_with_long_cache(client):
    response = client.get("/assets/app.js")
    assert response.status_code == 200
    assert "immutable" in response.headers["cache-control"]


def test_asset_path_traversal_is_refused(client):
    response = client.get("/assets/..%2Fsecret.txt")
    assert response.status_code == 404
    assert "outside the static root" not in response.text


def test_missing_file_extension_at_client_route_is_json_404(client):
    response = client.get("/favicon.ico")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
