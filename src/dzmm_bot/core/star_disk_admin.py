from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from . import star_disk_content as content
from . import star_disk_excel as excel


class ActorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor: str = Field(min_length=1, max_length=128)


class SettingsRequest(ActorRequest):
    enabled: StrictBool
    turn_timeout_seconds: StrictInt | None = Field(default=None, ge=30, le=3600)
    penalty_notice: str | None = None
    penalty_notice_template: str | None = Field(default=None, max_length=2000)
    settings_version: StrictInt = Field(ge=1)


class PreviewRequest(ActorRequest):
    base_version: StrictInt = Field(ge=1)
    rows: list[dict] = Field(max_length=1000)


class Confirmation(ActorRequest):
    batch_id: UUID


def install_star_disk_admin_routes(app, repository, authorize, clock):
    router = APIRouter(prefix="/internal/admin/star-disk", dependencies=[Depends(authorize)])

    def run(fn, **kwargs):
        try:
            with repository.transaction(), repository._session() as session:
                return fn(session, **kwargs)
        except content.VersionConflict as error:
            raise HTTPException(409, str(error)) from error
        except LookupError as error:
            raise HTTPException(404, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @router.get("/config")
    def config():
        return run(content.config)

    @router.put("/settings")
    def save_settings(request: SettingsRequest):
        return run(content.save_settings, **request.model_dump(), at=clock())

    @router.post("/preview")
    def preview(request: PreviewRequest):
        return run(content.preview, **request.model_dump(), at=clock())

    @router.post("/confirm")
    def confirm(request: Confirmation):
        return run(content.confirm, **request.model_dump(), at=clock())

    @router.get("/workbook")
    def export(template: bool = False):
        blob = excel.make_workbook(run(content.config), template=template)
        suffix = "template" if template else "content"
        return Response(blob, media_type=excel.MIME, headers={
            "Content-Disposition": f'attachment; filename="star-disk-{suffix}.xlsx"'})

    @router.post("/workbook/preview")
    async def workbook_preview(request: Request, actor: str = Query(min_length=1, max_length=128)):
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > excel.MAX_BYTES:
                raise HTTPException(413, "文件不能超过 5 MB")
            data.extend(chunk)

        def process():
            try:
                base, rows, errors = excel.parse_workbook(data)
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            return run(content.preview, actor=actor, base_version=base, rows=rows,
                       errors=errors, at=clock())

        return await run_in_threadpool(process)

    app.include_router(router)
