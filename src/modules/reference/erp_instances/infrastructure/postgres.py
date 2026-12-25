"""Postgres-backed erp_instance repository — the `ErpInstanceRepository` port on `erp_instances`."""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING

from sqlalchemy import Column, Float, Integer, MetaData, String, Table, cast, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert

from src.shared.types import ErpInstanceId

from ..domain.models import (
    ConnectionCheck,
    ErpInstance,
    ErpInstanceStatus,
    PollingConfig,
    SecretInfo,
)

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
    # BE-12:
    Column("environment", String, nullable=False, server_default="production"),
    Column("since", String),
    Column("timeout_seconds", Float),
    Column("secret_info", JSONB),  # {saved_at, saved_by, last4} or null — never the secret
    Column("checks", JSONB, nullable=False, server_default="{}"),  # kind -> ConnectionCheck
    # BE-20:
    Column("request_limit", Integer, nullable=False, server_default="4"),
    Column("in_use_requests", Integer, nullable=False, server_default="0"),
    Column("polling", JSONB, nullable=False, server_default="{}"),
)

_POLLING_DEFAULTS = asdict(PollingConfig())


def _to_model(row: Row) -> ErpInstance:
    secret_info_row = row.secret_info
    checks_row = row.checks or {}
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
        environment=row.environment,
        since=row.since,
        timeout_seconds=row.timeout_seconds,
        secret_info=SecretInfo(**secret_info_row) if secret_info_row else None,
        checks={kind: ConnectionCheck(**record) for kind, record in checks_row.items()},
        request_limit=row.request_limit,
        in_use_requests=row.in_use_requests,
        polling=PollingConfig(**{**_POLLING_DEFAULTS, **(row.polling or {})}),
    )


def _checks_json(erp_instance: ErpInstance) -> dict:
    return {kind: asdict(record) for kind, record in erp_instance.checks.items()}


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
            "environment": erp_instance.environment,
            "since": erp_instance.since,
            "timeout_seconds": erp_instance.timeout_seconds,
            "secret_info": asdict(erp_instance.secret_info) if erp_instance.secret_info else None,
            "checks": _checks_json(erp_instance),
            "request_limit": erp_instance.request_limit,
            "in_use_requests": erp_instance.in_use_requests,
            "polling": asdict(erp_instance.polling),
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
                    environment=erp_instance.environment,
                    since=erp_instance.since,
                    timeout_seconds=erp_instance.timeout_seconds,
                    secret_info=(
                        asdict(erp_instance.secret_info) if erp_instance.secret_info else None
                    ),
                    checks=_checks_json(erp_instance),
                    request_limit=erp_instance.request_limit,
                    polling=asdict(erp_instance.polling),
                    # `in_use_requests` is deliberately not written here — it's mutated
                    # only through `increment_in_use`/`decrement_in_use`'s atomic SQL, never
                    # by this now-possibly-stale snapshot (same reasoning as `checks`,
                    # below: a slow edit must never clobber a real request's live count).
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def increment_in_use(self, erp_instance_id: ErpInstanceId) -> None:
        session = self._session_factory()
        try:
            session.execute(
                erp_instances_table.update()
                .where(erp_instances_table.c.erp_instance_id == str(erp_instance_id))
                .values(in_use_requests=erp_instances_table.c.in_use_requests + 1)
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def decrement_in_use(self, erp_instance_id: ErpInstanceId) -> None:
        session = self._session_factory()
        try:
            session.execute(
                erp_instances_table.update()
                .where(erp_instances_table.c.erp_instance_id == str(erp_instance_id))
                .values(in_use_requests=func.greatest(erp_instances_table.c.in_use_requests - 1, 0))
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def update_checks(self, erp_instance_id: ErpInstanceId, patch: dict) -> None:
        """An atomic JSONB merge (BE-12) — see the port's docstring: `checks || patch` at
        the database, never a read-then-write, so a concurrent `record_check`/`run_checks`
        for a *different* check kind on the same erp_instance can never be lost to this one
        overwriting the whole column from a stale snapshot."""
        patch_json = {kind: asdict(record) for kind, record in patch.items()}
        session = self._session_factory()
        try:
            session.execute(
                erp_instances_table.update()
                .where(erp_instances_table.c.erp_instance_id == str(erp_instance_id))
                .values(checks=erp_instances_table.c.checks.op("||")(cast(patch_json, JSONB)))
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
