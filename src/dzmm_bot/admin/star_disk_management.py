from pathlib import Path
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from .shop_excel import CONTENT_TYPE, MAX_UPLOAD_BYTES


def install_star_disk_management(app, core, authorize, relay, idempotent_response):
    prefix = "/api/game/star-disk"

    @app.get("/static/star-disk.js")
    def script():
        return FileResponse(Path(__file__).parent / "static" / "star-disk.js",
                            media_type="text/javascript", headers={"Cache-Control": "no-store"})

    def actor(identity):
        return str(identity.account_id or "super_admin")

    @app.get(prefix + "/config")
    def get_config(_=Depends(authorize)):
        return relay(core.star_disk_config)

    @app.put(prefix + "/settings")
    def settings(payload: dict, identity=Depends(authorize),
                 idempotency_key: str | None = Header(None)):
        required = {"settings_version", "enabled"}
        if not required <= payload.keys() or payload.keys() - required - {"penalty_notice", "penalty_notice_template", "turn_timeout_seconds"}:
            raise HTTPException(422, "请提交开关、公告模板及当前设置版本")
        return idempotent_response(identity, idempotency_key,
            lambda: (200, relay(lambda: core.star_disk_write("settings", {**payload, "actor": actor(identity)}))),
            scope="star-disk-settings")

    @app.post(prefix + "/preview")
    def preview(payload: dict, identity=Depends(authorize)):
        if set(payload) != {"base_version", "rows"}:
            raise HTTPException(422, "预览需要基础版本和完整内容表")
        return relay(lambda: core.star_disk_write("preview", {**payload, "actor": actor(identity)}))

    @app.post(prefix + "/confirm/{batch_id}")
    def confirm(batch_id: UUID, identity=Depends(authorize), idempotency_key: str | None = Header(None)):
        return idempotent_response(identity, idempotency_key,
            lambda: (200, relay(lambda: core.star_disk_write("confirm",
                {"batch_id": str(batch_id), "actor": actor(identity)}))),
            scope=f"star-disk-publish:{batch_id}")

    @app.get(prefix + "/workbook")
    def workbook(template: bool = False, _=Depends(authorize)):
        data = relay(lambda: core.star_disk_workbook(template))
        name = "star-disk-template.xlsx" if template else "star-disk-content.xlsx"
        return Response(data, media_type=CONTENT_TYPE, headers={
            "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})

    @app.post(prefix + "/workbook/preview")
    async def import_preview(request: Request, identity=Depends(authorize)):
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_UPLOAD_BYTES:
                raise HTTPException(413, "Excel 文件不能超过 5 MB")
            data.extend(chunk)
        return await run_in_threadpool(relay, lambda: core.star_disk_import_preview(bytes(data), actor(identity)))
