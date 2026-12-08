"""Star disk content publishing. Call inside the caller's game or admin transaction."""

from datetime import timedelta
from uuid import uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .schema import AuditEventRecord, beijing_now
from .star_disk_content_models import StarDiskPreview, StarDiskSettings, StarDiskVersion
from .star_disk_defaults import DEFAULT_CONTENT, SKIP_TEXT, default_rows
from .star_disk_notices import PENALTY_NOTICES, PENALTY_NOTICE_VARIABLES, legacy_notice_template, validate_notice_template

SHEETS = {"aspect": "四象", "star": "星宿", "light": "灯色"}
IDS = {key: (kind, region) for key, kind, region, _, _ in DEFAULT_CONTENT}
CONTENT_LIMIT = {"aspect": 120, "star": 300, "light": 120}


class VersionConflict(ValueError):
    pass


def _settings(session, *, lock=False):
    query = select(StarDiskSettings).where(StarDiskSettings.id == 1)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    settings = session.scalar(query)
    if settings is None:
        insert = sqlite_insert if session.get_bind().dialect.name == "sqlite" else pg_insert
        session.execute(insert(StarDiskVersion).values(
            version=1, actor="system", rows=default_rows()).on_conflict_do_nothing())
        session.execute(insert(StarDiskSettings).values(id=1, content_version=1).on_conflict_do_nothing())
        settings = session.scalars(query).one()
    return settings


def config(session):
    settings = _settings(session)
    version = session.get(StarDiskVersion, settings.content_version)
    return {"enabled": settings.enabled, "turn_timeout_seconds": settings.turn_timeout_seconds,
            "penalty_notice": settings.penalty_notice, "penalty_notices": PENALTY_NOTICES,
            "penalty_notice_template": settings.penalty_notice_template or legacy_notice_template(settings.penalty_notice),
            "penalty_notice_variables": PENALTY_NOTICE_VARIABLES,
            "settings_version": settings.settings_version, "version": version.version,
            "rows": [dict(row) for row in version.rows]}


def game_config_snapshot(session):
    snapshot = config(session)
    for row in snapshot["rows"]:
        if row["kind"] == "star" and row["content"] == SKIP_TEXT:
            row["skip"] = True
    return snapshot


def save_settings(session, *, actor, enabled, settings_version, at, turn_timeout_seconds=None,
                  penalty_notice=None, penalty_notice_template=None):
    settings = _settings(session, lock=True)
    if settings.settings_version != settings_version:
        raise VersionConflict("基础设置已更新，请刷新后重试")
    if type(enabled) is not bool:
        raise ValueError("开关须为布尔值")
    # Accept the legacy field from older admin clients during rollout.
    if turn_timeout_seconds is None:
        turn_timeout_seconds = settings.turn_timeout_seconds
    if type(turn_timeout_seconds) is not int or not 30 <= turn_timeout_seconds <= 3600:
        raise ValueError("旧版时限须为 30–3600 秒的整数")
    if penalty_notice is not None and penalty_notice_template is not None:
        raise ValueError("请只提交公告模板")
    if penalty_notice is not None:
        if penalty_notice not in PENALTY_NOTICES:
            raise ValueError("旧版公告选项无效")
        penalty_notice_template = legacy_notice_template(penalty_notice)
    else:
        penalty_notice = settings.penalty_notice
    if penalty_notice_template is None:
        penalty_notice_template = settings.penalty_notice_template
    else:
        validate_notice_template(penalty_notice_template)
        penalty_notice_template = penalty_notice_template.strip()
    before = [settings.enabled, settings.turn_timeout_seconds, settings.penalty_notice, settings.penalty_notice_template]
    after = [enabled, turn_timeout_seconds, penalty_notice, penalty_notice_template]
    if before != after:
        changed = session.execute(update(StarDiskSettings).where(
            StarDiskSettings.id == 1, StarDiskSettings.settings_version == settings_version).values(
            enabled=enabled, turn_timeout_seconds=turn_timeout_seconds, penalty_notice=penalty_notice,
            penalty_notice_template=penalty_notice_template,
            settings_version=settings_version + 1))
        if changed.rowcount != 1:
            raise VersionConflict("基础设置已更新，请刷新后重试")
        session.add(AuditEventRecord(event_type="star_disk_settings", actor=actor, created_at=at,
                                     payload={"from": before, "to": after}))
    return config(session)


def issue(sheet, row, column, message, suggestion):
    return dict(sheet=sheet, row=row, column=column, message=message, suggestion=suggestion)


def preview(session, *, actor, base_version, rows, at, errors=()):
    settings = _settings(session)
    if base_version != settings.content_version and not errors:
        raise VersionConflict("内容版本已更新，请下载当前版本重新预览")
    errors = list(errors)
    accepted = {}
    seen = set()
    for index, raw in enumerate(rows, 2):
        key, kind = raw.get("id"), raw.get("kind")
        sheet, line = SHEETS.get(kind, "内容") if isinstance(kind, str) else "内容", raw.get("row", index)
        if not isinstance(key, str) or key not in IDS or key in seen:
            errors.append(issue(sheet, line, "标识", "固定标识未知或重复", "对照模板核对标识"))
            continue
        seen.add(key)
        expected_kind, region = IDS[key]
        if kind != expected_kind or raw.get("region", "") != region:
            errors.append(issue(sheet, line, "区域" if expected_kind == "star" else "标识",
                                "固定类型或所属区域不匹配", "恢复模板中的工作表与归属"))
            continue
        values = {"id": key, "kind": kind, "region": region}
        for field, label, limit in (("name", "名称", 32), ("content", "内容", CONTENT_LIMIT[kind])):
            val = raw.get(field)
            if (not isinstance(val, str) or not 1 <= len(val.strip()) <= limit or
                    any(ord(c) < 32 and c not in "\t\r\n" for c in val)):
                errors.append(issue(sheet, line, label, "文字为空、含无效字符或超长", f"填写 1–{limit} 字的文字"))
            else:
                values[field] = val.strip()
        accepted[key] = values
    for key in IDS.keys() - seen:
        errors.append(issue(SHEETS[IDS[key][0]], 1, "标识", f"缺少固定条目 {key}", "补齐模板中该行"))
    response = {"errors": errors, "changes": [], "batch_id": None, "base_version": base_version}
    if errors:
        return response
    previous = session.get(StarDiskVersion, base_version).rows
    changes = [{"id": old["id"], "kind": old["kind"], "before": old, "after": accepted[old["id"]]}
               for old in previous if old != accepted[old["id"]]]
    if changes:
        batch_id = uuid4()
        session.execute(delete(StarDiskPreview).where(
            StarDiskPreview.expires_at <= at, StarDiskPreview.result_version.is_(None)))
        session.add(StarDiskPreview(id=batch_id, actor=actor, base_version=base_version,
            rows=[accepted[key] for key in IDS], expires_at=at + timedelta(minutes=30)))
        response.update(batch_id=str(batch_id), changes=changes)
    return response


def confirm(session, *, batch_id, actor, at):
    settings = _settings(session, lock=True)
    batch = session.scalar(select(StarDiskPreview).where(StarDiskPreview.id == batch_id)
                           .with_for_update().execution_options(populate_existing=True))
    if batch is None or batch.actor != actor:
        raise LookupError("未找到当前管理员的预览批次")
    if batch.result_version is not None:
        return {"version": batch.result_version, "changed": True}
    if batch.expires_at <= at or batch.base_version != settings.content_version:
        raise VersionConflict("预览已过期或内容已更新，请重新预览")
    new_version = batch.base_version + 1
    session.add(StarDiskVersion(version=new_version, rows=batch.rows, actor=actor, created_at=at))
    session.flush()
    settings.content_version = batch.result_version = new_version
    old = session.get(StarDiskVersion, batch.base_version)
    old_by_id = {row["id"]: row for row in old.rows}
    session.add(AuditEventRecord(event_type="star_disk_publish", actor=actor, created_at=at,
        payload={"from": batch.base_version, "to": new_version, "batch_id": str(batch_id),
                 "changed_ids": [row["id"] for row in batch.rows if old_by_id[row["id"]] != row]}))
    return {"version": new_version, "changed": True}
