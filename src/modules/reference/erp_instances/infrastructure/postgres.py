"""Postgres-backed erp_instance repository — the `ErpInstanceRepository` port on `erp_instances`."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Column, MetaData, String, Table, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert

from src.shared.types import ErpInstanceId

from ..domain.models import ErpInstance, ErpInstanceStatus

if TYPE_CHECKING:
    from sqlalchemy.engine import Row
    from sqlalchemy.orm import Session, sessionmaker

_metadata = MetaData()

erp_instances_table = Table(
    "erp_instances",
    _metadata,
    Column("erp_instance_id", String, primary_key=True),
    Column("erp_type", String, nullable=False),
    Column("label", String, nullable=False),
    Column("base_url", String, nullable=False),
    Column("credentials", JSONB, nullable=False, server_default="{}"),
    Column("secret_ref", String, nullable=False),
    Column("status", String, nullable=False),
    Column("webhook_secret_ref", String),
    Column("auth_type", String, nullable=False, server_default="NONE"),
)


def _to_model(row: Row) -> ErpInstance:
    return ErpInstance(
        erp_instance_id=ErpInstanceId(row.erp_instance_id),
        erp_type=row.erp_type,
        label=row.label,
        base_url=row.base_url,
        credentials=dict(row.credentials or {}),
        secret_ref=row.secret_ref,
        status=ErpInstanceStatus(row.status),
        webhook_secret_ref=row.webhook_secret_ref,
        auth_type=row.auth_type,
    )


class PostgresErpInstanceRepository:
    """`ErpInstanceRepository` on `erp_instances`. `add` upserts by `erp_instance_id`."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def add(self, erp_instance: ErpInstance) -> None:
        values = {
            "erp_instance_id": str(erp_instance.erp_instance_id),
            "erp_type": erp_instance.erp_type,
            "label": erp_instance.label,
            "base_url": erp_instance.base_url,
            "credentials": dict(erp_instance.credentials),
            "secret_ref": erp_instance.secret_ref,
            "status": erp_instance.status.value,
            "webhook_secret_ref": erp_instance.webhook_secret_ref,
            "auth_type": erp_instance.auth_type,
        }
        session = self._session_factory()
        try:
            stmt = pg_insert(erp_instances_table).values(**values)
            stmt = stmt.on_conflict_do_update(index_elements=["erp_instance_id"], set_=values)
            session.execute(stmt)
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get(self, erp_instance_id: ErpInstanceId) -> ErpInstance | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(erp_instances_table).where(
                    erp_instances_table.c.erp_instance_id == str(erp_instance_id)
                )
            ).first()
        finally:
            session.close()
        return _to_model(row) if row is not None else None

    def update(self, erp_instance: ErpInstance) -> None:
        """Persists every mutable field — not just `status`/`label` — so `ErpInstanceService
        .update()` (the `updateErpInstance` mutation's `base_url`/`credentials`/`auth_type`
        edit) actually takes effect here, not only in the in-memory profile."""
        session = self._session_factory()
        try:
            session.execute(
                erp_instances_table.update()
                .where(erp_instances_table.c.erp_instance_id == str(erp_instance.erp_instance_id))
                .values(
                    label=erp_instance.label,
                    base_url=erp_instance.base_url,
                    credentials=dict(erp_instance.credentials),
                    secret_ref=erp_instance.secret_ref,
                    status=erp_instance.status.value,
                    webhook_secret_ref=erp_instance.webhook_secret_ref,
                    auth_type=erp_instance.auth_type,
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def remove(self, erp_instance_id: ErpInstanceId) -> None:
        session = self._session_factory()
        try:
            session.execute(
                erp_instances_table.delete().where(
                    erp_instances_table.c.erp_instance_id == str(erp_instance_id)
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_active(self) -> list[ErpInstance]:
        session = self._session_factory()
        try:
            rows = session.execute(
                select(erp_instances_table).where(
                    erp_instances_table.c.status == ErpInstanceStatus.ACTIVE.value
                )
            ).all()
        finally:
            session.close()
        return [_to_model(row) for row in rows]

    def list_all(self) -> list[ErpInstance]:
        session = self._session_factory()
        try:
            rows = session.execute(select(erp_instances_table)).all()
        finally:
            session.close()
        return [_to_model(row) for row in rows]
