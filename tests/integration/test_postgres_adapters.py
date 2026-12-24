"""Integration tests for the Phase 3 Postgres adapters (Phase 3 item A).

Requires a reachable Postgres with migrations applied. Self-skips (not a failure) when
`sqlalchemy`/`psycopg2` aren't installed or `DATABASE_URL` isn't reachable — this sandbox
has neither. Run for real via:
    docker compose up -d postgres && alembic upgrade head
    pytest tests/integration/test_postgres_adapters.py
"""

from __future__ import annotations

import uuid

import pytest

pytest.importorskip("sqlalchemy")

from sqlalchemy import text  # noqa: E402
from src.modules.integration.webhooks_inbound.infrastructure.postgres import (  # noqa: E402
    PostgresDedupStore,
    PostgresOrderLocator,
)
from src.modules.reference.erp_instances.domain.models import (  # noqa: E402
    ConnectionCheck,
    ErpInstance,
    ErpInstanceStatus,
)
from src.modules.reference.erp_instances.infrastructure.postgres import (  # noqa: E402
    PostgresErpInstanceRepository,
)
from src.modules.reference.tenancy.domain.errors import BindingConflict  # noqa: E402
from src.modules.reference.tenancy.domain.models import (  # noqa: E402
    Reseller,
    TenantErpInstanceBinding,
)
from src.modules.reference.tenancy.infrastructure.postgres import (  # noqa: E402
    PostgresBindingRepository,
    PostgresResellerRepository,
)
from src.modules.sales.ordering.domain.models import OrderState  # noqa: E402
from src.modules.sales.ordering.projections.postgres_store import (  # noqa: E402
    PostgresOrderProjectionStore,
)
from src.modules.sales.ordering.projections.read_models import OrderLineView  # noqa: E402
from src.shared.persistence.engine import get_session_factory  # noqa: E402
from src.shared.types import BindingId, ErpInstanceId, OrderId, TenantId  # noqa: E402

try:
    _factory = get_session_factory()
    with _factory() as _probe:
        _probe.execute(text("SELECT 1"))
except Exception as exc:  # pragma: no cover - environment-dependent
    pytest.skip(f"Postgres not reachable: {exc}", allow_module_level=True)


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


# Every row this file creates gets tracked here and deleted in `_cleanup` below. Rows
# left behind aren't just clutter: a worker's reconcile scheduler and delivery consumer
# iterate ALL active erp_instances, so a stray one with a fake secret_ref makes the worker
# raise on every poll. (Learned the hard way — see aidlc-docs/audit.md.)
_created_erp_instance_ids: list[str] = []
_created_order_ids: list[str] = []
_created_dedup_keys: list[str] = []
_created_reseller_tenant_ids: list[str] = []


@pytest.fixture(autouse=True, scope="module")
def _cleanup():
    yield
    with _factory() as session, session.begin():
        if _created_order_ids:
            session.execute(
                text("DELETE FROM order_status_history WHERE order_id = ANY(:ids)"),
                {"ids": _created_order_ids},
            )
            session.execute(
                text("DELETE FROM orders WHERE order_id = ANY(:ids)"), {"ids": _created_order_ids}
            )
        if _created_erp_instance_ids:
            session.execute(
                text("DELETE FROM tenant_erp_instance_bindings WHERE erp_instance_id = ANY(:ids)"),
                {"ids": _created_erp_instance_ids},
            )
            session.execute(
                text("DELETE FROM erp_instances WHERE erp_instance_id = ANY(:ids)"),
                {"ids": _created_erp_instance_ids},
            )
        if _created_dedup_keys:
            session.execute(
                text("DELETE FROM processed_events WHERE event_id = ANY(:ids)"),
                {"ids": _created_dedup_keys},
            )
        if _created_reseller_tenant_ids:
            session.execute(
                text("DELETE FROM resellers WHERE tenant_id = ANY(:ids)"),
                {"ids": _created_reseller_tenant_ids},
            )


def _make_erp_instance() -> ErpInstance:
    """items.owning_erp_instance_id and tenant_erp_instance_bindings.erp_instance_id are both
    FKs to erp_instances (migration 0001) — tests that reference a erp_instance must
    create a real one first, not just mint a random id."""
    conn = ErpInstance(
        erp_instance_id=ErpInstanceId(_id("conn")),
        erp_type="ODOO",
        label="Test Odoo",
        base_url="http://odoo:8069",
        credentials={"database": "odoo", "username": "admin"},
        secret_ref="arn:secret:test",
    )
    PostgresErpInstanceRepository(_factory).add(conn)
    _created_erp_instance_ids.append(str(conn.erp_instance_id))
    return conn


def test_erp_instance_repository_roundtrip() -> None:
    repo = PostgresErpInstanceRepository(_factory)
    conn = _make_erp_instance()
    assert repo.get(conn.erp_instance_id) == conn
    assert conn in repo.list_active()


def test_erp_instance_repository_update_persists_status_and_label() -> None:
    repo = PostgresErpInstanceRepository(_factory)
    conn = _make_erp_instance()
    conn.status = ErpInstanceStatus.PAUSED
    conn.label = "Renamed Odoo"
    repo.update(conn)
    reloaded = repo.get(conn.erp_instance_id)
    assert reloaded is not None
    assert reloaded.status is ErpInstanceStatus.PAUSED
    assert reloaded.label == "Renamed Odoo"


def test_erp_instance_repository_roundtrip_with_be12_fields() -> None:
    """The base roundtrip test above uses only `_make_erp_instance()`'s defaults — this
    exercises the BE-12 columns (`secret_info`, `environment`, `timeout_seconds`) with
    real, non-default values, including a JSONB `secret_info`."""
    from src.modules.reference.erp_instances.domain.models import SecretInfo

    repo = PostgresErpInstanceRepository(_factory)
    conn = _make_erp_instance()
    conn.secret_info = SecretInfo(
        saved_at="2026-12-24T00:00:00+00:00", saved_by="pat", last4="z9z9"
    )
    conn.environment = "sandbox"
    conn.timeout_seconds = 42.5
    repo.update(conn)
    reloaded = repo.get(conn.erp_instance_id)
    assert reloaded == conn


def test_erp_instance_repository_update_checks_writes_only_the_checks_column() -> None:
    """BE-12: `update_checks` must not revert a concurrent edit to any other column — the
    exact race a full `update(erp_instance)` from a stale snapshot would reintroduce."""
    repo = PostgresErpInstanceRepository(_factory)
    conn = _make_erp_instance()
    conn.label = "Renamed while the check ran"
    repo.update(conn)
    repo.update_checks(
        conn.erp_instance_id, {"sign_in": ConnectionCheck("sign_in", "passed", at="2026-12-24")}
    )
    reloaded = repo.get(conn.erp_instance_id)
    assert reloaded is not None
    assert reloaded.label == "Renamed while the check ran"
    assert reloaded.checks["sign_in"].outcome == "passed"


def test_erp_instance_repository_update_checks_merges_not_replaces() -> None:
    """BE-12: two patches for different check kinds must both survive — the atomic
    `checks || patch` merge, not a read-then-write of the whole column."""
    repo = PostgresErpInstanceRepository(_factory)
    conn = _make_erp_instance()
    repo.update_checks(
        conn.erp_instance_id, {"sign_in": ConnectionCheck("sign_in", "passed", at="2026-12-24")}
    )
    repo.update_checks(
        conn.erp_instance_id, {"sending": ConnectionCheck("sending", "failed", at="2026-12-24")}
    )
    reloaded = repo.get(conn.erp_instance_id)
    assert reloaded is not None
    assert reloaded.checks["sign_in"].outcome == "passed"
    assert reloaded.checks["sending"].outcome == "failed"


def test_binding_repository_enforces_uniqueness_at_db() -> None:
    repo = PostgresBindingRepository(_factory)
    tenant = TenantId(_id("tnt"))
    erp_instance = _make_erp_instance().erp_instance_id
    binding = TenantErpInstanceBinding(
        binding_id=BindingId(_id("bind")),
        tenant_id=tenant,
        erp_instance_id=erp_instance,
        erp_customer_id="cust_1",
    )
    repo.add(binding)
    assert repo.find_by_tenant_and_erp_instance(tenant, erp_instance) == binding

    dup = TenantErpInstanceBinding(
        binding_id=BindingId(_id("bind")),
        tenant_id=tenant,
        erp_instance_id=erp_instance,
        erp_customer_id="cust_2",
    )
    with pytest.raises(BindingConflict):
        repo.add(dup)


def test_order_projection_store_reseller_view_excludes_erp_identity() -> None:
    store = PostgresOrderProjectionStore(_factory)
    order_id = _id("ord")
    tenant = _id("tnt")
    erp_instance = _id("conn")
    _created_order_ids.append(order_id)

    store.create(order_id, tenant, "PO-1", [OrderLineView("sku-1", 2.0, "EA")])
    store.set_owning_erp_instance(order_id, erp_instance)
    store.set_erp_order_id(order_id, "S00099")
    store.set_state(order_id, OrderState.CONFIRMED, "2026-09-27T00:00:00+00:00")

    reseller = store.get_reseller_view(tenant, order_id)
    assert reseller is not None
    assert reseller.status == "CONFIRMED"
    # _line_from_json falls back line_id to product_key when the stored value is empty
    # (store.create was called with no explicit line_id above) — this is the documented
    # read-side fallback, not a round-trip bug.
    assert reseller.lines == [OrderLineView("sku-1", 2.0, "EA", line_id="sku-1")]
    assert not hasattr(reseller, "erp_order_id")  # FR-19: reseller view never carries ERP identity

    operator = store.get_operator_view(order_id)
    assert operator is not None
    assert operator.erp_order_id == "S00099"
    assert operator.owning_erp_instance_id == erp_instance
    assert len(operator.timeline) == 1

    assert store.get_reseller_view(TenantId(_id("other-tenant")), order_id) is None  # fail-closed


def test_reseller_repository_upsert_then_update_status_and_contact_email() -> None:
    """BE-10: migration 0034 adds status/contact_email; `update()` sets both, and a later
    `upsert()` (what createBinding/renameReseller call for a rename) must not reset them
    back to defaults — the real trap this ticket's repository change had to avoid."""
    repo = PostgresResellerRepository(_factory)
    tenant = TenantId(_id("tnt"))
    _created_reseller_tenant_ids.append(str(tenant))
    email = "ops@acme.example.com"

    repo.upsert(tenant, "Acme Resellers")
    created = repo.get(tenant)
    assert created == Reseller(tenant_id=tenant, name="Acme Resellers")

    repo.update(
        Reseller(tenant_id=tenant, name="Acme Resellers", status="paused", contact_email=email)
    )
    paused = repo.get(tenant)
    assert paused == Reseller(
        tenant_id=tenant, name="Acme Resellers", status="paused", contact_email=email
    )

    repo.upsert(tenant, "Acme Resellers Inc")
    renamed = repo.get(tenant)
    assert renamed == Reseller(
        tenant_id=tenant, name="Acme Resellers Inc", status="paused", contact_email=email
    )
    assert tenant in [r.tenant_id for r in repo.list_all()]


def test_webhook_dedup_and_locator_see_the_projection_store() -> None:
    dedup = PostgresDedupStore(_factory)
    locator = PostgresOrderLocator(_factory)
    key = _id("evt")
    _created_dedup_keys.append(key)
    assert not dedup.seen(key)
    dedup.mark(key)
    assert dedup.seen(key)

    store = PostgresOrderProjectionStore(_factory)
    order_id = _id("ord")
    erp_instance = ErpInstanceId(_id("conn"))
    _created_order_ids.append(order_id)
    store.create(order_id, _id("tnt"), "PO-2", [])
    store.set_owning_erp_instance(order_id, str(erp_instance))
    store.set_erp_order_id(order_id, "S00100")

    assert locator.find_order(erp_instance, "S00100") == OrderId(order_id)
    assert locator.find_order(erp_instance, "no-such-order") is None
