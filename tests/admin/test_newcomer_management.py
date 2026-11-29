from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from dzmm_bot.admin.app import create_app
from dzmm_bot.admin.core_client import CoreClient
from dzmm_bot.admin.repository import AdminRepository
from dzmm_bot.core import newcomer
from dzmm_bot.core.newcomer_admin import install_newcomer_admin_routes
from dzmm_bot.core.newcomer_models import NewcomerOutage
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import Base, beijing_now


NOW = datetime(2026, 11, 21, 12, tzinfo=ZoneInfo("Asia/Shanghai"))


def context():
    engine = create_engine("sqlite+pysqlite:///:memory:",
                           connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    repo = CoreRepository(factory)
    app = FastAPI()

    def authorize(x_core_token: str | None = Header(None)):
        if x_core_token != "core-token":
            raise HTTPException(401, "unauthorized")

    install_newcomer_admin_routes(app, repo, authorize, lambda: NOW)
    core_client = TestClient(app, headers={"X-Core-Token": "core-token"})
    def dispatch(request):
        response = core_client.request(request.method, request.url.path,
                                       params=request.url.params, content=request.content,
                                       headers={"Content-Type": "application/json"})
        return httpx.Response(response.status_code, content=response.content,
                              headers={"Content-Type": "application/json"})

    transport = httpx.MockTransport(dispatch)
    proxy = CoreClient("http://testserver", "core-token", client=httpx.Client(
        base_url="http://testserver", transport=transport))
    admin = TestClient(create_app("admin-token", proxy, repository=AdminRepository(factory)))
    return admin, core_client, repo, factory


def mutation(version=None, key=None):
    result = {"X-Admin-Token": "admin-token", "Idempotency-Key": key or str(uuid4())}
    if version is not None:
        result["If-Match"] = str(version)
    return result


def test_name_prefixes_default_normalization_roundtrip_and_disable():
    admin, _, _, _ = context()
    headers = {"X-Admin-Token": "admin-token"}
    url = "/api/game/newcomer/settings"
    info = admin.get(url, headers=headers).json()["settings"]
    assert info["blocked_name_prefixes"] == ["游客", "用户", "DZMM", "u26"]
    response = admin.post(url, json={"blocked_name_prefixes": [" 测试 ", "DzMm", "dzmm"]},
                          headers=mutation(info["version"]))
    assert response.status_code == 200, response.text
    assert response.json()["settings"]["blocked_name_prefixes"] == ["测试", "DzMm"]
    info = admin.get(url, headers=headers).json()["settings"]
    assert info["blocked_name_prefixes"] == ["测试", "DzMm"]
    response = admin.post(url, json={"blocked_name_prefixes": []}, headers=mutation(info["version"]))
    assert response.status_code == 200, response.text
    assert admin.get(url, headers=headers).json()["settings"]["blocked_name_prefixes"] == []


@pytest.mark.parametrize("invalid", [None, "用户", [""], ["   "], [7], [False],
                                      ["a\nb"], ["a\rb"], ["x" * 65], ["x"] * 101])
def test_name_prefix_settings_reject_invalid_input_without_changing_settings(invalid):
    admin, _, _, _ = context()
    headers = {"X-Admin-Token": "admin-token"}
    url = "/api/game/newcomer/settings"
    before = admin.get(url, headers=headers).json()
    response = admin.post(url, json={"blocked_name_prefixes": invalid}, headers=mutation(0))
    assert response.status_code == 422, response.text
    assert admin.get(url, headers=headers).json() == before


def test_newcomer_settings_auth_version_and_replay():
    admin, core, _, _ = context()
    assert admin.get("/api/game/newcomer/settings").status_code == 401
    assert core.get("/internal/game/newcomer/settings", headers={"X-Core-Token": "wrong"}).status_code == 401
    info = admin.get("/api/game/newcomer/settings", headers={"X-Admin-Token": "admin-token"}).json()
    assert info["settings"]["enabled"] is False
    assert len(info["settings"]["task_labels"]) == 20
    assert info["settings"]["task_labels"]["v2:4-4"] == "捧个钱场"
    assert info["settings"]["task_labels"]["v2:2-2"] == "认识股市"
    assert "/股市" in info["settings"]["instructions"]["v2:2-2"]
    assert info["completion_conditions"]["v2:2-2"] == "在开放股市的群里发送 /股市，成功查看股票列表。"
    assert all(routes == ["primary"] for routes in info["available_routes"].values())
    assert [group["name"] for group in info["task_groups"]] == ["入职报到", "了解公司", "升职加薪", "真正摸鱼"]
    assert [len(group["tasks"]) for group in info["task_groups"]] == [5, 5, 5, 5]
    assert [task for group in info["task_groups"] for task in group["tasks"]] == info["task_order"]
    assert [info["task_numbers"][slot] for slot in info["task_order"]] == [
        f"{stage}-{number}"
        for stage in range(1, 5)
        for number in range(1, 6)
    ]
    headers = mutation(0)
    saved = admin.post("/api/game/newcomer/settings", json={"enabled": True}, headers=headers)
    assert saved.status_code == 200, saved.text
    assert saved.json()["settings"]["version"] == 1
    assert saved.json()["settings"]["starts_at"] == NOW.isoformat()
    replay = admin.post("/api/game/newcomer/settings", json={"enabled": True}, headers=headers)
    assert replay.json() == saved.json()
    stale = admin.post("/api/game/newcomer/settings", json={"hours": 48}, headers=mutation(0))
    assert stale.status_code == 409
    spoof = admin.post("/api/game/newcomer/settings", json={"actor": "someone"}, headers=mutation(1))
    assert spoof.status_code == 422


def test_newcomer_outage_is_shared_and_idempotent():
    admin, _, repo, factory = context()
    admin.post("/api/game/newcomer/settings", json={"enabled": True}, headers=mutation(0))
    user, _ = repo.create_user("new-player", "新人", NOW, 0)
    with factory.begin() as session:
        newcomer.enroll(session, user.id, NOW)
    # The API rejects future and per-person adjustment requests.
    bad = admin.post("/api/game/newcomer/outages", json={"start": NOW.isoformat(),
        "end": (NOW + timedelta(hours=1)).isoformat(), "reason": "故障"}, headers=mutation())
    assert bad.status_code == 422
    spoof = admin.post("/api/game/newcomer/outages", json={"start": NOW.isoformat(),
        "end": NOW.isoformat(), "reason": "故障", "user_id": str(user.id)}, headers=mutation())
    assert spoof.status_code == 422
    payload = {"start": (NOW - timedelta(hours=2)).isoformat(),
               "end": (NOW - timedelta(hours=1)).isoformat(), "reason": "数据库故障"}
    headers = mutation()
    saved = admin.post("/api/game/newcomer/outages", json=payload, headers=headers)
    assert saved.status_code == 200, saved.text
    assert saved.json()["affected_count"] == 0
    assert admin.post("/api/game/newcomer/outages", json=payload, headers=headers).json() == saved.json()
    with factory() as session:
        assert len(list(session.scalars(select(NewcomerOutage)))) == 1
    detail = admin.get(f"/api/game/newcomer/players/{user.id}", headers={"X-Admin-Token": "admin-token"})
    assert detail.json()["earned"] == 5
    retried = admin.post(f"/api/game/newcomer/players/{user.id}/retry", headers=mutation())
    assert retried.status_code == 200
    assert retried.json()["player"]["earned"] == 5


def test_saved_memory_settings_and_player_progress_upgrade_through_admin_api():
    from dzmm_bot.core.newcomer_models import NewcomerPlayer, NewcomerSettings, NewcomerTask

    admin, _, repo, factory = context()
    headers = {"X-Admin-Token": "admin-token"}
    admin.post("/api/game/newcomer/settings", json={"enabled": True}, headers=mutation(0))
    group = repo.bootstrap_primary_group("https://www.dzmm.ai/chat?c=admin-settings", NOW)
    user, _ = repo.create_user("saved-newcomer", "老进度新人", NOW, 0)
    with factory.begin() as session:
        newcomer.enroll(session, user.id, NOW, group_id=group.id)
        for row, attr in ((session.get(NewcomerSettings, 1), "config"),
                          (session.get(NewcomerPlayer, user.id), "rules")):
            config = getattr(row, attr)
            setattr(row, attr, {**config,
                "task_labels": {**config.get("task_labels", {}), "v2:2-2": "记忆考核"},
                "instructions": {**config.get("instructions", {}),
                                 "v2:2-2": "发送 /记忆考核 并操作至一局结束。"}})
        newcomer.record_task(session, user.id, "v2:2-2", NOW, "solo:memory_assessment:old")
        before = newcomer.view(session, user.id, NOW)

    info = admin.get("/api/game/newcomer/settings", headers=headers).json()
    rules = info["settings"]
    assert rules["task_labels"]["v2:2-2"] == "认识股市"
    assert "/股市" in rules["instructions"]["v2:2-2"]
    edited = {**rules["instructions"], "v2:2-2": "在群里发送 /股市，认识摸鱼交易所。"}
    saved = admin.post("/api/game/newcomer/settings", headers=mutation(rules["version"]),
                       json={"task_labels": rules["task_labels"], "instructions": edited,
                             "routes": rules["routes"], "task_reward": 8})
    assert saved.status_code == 200, saved.text
    reloaded = admin.get("/api/game/newcomer/settings", headers=headers).json()
    assert reloaded["settings"]["instructions"]["v2:2-2"] == edited["v2:2-2"]
    assert reloaded["settings"]["task_reward"] == 8
    assert reloaded["completion_conditions"]["v2:2-2"] == info["completion_conditions"]["v2:2-2"]
    detail = admin.get(f"/api/game/newcomer/players/{user.id}", headers=headers).json()
    assert detail["task_labels"]["v2:2-2"] == "认识股市"
    assert detail["instructions"]["v2:2-2"] == info["completion_conditions"]["v2:2-2"]
    assert "v2:2-2" in detail["completed"]
    assert detail["rules"]["task_reward"] == 5
    with factory() as session:
        after = newcomer.view(session, user.id, NOW)
        assert after["completed"] == before["completed"]
        assert after["earned"] == before["earned"]
        assert after["deadline"] == before["deadline"]
        assert session.get(NewcomerTask, (user.id, "v2:2-2")).evidence == "solo:memory_assessment:old"


def test_newcomer_admin_page_and_assets_are_registered():
    admin, _, _, _ = context()
    page = admin.get("/legacy/").text
    assert 'data-view="newcomer"' in page
    assert 'id="newcomer-admin-host"' in page
    template = admin.get("/legacy/newcomer")
    script = admin.get("/static/newcomer.js")
    assert template.status_code == script.status_code == 200
    assert 'id="outage-form"' in template.text
    assert 'export async function mountNewcomer' in script.text
    assert "If-Match" in script.text


def test_reward_retry_announces_in_group_with_next_task_once():
    from dzmm_bot.core.newcomer_models import NewcomerTask
    from dzmm_bot.core.schema import OutboundRecord

    admin, _, repo, factory = context()
    admin.post("/api/game/newcomer/settings", json={"enabled": True}, headers=mutation(0))
    group = repo.bootstrap_primary_group("https://www.dzmm.ai/chat?c=newcomer-admin", NOW)
    user, _ = repo.create_user("new-player", "新人", NOW, 0)
    repo.upsert_direct_chats([(user.platform_id, "private-receipt")], NOW)
    with factory.begin() as session:
        newcomer.enroll(session, user.id, NOW, group_id=group.id)
        session.add(NewcomerTask(user_id=user.id, task_id="v2:1-2", occurred_at=NOW,
                                evidence="missed-settlement", method="primary"))
        newcomer.update_preferences(session, user.id, reminders=False)
    url = f"/api/game/newcomer/players/{user.id}/retry"
    response = admin.post(url, headers=mutation())
    assert response.status_code == 200
    assert response.json()["player"]["earned"] == 10
    assert admin.post(url, headers=mutation()).status_code == 200
    with factory() as session:
        receipt = session.scalars(select(OutboundRecord).where(
            OutboundRecord.text.contains("新手任务「首次打卡」完成"))).one()
        assert receipt.delivery_kind == "group"
        assert receipt.group_chat_id == group.id
        assert receipt.destination_chatroom_id == "newcomer-admin"
        assert "下一步（1-3）" in receipt.text and "/我" in receipt.text


def test_newcomer_regular_admin_cannot_retry_or_extend():
    admin, _, _, factory = context()
    accounts = AdminRepository(factory)
    account = accounts.create_account("operator", "test-password-123")
    session = accounts.create_session(account.id, beijing_now())
    headers = {"X-Admin-Session": session, "Idempotency-Key": str(uuid4())}
    assert admin.get("/api/game/newcomer/settings", headers=headers).status_code == 200
    assert admin.post("/api/game/newcomer/outages", json={}, headers=headers).status_code == 403
    assert admin.post(f"/api/game/newcomer/players/{uuid4()}/retry", headers=headers).status_code == 403
