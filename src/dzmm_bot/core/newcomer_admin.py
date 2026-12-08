"""Authenticated administration for the newcomer challenge."""

from datetime import datetime
from uuid import UUID

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from . import newcomer
from .newcomer_config import defaults, task_groups, task_numbers
from .schema import GroupChatRecord


class SettingsChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor: str = Field(min_length=1, max_length=255)
    expected_version: int = Field(ge=0)
    changes: dict


class OutageChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor: str = Field(min_length=1, max_length=255)
    start: datetime
    end: datetime
    reason: str = Field(min_length=1, max_length=255)


class RewardRetry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor: str = Field(min_length=1, max_length=255)


def install_newcomer_admin_routes(app, repository, authorize, clock):
    prefix = "/internal/game/newcomer"

    def run(operation):
        try:
            with repository.transaction(), repository._session() as session:
                return operation(session)
        except ValueError as error:
            code = 409 if "规则已更新" in str(error) else 422
            raise HTTPException(code, str(error)) from error

    def deliver(session):
        from .newcomer_games import process
        process(repository, session)

    @app.get(prefix + "/settings", dependencies=[Depends(authorize)])
    def settings():
        def result(session):
            rules = newcomer.settings(session)
            numbers = task_numbers(rules)
            definition = defaults(task_plan=rules["task_plan"])
            routes = definition["routes"]
            groups_of_tasks = [{"name": name, "tasks": list(tasks)}
                               for name, tasks in task_groups(rules)]
            groups = [{"id": str(g.id), "name": g.name} for g in session.scalars(
                select(GroupChatRecord).where(GroupChatRecord.deleted_at.is_(None))
                .order_by(GroupChatRecord.name))]
            return {"settings": rules, "groups": groups,
                    "task_order": list(numbers), "task_numbers": numbers,
                    "task_groups": groups_of_tasks, "available_routes": routes,
                    "completion_conditions": definition["instructions"]}
        return run(result)

    @app.post(prefix + "/settings", dependencies=[Depends(authorize)])
    def save(payload: SettingsChange):
        return run(lambda session: {"settings": newcomer.save_settings(session,
            payload.changes, actor=payload.actor, at=clock(), expected_version=payload.expected_version)})

    @app.get(prefix + "/players", dependencies=[Depends(authorize)])
    def players(query: str = Query("", max_length=64),
                page: int = Query(1, ge=1, le=100000),
                page_size: int = Query(20, ge=1, le=100)):
        def result(session):
            items = newcomer.list_players(session, query=query, limit=page_size + 1,
                                            offset=(page - 1) * page_size)
            return {"items": items[:page_size], "page": page,
                    "page_size": page_size, "has_more": len(items) > page_size}
        return run(result)

    @app.get(prefix + "/players/{user_id}", dependencies=[Depends(authorize)])
    def detail(user_id: UUID):
        return run(lambda session: newcomer.admin_detail(session, user_id, clock()))

    @app.post(prefix + "/players/{user_id}/retry", dependencies=[Depends(authorize)])
    def retry(user_id: UUID, payload: RewardRetry):
        def result(session):
            notices = newcomer.retry_rewards(session, user_id, actor=payload.actor, at=clock())
            deliver(session)
            return {"messages": notices, "player": newcomer.admin_detail(session, user_id, clock())}
        return run(result)

    @app.get(prefix + "/outages", dependencies=[Depends(authorize)])
    def outages():
        return run(lambda session: {"items": newcomer.list_outages(session)})

    @app.post(prefix + "/outages", dependencies=[Depends(authorize)])
    def outage(payload: OutageChange):
        def result(session):
            info = newcomer.register_outage(session, payload.start, payload.end,
                actor=payload.actor, at=clock(), reason=payload.reason)
            deliver(session)
            return info
        return run(result)
