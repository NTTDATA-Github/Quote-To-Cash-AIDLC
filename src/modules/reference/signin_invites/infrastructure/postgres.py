"""Postgres-backed sign-in invite repository — migration 0036's `signin_invites` (one
row per invite; `add` is insert-only, `mark_used` the only later update — an invite is
otherwise immutable).
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Column, DateTime, MetaData, String, Table, select

from ..domain.models import SignInInvite

if TYPE_CHECKING:
    from sqlalchemy.engine import Row
    from sqlalchemy.orm import Session, sessionmaker

_metadata = MetaData()

signin_invites_table = Table(
    "signin_invites",
    _metadata,
    Column("invite_id", String, primary_key=True),
    Column("erp_instance_id", String, nullable=False),
    Column("email", String, nullable=False),
    Column("token_hash", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("created_by", String, nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
)


def _row_to_model(row: Row) -> SignInInvite:
    return SignInInvite(
        invite_id=row.invite_id,
        erp_instance_id=row.erp_instance_id,
        email=row.email,
        token_hash=row.token_hash,
        created_at=row.created_at.isoformat(),
        created_by=row.created_by,
        expires_at=row.expires_at.isoformat(),
        used_at=row.used_at.isoformat() if row.used_at else None,
    )


class PostgresSignInInviteRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def add(self, invite: SignInInvite) -> None:
        session = self._session_factory()
        try:
            session.execute(
                signin_invites_table.insert().values(
                    invite_id=invite.invite_id,
                    erp_instance_id=invite.erp_instance_id,
                    email=invite.email,
                    token_hash=invite.token_hash,
                    created_at=datetime.fromisoformat(invite.created_at),
                    created_by=invite.created_by,
                    expires_at=datetime.fromisoformat(invite.expires_at),
                    used_at=datetime.fromisoformat(invite.used_at) if invite.used_at else None,
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get(self, invite_id: str) -> SignInInvite | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(signin_invites_table).where(
                    signin_invites_table.c.invite_id == invite_id
                )
            ).first()
        finally:
            session.close()
        return _row_to_model(row) if row is not None else None

    def mark_used(self, invite_id: str, used_at: str) -> None:
        session = self._session_factory()
        try:
            session.execute(
                signin_invites_table.update()
                .where(signin_invites_table.c.invite_id == invite_id)
                .values(used_at=datetime.fromisoformat(used_at))
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
