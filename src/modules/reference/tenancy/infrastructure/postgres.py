"""Postgres-backed binding repository — the `BindingRepository` port on
`tenant_erp_instance_bindings`.

The two `UNIQUE` constraints from migration 0001 are the real source of truth for the
uniqueness invariants; `BindingService` pre-checks in the app layer, but concurrent
requests race that check, so `add` turns the DB's `IntegrityError` into the same
`BindingConflict` the app layer raises on its own pre-check (defense in depth).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Column, MetaData, String, Table, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError

from src.shared.types import BindingId, ErpInstanceId, TenantId

from ..domain.errors import BindingConflict
from ..domain.models import BindingStatus, Reseller, TenantErpInstanceBinding

if TYPE_CHECKING:
    from sqlalchemy.engine import Row
    from sqlalchemy.orm import Session, sessionmaker

_metadata = MetaData()

tenant_erp_instance_bindings_table = Table(
    "tenant_erp_instance_bindings",
    _metadata,
    Column("binding_id", String, primary_key=True),
    Column("tenant_id", String, nullable=False),
    Column("erp_instance_id", String, nullable=False),
    Column("erp_customer_id", String, nullable=False),
    Column("status", String, nullable=False),
)

resellers_table = Table(
    "resellers",
    _metadata,
    Column("tenant_id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("status", String, nullable=False, server_default="active"),
    Column("contact_email", String, nullable=True),
)


def _reseller_to_model(row: Row) -> Reseller:
    return Reseller(
        tenant_id=TenantId(row.tenant_id),
        name=row.name,
        status=row.status,
        contact_email=row.contact_email,
    )


def _to_model(row: Row) -> TenantErpInstanceBinding:
    return TenantErpInstanceBinding(
        binding_id=BindingId(row.binding_id),
        tenant_id=TenantId(row.tenant_id),
        erp_instance_id=ErpInstanceId(row.erp_instance_id),
        erp_customer_id=row.erp_customer_id,
        status=BindingStatus(row.status),
    )


class PostgresBindingRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def add(self, binding: TenantErpInstanceBinding) -> None:
        session = self._session_factory()
        try:
            session.execute(
                tenant_erp_instance_bindings_table.insert().values(
                    binding_id=str(binding.binding_id),
                    tenant_id=str(binding.tenant_id),
                    erp_instance_id=str(binding.erp_instance_id),
                    erp_customer_id=binding.erp_customer_id,
                    status=binding.status.value,
                )
            )
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            if getattr(exc.orig, "pgcode", None) == "23505":  # unique_violation only — FK
                raise BindingConflict(  # violations (e.g. unknown erp_instance_id) are a real error
                    f"binding for tenant/erp_instance or erp_instance/customer "
                    f"already exists: {exc.orig}"
                ) from exc
            raise
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get(self, binding_id: BindingId) -> TenantErpInstanceBinding | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(tenant_erp_instance_bindings_table).where(
                    tenant_erp_instance_bindings_table.c.binding_id == str(binding_id)
                )
            ).first()
        finally:
            session.close()
        return _to_model(row) if row is not None else None

    def update(self, binding: TenantErpInstanceBinding) -> None:
        session = self._session_factory()
        try:
            session.execute(
                tenant_erp_instance_bindings_table.update()
                .where(tenant_erp_instance_bindings_table.c.binding_id == str(binding.binding_id))
                .values(status=binding.status.value)
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def find_by_tenant_and_erp_instance(
        self, tenant_id: TenantId, erp_instance_id: ErpInstanceId
    ) -> TenantErpInstanceBinding | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(tenant_erp_instance_bindings_table).where(
                    tenant_erp_instance_bindings_table.c.tenant_id == str(tenant_id),
                    tenant_erp_instance_bindings_table.c.erp_instance_id == str(erp_instance_id),
                    tenant_erp_instance_bindings_table.c.status != BindingStatus.REMOVED.value,
                )
            ).first()
        finally:
            session.close()
        return _to_model(row) if row is not None else None

    def find_by_erp_instance_and_customer(
        self, erp_instance_id: ErpInstanceId, erp_customer_id: str
    ) -> TenantErpInstanceBinding | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(tenant_erp_instance_bindings_table).where(
                    tenant_erp_instance_bindings_table.c.erp_instance_id == str(erp_instance_id),
                    tenant_erp_instance_bindings_table.c.erp_customer_id == erp_customer_id,
                    tenant_erp_instance_bindings_table.c.status != BindingStatus.REMOVED.value,
                )
            ).first()
        finally:
            session.close()
        return _to_model(row) if row is not None else None

    def list_all(self) -> list[TenantErpInstanceBinding]:
        session = self._session_factory()
        try:
            rows = session.execute(select(tenant_erp_instance_bindings_table)).all()
        finally:
            session.close()
        return [_to_model(row) for row in rows]


class PostgresResellerRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def upsert(self, tenant_id: TenantId, name: str) -> None:
        session = self._session_factory()
        try:
            stmt = pg_insert(resellers_table).values(
                tenant_id=str(tenant_id), name=name, status="active"
            )
            # Only `name` changes here — an existing row's status/contact_email are left
            # alone, same as InMemoryResellerRepository.upsert.
            stmt = stmt.on_conflict_do_update(index_elements=["tenant_id"], set_={"name": name})
            session.execute(stmt)
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get(self, tenant_id: TenantId) -> Reseller | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(resellers_table).where(resellers_table.c.tenant_id == str(tenant_id))
            ).first()
        finally:
            session.close()
        return _reseller_to_model(row) if row is not None else None

    def list_all(self) -> list[Reseller]:
        session = self._session_factory()
        try:
            rows = session.execute(select(resellers_table)).all()
        finally:
            session.close()
        return [_reseller_to_model(row) for row in rows]

    def update(self, reseller: Reseller) -> None:
        session = self._session_factory()
        try:
            session.execute(
                resellers_table.update()
                .where(resellers_table.c.tenant_id == str(reseller.tenant_id))
                .values(
                    name=reseller.name,
                    status=reseller.status,
                    contact_email=reseller.contact_email,
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
