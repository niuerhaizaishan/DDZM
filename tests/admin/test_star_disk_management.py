from datetime import datetime
from io import BytesIO
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from dzmm_bot.admin.app import create_app as create_admin
from dzmm_bot.admin.core_client import CoreClient
from dzmm_bot.admin.repository import AdminRepository
from dzmm_bot.core.app import create_app as create_core
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import Base


PREFIX = "/api/game/star-disk"
AUTH = {"X-Admin-Token": "admin-test"}
NOW = datetime(2026, 11, 21, 12, tzinfo=ZoneInfo("Asia/Shanghai"))


@pytest.fixture
def context(monkeypatch):
    monkeypatch.setattr("dzmm_bot.admin.app.beijing_now", lambda: NOW)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    core = TestClient(create_core(CoreRepository(sessions), "core-test", clock=lambda: NOW))

    def dispatch(request):
        response = core.request(request.method, request.url.path, params=request.url.params,
                                content=request.content, headers=dict(request.headers))
        return httpx.Response(response.status_code, content=response.content, headers=dict(response.headers))

    transport = httpx.Client(base_url="http://core", headers={"X-Core-Token": "core-test"},
                             transport=httpx.MockTransport(dispatch))
    admin_repo = AdminRepository(sessions)
    app = create_admin("admin-test", CoreClient("http://core", "core-test", client=transport),
                       repository=admin_repo)
    with TestClient(app) as admin:
        yield admin, admin_repo
    transport.close()
    core.close()
    engine.dispose()


def mutation(auth=AUTH):
    return {**auth, "Idempotency-Key": str(uuid4())}


def test_admin_settings_real_proxy_and_versioned_replay(context):
    admin, _ = context
    assert admin.get(PREFIX + "/config").status_code == 401
    config = admin.get(PREFIX + "/config", headers=AUTH).json()
    assert len(config["rows"]) == 35
    payload = {"enabled": False, "turn_timeout_seconds": 120,
               "settings_version": config["settings_version"]}
    headers = mutation()
    saved = admin.put(PREFIX + "/settings", headers=headers, json=payload)
    assert saved.status_code == 200, saved.text
    assert saved.json()["turn_timeout_seconds"] == 120
    assert saved.json()["settings_version"] == payload["settings_version"] + 1
    assert admin.put(PREFIX + "/settings", headers=headers, json=payload).json() == saved.json()
    assert admin.put(PREFIX + "/settings", headers=mutation(), json=payload).status_code == 409
    assert admin.put(PREFIX + "/settings", headers=mutation(),
                     json={**payload, "actor": "forged"}).status_code == 422


def test_admin_saves_a_configured_game_notice(context):
    admin, _ = context
    config = admin.get(PREFIX + "/config", headers=AUTH).json()
    payload = {"enabled": True, "penalty_notice": "review",
               "settings_version": config["settings_version"]}
    assert admin.put(PREFIX + "/settings", headers=mutation(),
                     json={**payload, "penalty_notice": "unknown"}).status_code == 422
    response = admin.put(PREFIX + "/settings", headers=mutation(), json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["penalty_notice"] == "review"
    assert response.json()["penalty_notices"]["review"] == "本轮投票结果已公示。"


def test_admin_can_edit_vote_notice_with_player_variables(context):
    admin, _ = context
    config = admin.get(PREFIX + "/config", headers=AUTH).json()
    template = "第{轮次}轮：{玩家编号}号 {玩家名字}收到{确认人数}/{总人数}票。\n请等待 /继续。"
    payload = {"enabled": True, "settings_version": config["settings_version"], "penalty_notice_template": template}
    headers = mutation()
    saved = admin.put(PREFIX + "/settings", headers=headers, json=payload)
    assert saved.status_code == 200, saved.text
    assert saved.json()["penalty_notice_template"] == template
    assert "玩家编号" in saved.json()["penalty_notice_variables"]
    assert saved.json()["version"] == config["version"]
    assert admin.put(PREFIX + "/settings", headers=headers, json=payload).json() == saved.json()
    assert admin.put(PREFIX + "/settings", headers=mutation(), json=payload).status_code == 409


@pytest.mark.parametrize("template", ["", "   ", "x" * 2001, "{未知玩家}", "{玩家编号.__class__}", "{玩家编号!r}", "{玩家编号:999999}", "{玩家编号", "{}", "无效\x00文字"])
def test_invalid_notice_template_does_not_change_saved_announcement(context, template):
    admin, _ = context
    before = admin.get(PREFIX + "/config", headers=AUTH).json()
    result = admin.put(PREFIX + "/settings", headers=mutation(), json={"enabled": True,
        "settings_version": before["settings_version"], "penalty_notice_template": template})
    assert result.status_code == 422, result.text
    after = admin.get(PREFIX + "/config", headers=AUTH).json()
    assert after["settings_version"] == before["settings_version"]
    assert after["penalty_notice_template"] == before["penalty_notice_template"]


def test_edit_preview_publish_and_different_operator(context):
    admin, accounts = context
    info = admin.get(PREFIX + "/config", headers=AUTH).json()
    info["rows"][0]["content"] = "编辑后的四象说明"
    preview = admin.post(PREFIX + "/preview", headers=AUTH,
                         json={"base_version": info["version"], "rows": info["rows"]})
    assert preview.status_code == 200, preview.text
    assert len(preview.json()["changes"]) == 1
    assert admin.get(PREFIX + "/config", headers=AUTH).json()["version"] == info["version"]
    batch = preview.json()["batch_id"]
    account = accounts.create_account("star-editor", "test-password-123")
    token = accounts.create_session(account.id, NOW)
    other = {"X-Admin-Session": token}
    assert admin.post(PREFIX + "/confirm/" + batch, headers=mutation(other)).status_code == 404
    publish_headers = mutation()
    published = admin.post(PREFIX + "/confirm/" + batch, headers=publish_headers)
    assert published.status_code == 200, published.text
    assert published.json()["version"] == info["version"] + 1
    assert admin.post(PREFIX + "/confirm/" + batch, headers=publish_headers).json() == published.json()
    current = admin.get(PREFIX + "/config", headers=AUTH).json()
    assert current["rows"][0]["content"] == "编辑后的四象说明"
    assert admin.post(PREFIX + "/preview", headers=AUTH,
                      json={"base_version": info["version"], "rows": info["rows"]}).status_code == 409


def test_excel_export_import_and_invalid_upload(context):
    admin, _ = context
    response = admin.get(PREFIX + "/workbook", headers=AUTH)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/vnd.openxmlformats")
    book = load_workbook(BytesIO(response.content))
    assert book.sheetnames == ["四象", "星宿", "灯色", "元信息"]
    book["星宿"]["D2"] = "新的任务说明"
    stream = BytesIO()
    book.save(stream)
    book.close()
    preview = admin.post(PREFIX + "/workbook/preview", headers=AUTH, content=stream.getvalue())
    assert preview.status_code == 200, preview.text
    assert preview.json()["errors"] == []
    assert preview.json()["changes"][0]["id"] == "N01"
    batch = preview.json()["batch_id"]
    assert admin.post(PREFIX + "/confirm/" + batch, headers=mutation()).status_code == 200
    assert admin.post(PREFIX + "/workbook/preview", headers=AUTH, content=b"invalid").status_code == 422
    huge = admin.post(PREFIX + "/workbook/preview", headers=AUTH, content=b"x" * (5 * 1024 * 1024 + 1))
    assert huge.status_code == 413


def test_navigation_and_module_are_reachable(context):
    admin, _ = context
    page = admin.get("/legacy/").text
    assert 'data-view="star-disk"' in page
    assert 'id="group-chat-game-star-disk"' in page
    assert 'id="star-disk-session-card"' in page
    script = admin.get("/static/star-disk.js")
    assert script.status_code == 200
    assert "export async function loadStarDisk" in script.text
