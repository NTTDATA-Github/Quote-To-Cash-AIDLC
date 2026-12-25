"""Postgres-backed connection_draft repository — the `ConnectionDraftRepository` port on
`connection_drafts`."""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from sqlalchemy import Column, Integer, MetaData, String, Table, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert

from ..domain.models import ConnectionDraft, DraftSecretInfo

if TYPE_CHECKING:
    from sqlalchemy.engine import Row
    from sqlalchemy.orm import Session, sessionmaker

_metadata = MetaData()

connection_drafts_table = Table(
    "connection_drafts",
    _metadata,
    Column("draft_id", String, primary_key=True),
    Column("type_id", String, nullable=False),
    Column("reached_step", Integer, nullable=False, server_default="2"),
    Column("name", String, nullable=False, server_default=""),
    Column("address", String, nullable=False, server_default=""),
    Column("environment", String),
    Column("sign_in", JSONB, nullable=False, server_default="{}"),
    Column("subsidiaries", JSONB, nullable=False, server_default="[]"),
    Column("mapping", String, nullable=False, server_default="standard"),
    Column("secret_ref", String),
    Column("secret_info", JSONB),  # {saved_at, saved_by, last4} or null — never the secret
)


def _to_model(row: Row) -> ConnectionDraft:
    secret_info_row = row.secret_info
    return ConnectionDraft(
        draft_id=row.draft_id,
        type_id=row.type_id,
        reached_step=row.reached_step,
        name=row.name,
        address=row.address,
        environment=row.environment,
        sign_in=dict(row.sign_in or {}),
        subsidiaries=list(row.subsidiaries or []),
        mapping=row.mapping,
        secret_ref=row.secret_ref,
        secret_info=DraftSecretInfo(**secret_info_row) if secret_info_row else None,
    )


def _values(draft: ConnectionDraft) -> dict[str, Any]:
    return {
        "draft_id": draft.draft_id,
        "type_id": draft.type_id,
        "reached_step": draft.reached_step,
        "name": draft.name,
        "address": draft.address,
        "environment": draft.environment,
        "sign_in": dict(draft.sign_in),
        "subsidiaries": list(draft.subsidiaries),
        "mapping": draft.mapping,
        "secret_ref": draft.secret_ref,
        "secret_info": asdict(draft.secret_info) if draft.secret_info else None,
    }


class PostgresConnectionDraftRepository:
    """`ConnectionDraftRepository` on `connection_drafts`. `add` upserts by `draft_id`."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def add(self, draft: ConnectionDraft) -> None:
        values = _values(draft)
        session = self._session_factory()
        try:
            stmt = pg_insert(connection_drafts_table).values(**values)
            stmt = stmt.on_conflict_do_update(index_elements=["draft_id"], set_=values)
            session.execute(stmt)
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get(self, draft_id: str) -> ConnectionDraft | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(connection_drafts_table).where(
                    connection_drafts_table.c.draft_id == draft_id
                )
            ).first()
        finally:
            session.close()
        return _to_model(row) if row is not None else None

    def update(self, draft: ConnectionDraft) -> None:
        values = _values(draft)
        del values["draft_id"]
        session = self._session_factory()
        try:
            session.execute(
                connection_drafts_table.update()
                .where(connection_drafts_table.c.draft_id == draft.draft_id)
                .values(**values)
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def remove(self, draft_id: str) -> None:
        session = self._session_factory()
        try:
            session.execute(
                connection_drafts_table.delete().where(
                    connection_drafts_table.c.draft_id == draft_id
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
