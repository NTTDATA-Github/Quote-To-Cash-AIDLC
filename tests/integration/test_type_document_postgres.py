"""Postgres round-trip for BE-08/BE-26's `erp_type_documents` and `erp_instance_overrides`
tables (migrations 0030/0035). Self-skips (not a failure) when `sqlalchemy`/`psycopg2`
aren't installed or `DATABASE_URL` isn't reachable, same as test_postgres_adapters.py. Run
for real via:
    docker compose up -d postgres && alembic upgrade head
    pytest tests/integration/test_type_document_postgres.py
"""

from __future__ import annotations

import uuid

import pytest

pytest.importorskip("sqlalchemy")

from sqlalchemy import text  # noqa: E402
from src.modules.integration.erp.type_document.domain.models import (  # noqa: E402
    InstanceOverride,
    InstanceOverrideContent,
    TypeDocumentContent,
    TypeDocumentVersion,
)
from src.modules.integration.erp.type_document.infrastructure.postgres import (  # noqa: E402
    PostgresInstanceOverrideRepository,
    PostgresTypeDocumentRepository,
)
from src.shared.persistence.engine import get_session_factory  # noqa: E402

try:
    _factory = get_session_factory()
    with _factory() as _probe:
        _probe.execute(text("SELECT 1"))
except Exception as exc:  # pragma: no cover - environment-dependent
    pytest.skip(f"Postgres not reachable: {exc}", allow_module_level=True)


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


_created_erp_types: list[str] = []
_created_erp_instance_ids: list[str] = []


@pytest.fixture(autouse=True, scope="module")
def _cleanup():
    yield
    with _factory() as session, session.begin():
        if _created_erp_types:
            session.execute(
                text("DELETE FROM erp_type_documents WHERE erp_type = ANY(:ids)"),
                {"ids": _created_erp_types},
            )
        if _created_erp_instance_ids:
            session.execute(
                text("DELETE FROM erp_instance_overrides WHERE erp_instance_id = ANY(:ids)"),
                {"ids": _created_erp_instance_ids},
            )


def test_type_document_repository_roundtrip_and_mark_live_retires_the_previous_one() -> None:
    repo = PostgresTypeDocumentRepository(_factory)
    erp_type = _id("TYPE")
    _created_erp_types.append(erp_type)

    v1 = TypeDocumentVersion(
        erp_type=erp_type,
        version=1,
        status="draft",
        content=TypeDocumentContent(),
        created_at="2026-12-24T00:00:00+00:00",
        created_by="alice",
    )
    repo.add(v1)
    assert repo.max_version(erp_type) == 1
    assert repo.get_draft(erp_type) == v1
    assert repo.get_live(erp_type) is None

    repo.mark_live(erp_type, 1, "bob", "2026-12-24T01:00:00+00:00")
    live = repo.get_live(erp_type)
    assert live is not None
    assert live.status == "live"
    assert live.approved_by == "bob"

    v2 = TypeDocumentVersion(
        erp_type=erp_type,
        version=2,
        status="draft",
        content=TypeDocumentContent(),
        created_at="2026-12-24T02:00:00+00:00",
        created_by="carol",
    )
    repo.add(v2)
    repo.mark_live(erp_type, 2, "dave", "2026-12-24T03:00:00+00:00")

    assert repo.get_live(erp_type).version == 2
    assert repo.get_version(erp_type, 1).status == "retired"
    assert [v.version for v in repo.list_versions(erp_type)] == [1, 2]


def test_instance_override_repository_roundtrip() -> None:
    repo = PostgresInstanceOverrideRepository(_factory)
    erp_instance_id = _id("conn")
    _created_erp_instance_ids.append(erp_instance_id)

    v1 = InstanceOverride(
        erp_instance_id=erp_instance_id,
        erp_type="ODOO",
        version=1,
        status="draft",
        content=InstanceOverrideContent(),
        updated_at="2026-12-24T00:00:00+00:00",
        updated_by="alice",
    )
    repo.add(v1)
    assert repo.max_version(erp_instance_id) == 1
    assert repo.get_draft(erp_instance_id) == v1
    assert repo.get_live(erp_instance_id) is None
    assert repo.get_version(erp_instance_id, 1) == v1
    assert repo.list_for_type("ODOO") == [v1]


def test_saving_a_new_draft_does_not_clobber_the_live_version_in_postgres() -> None:
    """The exact bug BE-26 fixes, proven against a real Postgres row set: approving v1
    makes it live; adding v2 (a second draft) must land on its own row, never overwrite
    v1's, so `get_live` keeps returning v1 unaffected until v2 is itself approved."""
    repo = PostgresInstanceOverrideRepository(_factory)
    erp_instance_id = _id("conn")
    _created_erp_instance_ids.append(erp_instance_id)

    v1 = InstanceOverride(
        erp_instance_id=erp_instance_id,
        erp_type="ODOO",
        version=1,
        status="draft",
        content=InstanceOverrideContent(field_overrides={"f1": None}),
        updated_at="2026-12-24T00:00:00+00:00",
        updated_by="alice",
    )
    repo.add(v1)
    repo.mark_live(erp_instance_id, 1, "bob", "2026-12-24T01:00:00+00:00")
    live_before = repo.get_live(erp_instance_id)
    assert live_before.status == "live"
    assert live_before.version == 1

    v2 = InstanceOverride(
        erp_instance_id=erp_instance_id,
        erp_type="ODOO",
        version=2,
        status="draft",
        content=InstanceOverrideContent(),
        updated_at="2026-12-24T02:00:00+00:00",
        updated_by="carol",
    )
    repo.add(v2)

    # the live row (v1) is completely unaffected by the new draft
    live_after = repo.get_live(erp_instance_id)
    assert live_after == live_before
    assert repo.get_draft(erp_instance_id) == v2

    # approving v2 retires v1 and promotes v2 — never deletes v1's row
    repo.mark_live(erp_instance_id, 2, "dave", "2026-12-24T03:00:00+00:00")
    assert repo.get_live(erp_instance_id).version == 2
    assert repo.get_version(erp_instance_id, 1).status == "retired"
