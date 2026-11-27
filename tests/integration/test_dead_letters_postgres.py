"""Integration test for PostgresResendPurgeHistory.

Requires a reachable Postgres with migrations applied. Self-skips (not a failure) when
`sqlalchemy` isn't installed or `DATABASE_URL` isn't reachable. Run for real via:
    docker compose up -d postgres && alembic upgrade head
    pytest tests/integration/test_dead_letters_postgres.py
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

pytest.importorskip("sqlalchemy")

from sqlalchemy import text  # noqa: E402
from src.modules.integration.deadletters.domain.models import (  # noqa: E402
    ClusterVerdict,
    DeadLetterAction,
    ResendPurgeRecord,
)
from src.modules.integration.deadletters.infrastructure.postgres import (  # noqa: E402
    PostgresResendPurgeHistory,
)
from src.shared.persistence.engine import get_session_factory  # noqa: E402

try:
    _factory = get_session_factory()
    with _factory() as _probe:
        _probe.execute(text("SELECT 1"))
except Exception as exc:  # pragma: no cover - environment-dependent
    pytest.skip(f"Postgres not reachable: {exc}", allow_module_level=True)


_created_record_ids: list[str] = []


@pytest.fixture(autouse=True, scope="module")
def _cleanup():
    yield
    if _created_record_ids:
        with _factory() as session, session.begin():
            session.execute(
                text("DELETE FROM dead_letter_actions WHERE record_id = ANY(:ids)"),
                {"ids": _created_record_ids},
            )


def _record(**overrides: object) -> ResendPurgeRecord:
    record_id = f"dla_{uuid.uuid4().hex[:8]}"
    _created_record_ids.append(record_id)
    defaults: dict[str, object] = dict(
        record_id=record_id,
        dead_letter_id="dl_1",
        source="order-delivery",
        event_type="OrderSentToErp",
        action=DeadLetterAction.RESENT,
        performed_by="operator1",
        performed_at=datetime.now(UTC),
        verdict_at_time=ClusterVerdict.SAFE_TO_RESEND,
        bulk=True,
    )
    defaults.update(overrides)
    return ResendPurgeRecord(**defaults)  # type: ignore[arg-type]


def test_add_then_list_recent_round_trips_including_the_verdict_enum() -> None:
    repo = PostgresResendPurgeHistory(_factory)
    record = _record()

    repo.add(record)
    found = next(r for r in repo.list_recent() if r.record_id == record.record_id)

    assert found == record


def test_purge_with_no_cluster_verdict_round_trips_as_none() -> None:
    repo = PostgresResendPurgeHistory(_factory)
    record = _record(action=DeadLetterAction.PURGED, verdict_at_time=None, bulk=False)

    repo.add(record)
    found = next(r for r in repo.list_recent() if r.record_id == record.record_id)

    assert found.verdict_at_time is None
    assert found.action is DeadLetterAction.PURGED
    assert found.bulk is False
