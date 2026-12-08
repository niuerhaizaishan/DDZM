from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from dzmm_bot.core.app import create_app
from dzmm_bot.core.repository import CoreRepository
from dzmm_bot.core.schema import Base
from dzmm_bot.core import star_disk_content as content


URL = "/internal/admin/star-disk"
AUTH = {"X-Core-Token": "content-test-token"}


@pytest.fixture
def context():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with TestClient(create_app(CoreRepository(sessions), AUTH["X-Core-Token"])) as client:
        yield client, sessions
    engine.dispose()


def edited_book(data, edit):
    book = load_workbook(BytesIO(data))
    edit(book)
    output = BytesIO()
    book.save(output)
    book.close()
    return output.getvalue()


def test_excel_publish_preserves_existing_snapshot_and_rejects_stale_previews(context):
    client, sessions = context
    assert client.get(URL + "/config").status_code == 401
    with sessions.begin() as s:
        previous = content.game_config_snapshot(s)
    assert len(previous["rows"]) == 35
    assert any(row.get("skip") for row in previous["rows"])
    data = client.get(URL + "/workbook", headers=AUTH).content
    endpoint = URL + "/workbook/preview?actor=editor"
    edited = edited_book(data, lambda book: book["四象"].cell(2, 2, "别名"))
    a = client.post(endpoint, content=edited, headers=AUTH).json()
    b = client.post(endpoint, content=edited, headers=AUTH).json()
    assert not a["errors"] and len(a["changes"]) == 1
    assert a["changes"][0]["after"]["name"] == "别名"
    assert client.get(URL + "/config", headers=AUTH).json()["version"] == 1
    confirm = URL + "/confirm"
    assert client.post(confirm, json={"batch_id": a["batch_id"], "actor": "other"}, headers=AUTH).status_code == 404
    kwargs = {"headers": AUTH, "json": {"batch_id": a["batch_id"], "actor": "editor"}}
    assert client.post(confirm, **kwargs).json() == {"version": 2, "changed": True}
    assert client.post(confirm, **kwargs).json()["version"] == 2
    assert client.post(confirm, headers=AUTH, json={"batch_id": b["batch_id"], "actor": "editor"}).status_code == 409
    assert client.post(endpoint, content=data, headers=AUTH).status_code == 409
    with sessions.begin() as s:
        new = content.game_config_snapshot(s)
    assert previous["rows"][0]["name"] != new["rows"][0]["name"] == "别名"


def test_bulk_errors_never_publish_and_settings_check_version(context):
    client, _ = context
    data = client.get(URL + "/workbook", headers=AUTH).content

    def edit(book):
        stars = book["星宿"]
        stars["B2"] = "OTHER"
        stars["D3"] = "=1"
        stars.delete_rows(4)

    edited = edited_book(data, edit)
    result = client.post(URL + "/workbook/preview?actor=editor", content=edited, headers=AUTH).json()
    assert result["batch_id"] is None
    locations = {(i["sheet"], i["row"], i["column"]) for i in result["errors"]}
    assert {("星宿", 2, "区域"), ("星宿", 3, "内容"), ("星宿", 1, "标识")} <= locations
    state = client.get(URL + "/config", headers=AUTH).json()
    assert state["version"] == 1
    payload = {"enabled": False, "turn_timeout_seconds": 91, "settings_version": state["settings_version"],
               "actor": "editor"}
    new = client.put(URL + "/settings", json=payload, headers=AUTH).json()
    assert new["enabled"] is False and new["turn_timeout_seconds"] == 91
    assert client.put(URL + "/settings", json=payload, headers=AUTH).status_code == 409
