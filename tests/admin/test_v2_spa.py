from pathlib import Path
import shutil

from fastapi.testclient import TestClient
import pytest

from dzmm_bot.admin import app as admin_app


@pytest.fixture
def spa(tmp_path, monkeypatch):
    root = tmp_path / "admin"
    bundle = root / "static" / "app"
    (bundle / "assets").mkdir(parents=True)
    (bundle / "index.html").write_text('<!doctype html><html><div id="app">V2</div></html>')
    (bundle / "assets" / "sample.js").write_text('console.log("v2");')
    (bundle / "assets" / "sample.css").write_text('body { color: indigo; }')
    (root / "templates").mkdir()
    shutil.copyfile(admin_app._ROOT / "templates" / "index.html", root / "templates" / "index.html")
    (root / "secret.txt").write_text("must not be served")
    monkeypatch.setattr(admin_app, "_ROOT", root)
    with TestClient(admin_app.create_app("test-secret", object(), repository=object(), profile_upload_dir=tmp_path / "uploads")) as client:
        yield client, root


@pytest.mark.parametrize("path", ["/", "/overview", "/stocks", "/relationships", "/newcomer", "/games/star-disk", "/login", "/v2", "/v2/", "/v2/overview", "/v2/games", "/v2/login", "/v2/nested/client/route"])
def test_v2_spa_entry_and_history_fallback(spa, path):
    client, _ = spa
    response = client.get(path, follow_redirects=False)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert 'id="app"' in response.text


@pytest.mark.parametrize(("name", "mime"), [("sample.js", "javascript"), ("sample.css", "text/css")])
def test_v2_serves_assets_with_correct_mime(spa, name, mime):
    client, root = spa
    for prefix in ("/v2/assets/", "/static/app/assets/"):
        response = client.get(prefix + name)
        assert response.status_code == 200
        assert mime in response.headers["content-type"]
        assert response.content == (root / "static" / "app" / "assets" / name).read_bytes()


@pytest.mark.parametrize("path", [
    "/v2/%2e%2e/secret.txt",
    "/v2/assets/%2e%2e/%2e%2e/%2e%2e/secret.txt",
    "/v2/%2e%2e%5csecret.txt",
    "/v2/C:%5cWindows%5cwin.ini",
    "/v2//secret.txt",
    "/v2/assets/missing.js",
    "/v2/missing.css",
    "/v2/%00",
])
def test_v2_rejects_traversal_and_missing_assets(spa, path):
    client, _ = spa
    response = client.get(path)
    assert response.status_code == 404
    assert "must not be served" not in response.text


def test_v2_rejects_symlink_outside_bundle(spa):
    client, root = spa
    link = root / "static" / "app" / "assets" / "escape.txt"
    try:
        link.symlink_to(root / "secret.txt")
    except OSError:
        pytest.skip("Creating symlinks requires Windows Developer Mode or symlink privileges")
    assert client.get("/v2/assets/escape.txt").status_code == 404


def test_v2_reports_missing_build(spa):
    client, root = spa
    (root / "static" / "app" / "index.html").unlink()
    assert client.get("/v2/overview").status_code == 503


@pytest.mark.parametrize("path", ["/legacy", "/legacy/"])
def test_legacy_fallback_and_api_auth_are_unchanged(spa, path):
    client, _ = spa
    response = client.get(path)
    assert response.status_code == 200
    assert 'id="last-heartbeat"' in response.text
    assert 'src="/static/admin.js"' in response.text
    assert client.get("/api/status").status_code == 401
    assert client.get("/api/auth/me", headers={"X-Admin-Token": "test-secret"}).json()["role"] == "super_admin"
    assert client.get("/api/auth/me", headers={"X-Admin-Token": "test-secret", "X-Admin-Session": "both"}).status_code == 401


def test_real_build_contains_v2_asset_references():
    root = Path(__file__).resolve().parents[2] / "src/dzmm_bot/admin/static/app"
    entry = (root / "index.html").read_text(encoding="utf-8")
    import re
    assets = re.findall(r'(?:src|href)="(/static/app/assets/[^\"]+)"', entry)
    assert assets, "Run pnpm build in admin-web before packaging"
    for asset in assets:
        assert (root / asset.removeprefix("/static/app/")).is_file()


@pytest.mark.parametrize(
    ("path", "expected_status"),
    [
        ("/api/does-not-exist", 404),
        ("/static/missing.js", 404),
        ("/static/app/missing", 404),
        ("/static/app/assets/missing.js", 404),
        ("/login-console/missing", 401),
        ("/legacy/missing", 404),
        ("/healthz/missing", 404),
        ("/unknown", 404),
        ("/stocks/nested", 404),
    ],
)
def test_spa_does_not_capture_backend_or_unknown_routes(spa, path, expected_status):
    client, _ = spa
    response = client.get(path)
    assert response.status_code == expected_status
    assert 'id="app"' not in response.text
