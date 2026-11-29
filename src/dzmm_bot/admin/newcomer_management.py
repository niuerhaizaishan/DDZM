"""Admin session authorization and idempotent proxy for newcomer operations."""

import hashlib
import json
from pathlib import Path
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse


def install_newcomer_management(app, core, authorize, require_super_admin,
                                idempotent_response, relay):
    prefix = "/api/game/newcomer"
    root = Path(__file__).parent

    def read(resource, params=None):
        return relay(lambda: core.newcomer_get(resource, params))

    def write(resource, payload):
        return relay(lambda: core.newcomer_write(resource, payload))

    def mutate(resource, payload, identity, key):
        actor = f"{identity.account_id or 'super_admin'}:{identity.username}"
        body = {**payload, "actor": actor}
        digest = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False,
                                          default=str).encode()).hexdigest()
        return idempotent_response(identity, key, lambda: (200, write(resource, body)),
                                   scope=f"newcomer:{resource}:{digest}")

    @app.get("/legacy/newcomer")
    def page():
        return FileResponse(root / "templates" / "newcomer.html", media_type="text/html",
                            headers={"Cache-Control": "no-store"})

    @app.get("/static/newcomer.js")
    def javascript():
        return FileResponse(root / "static" / "newcomer.js", media_type="text/javascript",
                            headers={"Cache-Control": "no-store"})

    @app.get(prefix + "/settings")
    def settings(identity=Depends(authorize)):
        return read("settings")

    @app.post(prefix + "/settings")
    def save(payload: dict, identity=Depends(authorize),
             idempotency_key: str | None = Header(None), if_match: str | None = Header(None)):
        try:
            version = int(if_match) if if_match is not None else -1
        except ValueError:
            version = -1
        if version < 0:
            raise HTTPException(422, "保存需要 If-Match 规则版本")
        if "actor" in payload or "expected_version" in payload:
            raise HTTPException(422, "操作身份与规则版本由服务端生成")
        return mutate("settings", {"changes": payload, "expected_version": version},
                      identity, idempotency_key)

    @app.get(prefix + "/players")
    def players(query: str = Query("", max_length=64), page: int = Query(1, ge=1),
                page_size: int = Query(20, ge=1, le=100), identity=Depends(authorize)):
        return read("players", {"query": query, "page": page, "page_size": page_size})

    @app.get(prefix + "/players/{user_id}")
    def detail(user_id: UUID, identity=Depends(authorize)):
        return read(f"players/{user_id}")

    @app.post(prefix + "/players/{user_id}/retry")
    def retry(user_id: UUID, identity=Depends(require_super_admin),
              idempotency_key: str | None = Header(None)):
        return mutate(f"players/{user_id}/retry", {}, identity, idempotency_key)

    @app.get(prefix + "/outages")
    def outages(identity=Depends(authorize)):
        return read("outages")

    @app.post(prefix + "/outages")
    def outage(payload: dict, identity=Depends(require_super_admin),
               idempotency_key: str | None = Header(None)):
        if set(payload) - {"start", "end", "reason"}:
            raise HTTPException(422, "统一补时仅接受故障起止时间和说明")
        return mutate("outages", payload, identity, idempotency_key)
