"""QQ event receipts protect wallet operations across routing changes."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.pool import StaticPool

from dzmm_bot.core.qq_bridge import BridgeSettings, QQBridge, QQEvent
from dzmm_bot.core.schema import BalanceTransactionRecord, InboundRecord, ItemRecord, OutboundRecord, QQBindingRecord, UserRecord
from tests.core.test_qq_bridge import dz, make_bridge, qq


@pytest.fixture(params=["sqlite", "postgresql"])
def bridge(request):
    admin = None
    schema = "qq_compat_" + uuid4().hex
    if request.param == "postgresql":
        url = os.environ.get("MISTREALM_TEST_DATABASE_URL")
        if not url:
            pytest.skip("isolated PostgreSQL is required")
        admin = create_engine(url)
        with admin.begin() as db:
            db.execute(text(f'CREATE SCHEMA "{schema}"'))
        url = admin.url.update_query_dict({"options": f"-csearch_path={schema}"})
        engine = create_engine(url)
    else:
        engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    try:
        client, repo, factory, now, employee = make_bridge(engine)
        code = qq(client, "compat-bind", f"/绑定 #{employee.employee_number}", room="qq-room")["code"]
        dz(client, now[0], "compat-confirm", f"/绑定QQ {code}")
        with factory.begin() as db:
            db.get(UserRecord, employee.id).balance = 30
            db.add(ItemRecord(public_number=9876, name="回执测试品", description="合成测试商品", price=3, stock=10))
        yield client, repo, factory, now, employee, engine.dialect.name
    finally:
        engine.dispose()
        if admin is not None:
            with admin.begin() as db:
                db.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            admin.dispose()


def wallet_state(bridge):
    _, repo, factory, _, employee, _ = bridge
    with factory() as db:
        item = db.scalar(select(ItemRecord).where(ItemRecord.public_number == 9876))
        ledger = list(db.scalars(select(BalanceTransactionRecord.id).where(BalanceTransactionRecord.user_id == employee.id)))
        return repo.find_user("dz-alice").balance, item.stock, len(ledger)


@pytest.mark.parametrize("legacy", [False, True], ids=["stable", "pre-upgrade"])
def test_purchase_receipt_survives_group_switch_and_rebinding(bridge, legacy):
    client, repo, factory, now, employee, _ = bridge
    assert "回执测试品" in qq(client, "one-purchase", "/购买 9876", room="qq-room")["reply"]
    after = wallet_state(bridge)
    assert after[:2] == (27, 9)
    if legacy:
        with factory.begin() as db:
            db.execute(delete(InboundRecord).where(InboundRecord.chatroom_id == "qq:qq-app:events"))
    lounge = repo.create_group_chat("兼容测试群", "https://www.aikda.com/chat?c=compat", True, False, False, False, now[0])
    settings = client.get("/internal/qq/settings").json()
    config = {k: settings[k] for k in BridgeSettings.model_fields}
    config["group_chat_id"] = str(lounge.id)
    assert client.put("/internal/qq/settings", json=config).status_code == 200
    assert qq(client, "one-purchase", "/购买 9876", room="qq-room") == {}
    assert wallet_state(bridge) == after
    dz(client, now[0], "compat-unlink", "/解绑QQ")
    with factory() as db:
        assert db.get(QQBindingRecord, ("qq-app", "qq-alice")) is None
    code = qq(client, "compat-rebind", f"/绑定 #{employee.employee_number}", room="qq-room")["code"]
    dz(client, now[0], "compat-reconfirm", f"/绑定QQ {code}")
    with factory() as db:
        assert db.get(QQBindingRecord, ("qq-app", "qq-alice")).user_id == employee.id
    assert qq(client, "one-purchase", "/购买 9876", room="qq-room") == {}
    assert wallet_state(bridge) == after


def test_receipt_and_purchase_roll_back_together(bridge):
    client, repo, factory, now, _, _ = bridge
    from dzmm_bot.core.commands import GroupCommandHandler
    handler = GroupCommandHandler(repo)
    def fail_after_purchase(message):
        handler.handle(message)
        raise RuntimeError("synthetic delivery failure")
    event = QQEvent(message_id="retry-buy", openid="qq-alice", room="qq-room", text="/购买 9876")
    broken = QQBridge(repo, "qq-app", "token", lambda: now[0], fail_after_purchase)
    before = wallet_state(bridge)
    with pytest.raises(RuntimeError, match="synthetic"):
        broken.receive_qq(event, lambda *a, **k: None)
    assert wallet_state(bridge) == before
    with factory() as db:
        assert db.scalar(select(InboundRecord.id).where(InboundRecord.chatroom_id == "qq:qq-app:events")) is None
    assert "回执测试品" in qq(client, "retry-buy", "/购买 9876", room="qq-room")["reply"]
    assert wallet_state(bridge)[:2] == (27, 9)


@pytest.mark.parametrize("bridge", ["postgresql"], indirect=True)
def test_concurrent_purchase_is_executed_once(bridge):
    _, repo, _, now, _, dialect = bridge
    from dzmm_bot.core.commands import GroupCommandHandler
    barrier = Barrier(2)
    def deliver():
        handler = GroupCommandHandler(repo)
        gateway = QQBridge(repo, "qq-app", "token", lambda: now[0], handler.handle)
        barrier.wait(timeout=10)
        return gateway.receive_qq(QQEvent(
            message_id="parallel-buy", openid="qq-alice", room="qq-room", text="/购买 9876"
        ), lambda *a, **k: None)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: deliver(), range(2)))
    assert sum(bool(r) for r in results) == 1
    assert wallet_state(bridge)[:2] == (27, 9)



def test_relay_outbound_rolls_back_with_batch_record(bridge, monkeypatch):
    client, repo, factory, now, _, _ = bridge
    qq(client, "retry-relay", "事务测试聊天", room="qq-room")
    now[0] += timedelta(seconds=15)
    gateway = QQBridge(repo, "qq-app", "token", lambda: now[0], lambda message: "")
    record_batch = gateway._record_batch

    def fail_batch(*args, **kwargs):
        raise RuntimeError("synthetic batch failure")

    def queued():
        with factory() as db:
            return db.scalar(select(func.count()).select_from(OutboundRecord).where(
                OutboundRecord.text.contains("事务测试聊天"),
            ))

    monkeypatch.setattr(gateway, "_record_batch", fail_batch)
    with pytest.raises(RuntimeError, match="synthetic batch"):
        gateway.claim()
    assert queued() == 0
    monkeypatch.setattr(gateway, "_record_batch", record_batch)
    gateway.claim()
    gateway.claim()
    assert queued() == 1
