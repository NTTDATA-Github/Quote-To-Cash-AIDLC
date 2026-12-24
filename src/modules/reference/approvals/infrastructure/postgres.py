"""Postgres-backed approval repository — migration 0032's `approval_requests` (one row per
request; `save` upserts by `approval_id`, same convention as
`type_document.infrastructure.postgres.PostgresInstanceOverrideRepository.save`).

`payload` is stored as JSON text, not JSONB — this module never queries into it, only
round-trips it whole for the kind-specific applier to read, so there is nothing to gain
from JSONB here (same reasoning as `erp_type_documents.content_text`, minus the diff
requirement).
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Column, DateTime, MetaData, String, Table, Text, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from ..domain.models import ApprovalRequest, ApprovalStatus

if TYPE_CHECKING:
    from sqlalchemy.engine import Row
    from sqlalchemy.orm import Session, sessionmaker

_metadata = MetaData()

approval_requests_table = Table(
    "approval_requests",
    _metadata,
    Column("approval_id", String, primary_key=True),
    Column("kind", String, nullable=False),
    Column("subject_id", String, nullable=False),
    Column("payload_text", Text, nullable=False),
    Column("status", String, nullable=False),
    Column("requested_by", String, nullable=False),
    Column("requested_at", DateTime(timezone=True), nullable=False),
    Column("decided_by", String),
    Column("decided_at", DateTime(timezone=True)),
    Column("note", Text),
)


def _parse_dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _row_to_model(row: Row) -> ApprovalRequest:
    return ApprovalRequest(
        approval_id=row.approval_id,
        kind=row.kind,
        subject_id=row.subject_id,
        payload=json.loads(row.payload_text),
        status=ApprovalStatus(row.status),
        requested_by=row.requested_by,
        requested_at=row.requested_at.isoformat(),
        decided_by=row.decided_by,
        decided_at=row.decided_at.isoformat() if row.decided_at else None,
        note=row.note,
    )


class PostgresApprovalRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def save(self, request: ApprovalRequest) -> None:
        values = {
            "approval_id": request.approval_id,
            "kind": request.kind,
            "subject_id": request.subject_id,
            "payload_text": json.dumps(request.payload),
            "status": request.status.value,
            "requested_by": request.requested_by,
            "requested_at": datetime.fromisoformat(request.requested_at),
            "decided_by": request.decided_by,
            "decided_at": _parse_dt(request.decided_at),
            "note": request.note,
        }
        session = self._session_factory()
        try:
            stmt = pg_insert(approval_requests_table).values(**values)
            stmt = stmt.on_conflict_do_update(
                index_elements=["approval_id"],
                set_={k: v for k, v in values.items() if k != "approval_id"},
            )
            session.execute(stmt)
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get(self, approval_id: str) -> ApprovalRequest | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(approval_requests_table).where(
                    approval_requests_table.c.approval_id == approval_id
                )
            ).first()
        finally:
            session.close()
        return _row_to_model(row) if row is not None else None

    def get_pending(self, kind: str, subject_id: str) -> ApprovalRequest | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(approval_requests_table).where(
                    approval_requests_table.c.kind == kind,
                    approval_requests_table.c.subject_id == subject_id,
                    approval_requests_table.c.status == ApprovalStatus.PENDING.value,
                )
            ).first()
        finally:
            session.close()
        return _row_to_model(row) if row is not None else None

    def list(
        self, kind: str | None = None, status: ApprovalStatus | None = None
    ) -> list[ApprovalRequest]:
        clauses = []
        if kind is not None:
            clauses.append(approval_requests_table.c.kind == kind)
        if status is not None:
            clauses.append(approval_requests_table.c.status == status.value)
        session = self._session_factory()
        try:
            rows = session.execute(
                select(approval_requests_table)
                .where(*clauses)
                .order_by(approval_requests_table.c.requested_at)
            ).all()
        finally:
            session.close()
        return [_row_to_model(row) for row in rows]
