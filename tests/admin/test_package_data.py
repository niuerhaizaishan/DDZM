import re
import tomllib
from pathlib import Path


def test_admin_web_assets_are_declared_as_package_data():
    project = tomllib.loads(Path("pyproject.toml").read_text())

    assert project["tool"]["setuptools"]["package-data"]["dzmm_bot"] == [
        "admin/static/*.css",
        "admin/static/*.js",
        "admin/templates/*.html",
        "admin/static/workstation/*.png",
        "admin/static/app/*",
        "admin/static/app/**/*",
    ]


def test_packaged_admin_assets_include_red_packet_settings_surface():
    root = Path(__file__).resolve().parents[2]
    page = (root / "src/dzmm_bot/admin/templates/index.html").read_text()
    script = (root / "src/dzmm_bot/admin/static/admin.js").read_text()

    assert 'id="red-packet-settings-card"' in page
    assert 'id="red-packet-settings-modal"' in page
    assert 'id="save-red-packet-settings"' in page
    assert 'requestGame("/api/game/red-packet/settings")' in script
    assert 'method: "PATCH"' in script


def test_packaged_admin_assets_include_multi_group_surface():
    root = Path(__file__).resolve().parents[2]
    page = (root / "src/dzmm_bot/admin/templates/index.html").read_text()

    assert 'id="group-chats-view"' in page
    assert 'id="group-chat-modal"' in page
    assert 'id="employee-group-message-filter"' in page


def test_admin_share_links_use_the_aikda_node():
    root = Path(__file__).resolve().parents[2]
    page = (root / "src/dzmm_bot/admin/templates/index.html").read_text()
    script = (root / "src/dzmm_bot/admin/static/admin.js").read_text()

    assert "https://www.aikda.com/invite/" in script
    assert "https://www.aikda.com/novel/" in script
    assert "https://www.aikda.com/novel/" in page
    assert "ivorune.xyz" not in script
    assert "ivorune.xyz" not in page


def test_admin_bundle_contains_dark_market_controls():
    root = Path(__file__).resolve().parents[2]
    page = (root / "src/dzmm_bot/admin/templates/index.html").read_text()
    script = (root / "src/dzmm_bot/admin/static/admin.js").read_text()

    assert 'data-view="dark-market"' in page
    assert 'id="dark-market-settings-card"' in page
    assert 'id="dark-market-listings"' in page
    assert 'id="dark-market-settings-modal"' in page
    assert "/api/game/dark-market/listings" in script
    assert "force-delist-dark-market" in script
    assert 'awaiting_receipt: "待确认收货"' in script
    assert 'complaint_pending: "投诉审核中"' in script
    assert 'complained: "投诉成立"' in script
    assert "seller_employee_number" in script
    assert "receipt_deadline" in script
    assert "receipt_resolved_at" in script


def test_admin_bundle_contains_shop_card_controls():
    root = Path(__file__).resolve().parents[2]
    page = (root / "src/dzmm_bot/admin/templates/index.html").read_text()
    script = (root / "src/dzmm_bot/admin/static/admin.js").read_text()

    assert 'id="group-chat-adult-shop-enabled"' in page
    assert 'id="shop-purchase-log"' in page
    assert 'id="shop-scene-job-list"' in page
    assert 'id="shop-common-state-list"' in page
    assert "/api/game/shop/activity" in script
    assert "data-retry-shop-scene" in script
    assert "data-end-shop-state" in script


def test_admin_mutations_do_not_call_unqualified_crypto_random_uuid():
    root = Path(__file__).resolve().parents[2]
    script = (root / "src/dzmm_bot/admin/static/admin.js").read_text(encoding="utf-8")

    assert re.search(r"(?<![\w.])crypto\.randomUUID\(", script) is None

    for source_file in (root / "admin-web/src").rglob("*"):
        if source_file.is_file() and source_file.suffix in {".ts", ".tsx", ".js", ".vue"}:
            content = source_file.read_text(encoding="utf-8")
            assert re.search(r"(?<![\w.])crypto\.randomUUID\(", content) is None, str(source_file)

    built_assets = sorted((root / "src/dzmm_bot/admin/static/app/assets").glob("*.js"))
    assert built_assets
    for asset in built_assets:
        content = asset.read_text(encoding="utf-8")
        assert re.search(r"(?<![\w.])crypto\.randomUUID\(", content) is None, str(asset)
