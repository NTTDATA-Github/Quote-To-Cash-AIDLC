"""Postgres-backed audit trail of dead-letter resend/purge actions, on
`dead_letter_actions`. The dead letters themselves are never stored here — Service Bus is
their only home; this table exists purely because Service Bus keeps no record of a
message once it's resent or purged."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Column, DateTime, MetaData, String, Table, select

from ..domain.models import ClusterVerdict, DeadLetterAction, ResendPurgeRecord

if TYPE_CHECKING:
    from sqlalchemy.engine import Row
    from sqlalchemy.orm import Session, sessionmaker

_metadata = MetaData()

dead_letter_actions_table = Table(
    "dead_letter_actions",
    _metadata,
    Column("record_id", String, primary_key=True),
    Column("dead_letter_id", String, nullable=False),
    Column("source", String, nullable=False),
    Column("event_type", String, nullable=False),
    Column("action", String, nullable=False),
    Column("performed_by", String, nullable=False),
    Column("performed_at", DateTime(timezone=True), nullable=False),
    Column("verdict_at_time", String),
    Column("bulk", Boolean, nullable=False),
)


def _to_model(row: Row) -> ResendPurgeRecord:
    return ResendPurgeRecord(
        record_id=row.record_id,
        dead_letter_id=row.dead_letter_id,
        source=row.source,
        event_type=row.event_type,
        action=DeadLetterAction(row.action),
        performed_by=row.performed_by,
        performed_at=row.performed_at,
        verdict_at_time=ClusterVerdict(row.verdict_at_time) if row.verdict_at_time else None,
        bulk=row.bulk,
    )


class PostgresResendPurgeHistory:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def add(self, record: ResendPurgeRecord) -> None:
        with self._session_factory.begin() as session:
            session.execute(
                dead_letter_actions_table.insert().values(
                    record_id=record.record_id,
                    dead_letter_id=record.dead_letter_id,
                    source=record.source,
                    event_type=record.event_type,
                    action=record.action.value,
                    performed_by=record.performed_by,
                    performed_at=record.performed_at,
                    verdict_at_time=record.verdict_at_time.value
                    if record.verdict_at_time
                    else None,
                    bulk=record.bulk,
                )
            )

    def list_recent(self, limit: int = 100) -> list[ResendPurgeRecord]:
        with self._session_factory() as session:
            rows = session.execute(
                select(dead_letter_actions_table)
                .order_by(dead_letter_actions_table.c.performed_at.desc())
                .limit(limit)
            ).all()
        return [_to_model(r) for r in rows]
