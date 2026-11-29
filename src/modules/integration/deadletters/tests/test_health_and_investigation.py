from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from src.modules.integration.deadletters.application.service import DeadLetterService
from src.modules.integration.deadletters.domain.models import ClusterVerdict, DeadLetter
from src.modules.integration.deadletters.infrastructure.investigator import (
    LlmExceptionInvestigator,
    UnavailableExceptionInvestigator,
)
from src.modules.integration.deadletters.infrastructure.memory import (
    InMemoryDeadLetterQueue,
    InMemoryIntegrationHealth,
    InMemoryResendPurgeHistory,
    UnavailableIntegrationHealth,
)

if TYPE_CHECKING:
    import pytest

NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def _dl(id_: str, dead_lettered_at: datetime) -> DeadLetter:
    return DeadLetter(
        id=id_,
        source="order-delivery",
        event_id=id_,
        event_type="OrderSentToErp",
        stream_id=f"ord_{id_}",
        reason="Request timed out",
        description=None,
        delivery_count=3,
        enqueued_at=dead_lettered_at,
        dead_lettered_at=dead_lettered_at,
    )


class _Client:
    def __init__(self, answer: str) -> None:
        self.answer = answer

    def ask(self, system: str, user: str, max_tokens: int = 0) -> str:
        return self.answer


class _Failing:
    def ask(self, system: str, user: str, max_tokens: int = 0) -> str:
        raise RuntimeError("provider down")


def test_in_memory_health_bumps_the_bucket_a_dead_letter_actually_landed_in() -> None:
    queue = InMemoryDeadLetterQueue()
    # ponytail: direct seed, no public setter needed for a test
    queue._items["a"] = _dl("a", NOW - timedelta(minutes=5))
    health = InMemoryIntegrationHealth(queue, clock=lambda: NOW)

    points = health.recent_error_rate()

    assert len(points) > 0
    landed_at = NOW - timedelta(minutes=5)
    bumped = [p for p in points if abs((p.timestamp - landed_at).total_seconds()) < 600]
    assert any(p.error_count >= 2 for p in bumped)
    # total_count must always cover the errors it contains - a rate over 100% would be nonsense.
    assert all(p.total_count >= p.error_count for p in points)
    assert "demo" in InMemoryIntegrationHealth(queue).source_name().lower()


def test_unavailable_health_is_always_empty() -> None:
    assert UnavailableIntegrationHealth().recent_error_rate() == []
    assert UnavailableIntegrationHealth().source_name() == "No signal available"


def test_service_with_no_health_configured_reports_no_signal() -> None:
    service = DeadLetterService(InMemoryDeadLetterQueue(), InMemoryResendPurgeHistory())
    assert service.recent_error_rate() == []


def test_service_with_no_investigator_configured_is_unavailable() -> None:
    service = DeadLetterService(InMemoryDeadLetterQueue(), InMemoryResendPurgeHistory())
    result = service.investigate(["a"], label="x", verdict=ClusterVerdict.NEEDS_HUMAN)
    assert result.available is False


def test_service_investigate_with_unknown_ids_is_unavailable() -> None:
    queue = InMemoryDeadLetterQueue()
    queue.seed_demo(now=NOW)
    investigator = LlmExceptionInvestigator(lambda: _Client("whatever"))
    service = DeadLetterService(queue, InMemoryResendPurgeHistory(), investigator=investigator)
    result = service.investigate(["no-such-id"], label="x", verdict=ClusterVerdict.NEEDS_HUMAN)
    assert result.available is False


def test_service_investigate_delegates_to_a_working_investigator() -> None:
    queue = InMemoryDeadLetterQueue()
    queue.seed_demo(now=NOW)
    one_id = queue.list_dead_letters()[0].id
    answer = "Probable cause: a timeout. Next step: resend."
    service = DeadLetterService(
        queue,
        InMemoryResendPurgeHistory(),
        investigator=LlmExceptionInvestigator(lambda: _Client(answer)),
    )

    result = service.investigate([one_id], label="timeouts", verdict=ClusterVerdict.SAFE_TO_RESEND)

    assert result.available is True
    assert "timeout" in result.explanation.lower()


def test_llm_investigator_falls_back_to_unavailable_on_a_failing_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("src.shared.llm.client.time.sleep", lambda _seconds: None)
    result = LlmExceptionInvestigator(lambda: _Failing()).investigate(
        label="x", verdict=ClusterVerdict.NEEDS_HUMAN, members=[_dl("a", NOW)], health=[]
    )
    assert result.available is False


def test_unavailable_investigator_always_reports_unavailable() -> None:
    result = UnavailableExceptionInvestigator().investigate(
        label="x", verdict=ClusterVerdict.NEEDS_HUMAN, members=[_dl("a", NOW)], health=[]
    )
    assert result.available is False
