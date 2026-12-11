import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mailroom.config import Settings
from mailroom.main import create_app

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def dist(tmp_path):
    """A pretend `npm run build` output, next to a secret file that must never be served."""
    site = tmp_path / "site"
    (site / "assets").mkdir(parents=True)
    (site / "index.html").write_text("<!doctype html><title>Mailroom</title><div id=root></div>")
    (site / "assets" / "app-3f9a1c.js").write_text("console.log('app')")
    (site / "assets" / "app-77b2.css").write_text("body{}")
    (site / "manifest.webmanifest").write_text('{"name": "Mailroom"}')
    (site / "sw.js").write_text("self.addEventListener('fetch', () => {})")
    (tmp_path / "secret.txt").write_text("top secret")
    return site


@pytest.fixture
def client(dist):
    return TestClient(create_app(Settings(frontend_dir=dist)), follow_redirects=False)


def test_the_app_is_served_under_app_with_a_strict_policy(client):
    r = client.get("/app/")
    assert r.status_code == 200 and "<title>Mailroom</title>" in r.text
    assert r.headers["cache-control"] == "no-cache"                      # a new release is picked up immediately
    csp = r.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp and "object-src 'none'" in csp
    assert "unsafe-inline" not in csp and "unsafe-eval" not in csp


def test_client_side_routes_get_the_app(client):
    for path in ("/app/documents/123", "/app/due", "/app/admin/users"):
        r = client.get(path)
        assert r.status_code == 200 and "<div id=root>" in r.text, path


def test_hashed_assets_are_cacheable_for_a_year(client):
    r = client.get("/app/assets/app-3f9a1c.js")
    assert r.status_code == 200 and r.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert "javascript" in r.headers["content-type"]
    assert client.get("/app/assets/app-77b2.css").headers["content-type"].startswith("text/css")


def test_a_missing_asset_is_a_404_not_an_html_page(client):
    assert client.get("/app/assets/gone-1234.js").status_code == 404
    assert client.get("/app/missing.js").status_code == 404
    assert client.get("/app/pics/logo.png").status_code == 404


def test_root_level_files_are_served_but_not_cached_forever(client):
    r = client.get("/app/manifest.webmanifest")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    assert "content-security-policy" not in r.headers                   # the policy belongs on the page, not on every file


@pytest.mark.parametrize("path", ["/app/../secret.txt", "/app/%2e%2e/secret.txt", "/app/..%2Fsecret.txt",
                                  "/app/assets/../../secret.txt", "/app/assets/%2e%2e/%2e%2e/secret.txt"])
def test_nothing_outside_the_build_directory_can_be_read(client, path):
    r = client.get(path)
    assert "top secret" not in r.text


def test_root_and_bare_app_redirect_to_the_app(client):
    assert client.get("/").headers["location"] == "/app/"
    assert client.get("/app").headers["location"] == "/app/"


def test_the_json_api_is_not_shadowed(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/documents").status_code == 401


def test_security_headers_still_apply(client):
    r = client.get("/app/")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"


def test_the_frontend_routes_are_not_part_of_the_api_schema(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert not any(p.startswith("/app") or p == "/" for p in paths)


def test_without_a_frontend_directory_only_the_api_is_served(tmp_path):
    api_only = TestClient(create_app(Settings()), follow_redirects=False)
    assert api_only.get("/app/").status_code == 404 and api_only.get("/").status_code == 404
    empty = TestClient(create_app(Settings(frontend_dir=tmp_path)), follow_redirects=False)   # no index.html inside
    assert empty.get("/app/").status_code == 404


def test_the_committed_openapi_file_matches_the_real_api():
    """The frontend's types are generated from frontend/openapi.json. If this fails: python scripts/export_openapi.py,
    then `npm run gen:api` in frontend/."""
    committed = json.loads((ROOT / "frontend" / "openapi.json").read_text(encoding="utf-8"))
    assert committed == create_app().openapi()


def test_the_manifest_has_its_own_content_type(client):
    r = client.get("/app/manifest.webmanifest")
    assert r.headers["content-type"].startswith("application/manifest+json")
    assert r.headers["cache-control"] == "no-cache"


def test_the_service_worker_is_never_cached_by_the_browser(client):
    """A cached worker script would make updates impossible to roll out."""
    r = client.get("/app/sw.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    assert r.headers["cache-control"] == "no-cache"


def test_a_share_that_reaches_the_server_lands_on_the_add_screen_not_on_an_error(client):
    big = b"\xff\xd8\xff" + b"0" * 2_000_000                      # a real photo is bigger than an ordinary request may be
    r = client.post("/app/share", files={"photos": ("p.jpg", big, "image/jpeg")})
    assert r.status_code == 303 and r.headers["location"] == "/app/add"


def test_the_committed_manifest_is_a_valid_installable_manifest():
    """What browsers check before offering to install, and where the share target must live."""
    manifest = json.loads((ROOT / "frontend" / "public" / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["name"] and manifest["short_name"]
    assert manifest["display"] == "standalone"
    assert manifest["start_url"].startswith(manifest["scope"])
    sizes = {(i["sizes"], i.get("purpose", "any")) for i in manifest["icons"]}
    assert ("192x192", "any") in sizes and ("512x512", "any") in sizes and ("512x512", "maskable") in sizes
    for icon in manifest["icons"]:                                          # every icon file exists, under the app's own prefix
        assert icon["src"].startswith("/app/")
        assert (ROOT / "frontend" / "public" / icon["src"].removeprefix("/app/")).is_file(), icon["src"]
    target = manifest["share_target"]
    assert target["action"].startswith(manifest["scope"]) and target["method"] == "POST"
    assert target["enctype"] == "multipart/form-data"
    assert target["params"]["files"][0]["name"] == "photos"                  # the service worker reads the field called "photos"


def test_the_service_worker_and_manifest_agree_on_the_share_field():
    sw = (ROOT / "frontend" / "public" / "sw.js").read_text(encoding="utf-8")
    assert 'form.getAll("photos")' in sw and '"/app/share"' in sw
