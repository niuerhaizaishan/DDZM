"""Authenticated partner queries and idempotent intimacy awards."""
import hashlib
import json

from fastapi import Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .relationships import pair_key, pair_filter
from .schema import (
    IntimacyRecord, IntegrationIdempotencyRecord, RelationshipIntimacyEventRecord,
    RelationshipRecord, UserRecord,
)


class IntimacyAward(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    platform_id_a: str = Field(min_length=1, max_length=255)
    platform_id_b: str = Field(min_length=1, max_length=255)
    amount: int = Field(ge=1, le=100, strict=True)
    reason: str = Field(min_length=1, max_length=200)
    idempotency_key: str = Field(min_length=8, max_length=128)


def error(status, code, message):
    return status, {'ok': False, 'error': {'code': code, 'message': message}}


def people(session, left, right, *, lock=False):
    query = select(UserRecord).where(UserRecord.platform_id.in_((left, right))).order_by(UserRecord.id)
    if lock:
        query = query.with_for_update(read=True, key_share=True)
    return {row.platform_id: row for row in session.scalars(query)}


def query_intimacy(repo, left, right):
    if left == right:
        return error(422, 'same_user', '请选择两名不同员工')
    with repo._session() as session:
        users = people(session, left, right)
        if len(users) != 2:
            return error(404, 'user_not_found', '双方均须已入职，请先匹配员工UID')
        a, b = users[left], users[right]
        row = session.get(IntimacyRecord, pair_key(a.id, b.id))
        bound = session.scalar(select(RelationshipRecord.id).where(
            pair_filter(RelationshipRecord, a.id, b.id), RelationshipRecord.ended_at.is_(None)))
        return 200, {'ok': True, 'platform_id_a': left, 'platform_id_b': right,
                     'intimacy': row.value if row else 0, 'maximum': 100, 'bound': bound is not None}


def award_intimacy(repo, request, now):
    if request.platform_id_a == request.platform_id_b:
        return error(422, 'same_user', '请选择两名不同员工')
    key_hash = hashlib.sha256(('intimacy:' + request.idempotency_key).encode()).hexdigest()
    payload = request.model_dump(exclude={'idempotency_key'})
    fingerprint = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    with repo.transaction(), repo._session() as session:
        repo._lock_gameplay_gate(session)
        insert = pg_insert if session.bind.dialect.name == 'postgresql' else sqlite_insert
        claimed = session.scalar(insert(IntegrationIdempotencyRecord).values(
            key_hash=key_hash, action='intimacy_add', request_hash=fingerprint,
            status_code=0, response_body={}, created_at=now,
        ).on_conflict_do_nothing(index_elements=['key_hash']).returning(IntegrationIdempotencyRecord.id))
        receipt = session.scalar(select(IntegrationIdempotencyRecord).where(
            IntegrationIdempotencyRecord.key_hash == key_hash))
        if claimed is None:
            if receipt.request_hash != fingerprint:
                return error(409, 'idempotency_conflict', '同一幂等键已用于不同的亲密度请求')
            return receipt.status_code, dict(receipt.response_body)
        settings = repo._relationship_control(session).settings
        users = people(session, request.platform_id_a, request.platform_id_b, lock=True)
        if len(users) != 2:
            status, body = error(404, 'user_not_found', '双方均须已入职，请先匹配员工UID')
        else:
            a, b = users[request.platform_id_a], users[request.platform_id_b]
            row = repo._relationship_intimacy(session, a.id, b.id)
            before = row.value
            applied = min(request.amount, 100 - before) if settings['growth_enabled'] else 0
            row.value += applied
            if applied:
                row.last_growth_at = now
            session.add(RelationshipIntimacyEventRecord(pair=row.pair, source='integration',
                source_key=key_hash, gain=applied, created_at=now))
            repo._relationship_audit(session, 'integration', 'intimacy_award', {
                'pair': row.pair, 'requested': request.amount, 'applied': applied,
                'reason': request.reason, 'receipt': key_hash,
            }, now)
            status, body = 200, {'ok': True, 'platform_id_a': request.platform_id_a,
                'platform_id_b': request.platform_id_b, 'requested_amount': request.amount,
                'applied_amount': applied, 'intimacy_before': before, 'intimacy_after': row.value,
                'maximum': 100, 'growth_enabled': settings['growth_enabled']}
        receipt.status_code = status
        receipt.response_body = body
        session.flush()
        return status, body


def install_intimacy_integration(app, repo, authorize, clock):
    @app.get('/internal/integration/intimacy', dependencies=[Depends(authorize)])
    def query(platform_id_a: str = Query(min_length=1, max_length=255),
              platform_id_b: str = Query(min_length=1, max_length=255)):
        status, body = query_intimacy(repo, platform_id_a, platform_id_b)
        return JSONResponse(body, status_code=status)

    @app.post('/internal/integration/intimacy/add', dependencies=[Depends(authorize)])
    def award(request: IntimacyAward):
        status, body = award_intimacy(repo, request, clock())
        return JSONResponse(body, status_code=status)
