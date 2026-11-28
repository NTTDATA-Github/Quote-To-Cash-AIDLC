from __future__ import annotations

from datetime import UTC, datetime

import pytest

from src.modules.integration.deadletters.application.service import DeadLetterService
from src.modules.integration.deadletters.domain.models import ActionStatus, DeadLetterNotFound
from src.modules.integration.deadletters.infrastructure.memory import (
    InMemoryDeadLetterQueue,
    InMemoryResendPurgeHistory,
    StubDeadLetterQueue,
)

NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def _service() -> tuple[DeadLetterService, InMemoryDeadLetterQueue]:
    queue = InMemoryDeadLetterQueue()
    queue.seed_demo(now=NOW)
    return DeadLetterService(queue, InMemoryResendPurgeHistory(), clock=lambda: NOW), queue


def test_seeded_demo_data_clusters_into_the_four_designed_groups() -> None:
    service, _ = _service()
    clusters = service.clusters()
    assert len(clusters) == 4
    assert sum(len(c.member_ids) for c in clusters) == len(service.list_dead_letters())


def test_resend_removes_from_the_queue_and_records_history() -> None:
    service, _ = _service()
    one_id = service.list_dead_letters()[0].id

    outcomes = service.resend([one_id], performed_by="operator1")

    assert len(outcomes) == 1
    assert outcomes[0].status is ActionStatus.RESENT
    assert one_id not in [dl.id for dl in service.list_dead_letters()]
    history = service.history()
    assert len(history) == 1
    assert history[0].dead_letter_id == one_id
    assert history[0].performed_by == "operator1"
    assert history[0].bulk is False


def test_bulk_resend_records_bulk_true_and_the_cluster_verdict() -> None:
    service, _ = _service()
    cluster = service.clusters()[0]

    service.resend(
        list(cluster.member_ids),
        performed_by="operator1",
        bulk=True,
        verdict_at_time=cluster.verdict,
    )

    history = service.history()
    assert len(history) == len(cluster.member_ids)
    assert all(h.bulk is True for h in history)
    assert all(h.verdict_at_time == cluster.verdict for h in history)


def test_purge_is_recorded_distinctly_from_resend() -> None:
    service, _ = _service()
    one_id = service.list_dead_letters()[0].id

    service.purge([one_id], performed_by="operator1")

    assert service.history()[0].action.value == "PURGED"


def test_acting_on_an_id_that_no_longer_exists_reports_not_found_not_an_error() -> None:
    service, _ = _service()

    outcomes = service.resend(["does-not-exist"], performed_by="operator1")

    assert len(outcomes) == 1
    assert outcomes[0].status is ActionStatus.NOT_FOUND
    assert service.history() == []


def test_a_mixed_batch_reports_one_outcome_per_id_independently() -> None:
    """The dead-letter queue is live Service Bus state - between page load and click, one
    id might already be gone. The caller needs to know exactly which ones actually acted,
    not just whether the batch as a whole "succeeded"."""
    service, _ = _service()
    real_ids = [dl.id for dl in service.list_dead_letters()[:2]]

    outcomes = service.resend([*real_ids, "ghost-id"], performed_by="operator1")

    assert len(outcomes) == 3
    by_id = {o.dead_letter_id: o.status for o in outcomes}
    assert by_id[real_ids[0]] is ActionStatus.RESENT
    assert by_id[real_ids[1]] is ActionStatus.RESENT
    assert by_id["ghost-id"] is ActionStatus.NOT_FOUND


def test_a_failing_action_is_reported_as_failed_not_raised() -> None:
    service, queue = _service()
    one_id = service.list_dead_letters()[0].id

    def boom(_id: str) -> None:
        raise RuntimeError("Service Bus is unreachable")

    queue.resend = boom  # type: ignore[method-assign]

    outcomes = service.resend([one_id], performed_by="operator1")

    assert outcomes[0].status is ActionStatus.FAILED
    assert outcomes[0].error == "Service Bus is unreachable"
    # A failed action is never recorded as if it succeeded.
    assert service.history() == []


def test_history_is_newest_first() -> None:
    queue = InMemoryDeadLetterQueue()
    queue.seed_demo(now=NOW)
    ticks = iter([NOW, NOW.replace(minute=5)])
    service = DeadLetterService(queue, InMemoryResendPurgeHistory(), clock=lambda: next(ticks))
    ids = [dl.id for dl in service.list_dead_letters()[:2]]

    service.purge([ids[0]], performed_by="operator1")
    service.purge([ids[1]], performed_by="operator1")

    history = service.history()
    assert history[0].dead_letter_id == ids[1]
    assert history[1].dead_letter_id == ids[0]


def test_resend_with_no_verdict_context_records_none() -> None:
    service, _ = _service()
    one_id = service.list_dead_letters()[0].id

    service.resend([one_id], performed_by="operator1")

    assert service.history()[0].verdict_at_time is None


def test_stub_queue_is_always_empty_and_never_finds_anything_to_act_on() -> None:
    """The postgres profile's placeholder until the real Service Bus adapter exists
    (slice 4) - must never silently pretend to succeed."""
    queue = StubDeadLetterQueue()
    assert queue.list_dead_letters() == []

    with pytest.raises(DeadLetterNotFound):
        queue.resend("anything")
    with pytest.raises(DeadLetterNotFound):
        queue.purge("anything")


def test_service_over_the_stub_queue_reports_not_found_not_an_error() -> None:
    service = DeadLetterService(StubDeadLetterQueue(), InMemoryResendPurgeHistory())

    outcomes = service.resend(["anything"], performed_by="operator1")

    assert outcomes[0].status is ActionStatus.NOT_FOUND
    assert service.history() == []
