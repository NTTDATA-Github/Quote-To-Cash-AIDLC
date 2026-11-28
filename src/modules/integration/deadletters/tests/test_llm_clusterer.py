from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from src.modules.integration.deadletters.domain.models import ClusterVerdict, DeadLetter
from src.modules.integration.deadletters.infrastructure.llm_clusterer import (
    LlmDeadLetterClusterer,
    UnavailableDeadLetterClusterer,
)

if TYPE_CHECKING:
    import pytest

NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def _dl(id_: str, reason: str = "Request timed out") -> DeadLetter:
    return DeadLetter(
        id=id_,
        source="order-delivery",
        event_id=id_,
        event_type="OrderSentToErp",
        stream_id=f"ord_{id_}",
        reason=reason,
        description=None,
        delivery_count=3,
        enqueued_at=NOW,
        dead_lettered_at=NOW,
    )


class _Client:
    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.calls = 0

    def ask(self, system: str, user: str, max_tokens: int = 0) -> str:
        self.calls += 1
        return self.answer


def test_a_valid_reply_is_used_as_is() -> None:
    reply = json.dumps(
        {"clusters": [{"label": "timeouts", "verdict": "SAFE_TO_RESEND", "ids": ["a", "b"]}]}
    )
    client = _Client(reply)
    clusters = LlmDeadLetterClusterer(lambda: client).cluster([_dl("a"), _dl("b")])

    assert len(clusters) == 1
    assert clusters[0].verdict_source == "AI"


def test_the_same_batch_is_not_sent_to_the_model_twice() -> None:
    reply = json.dumps({"clusters": [{"label": "x", "verdict": "SAFE_TO_RESEND", "ids": ["a"]}]})
    client = _Client(reply)
    clusterer = LlmDeadLetterClusterer(lambda: client)

    clusterer.cluster([_dl("a")])
    clusterer.cluster([_dl("a")])

    assert client.calls == 1


def test_a_changed_batch_is_sent_again() -> None:
    reply = json.dumps({"clusters": [{"label": "x", "verdict": "SAFE_TO_RESEND", "ids": ["a"]}]})
    client = _Client(reply)
    clusterer = LlmDeadLetterClusterer(lambda: client)

    clusterer.cluster([_dl("a")])
    clusterer.cluster([_dl("a"), _dl("b")])

    assert client.calls == 2


def test_a_reply_that_fails_validation_falls_back_to_rule_clusters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("src.shared.llm.client.time.sleep", lambda _seconds: None)
    client = _Client("not even json")
    clusters = LlmDeadLetterClusterer(lambda: client).cluster([_dl("a")])

    assert len(clusters) == 1
    assert clusters[0].verdict_source == "RULE"
    assert clusters[0].verdict is ClusterVerdict.SAFE_TO_RESEND  # "timed out" -> transient


def test_a_client_that_always_raises_falls_back_to_rule_clusters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("src.shared.llm.client.time.sleep", lambda _seconds: None)

    class _Failing:
        def ask(self, system: str, user: str, max_tokens: int = 0) -> str:
            raise RuntimeError("provider down")

    clusters = LlmDeadLetterClusterer(lambda: _Failing()).cluster([_dl("a")])

    assert clusters[0].verdict_source == "RULE"


def test_a_failed_call_is_not_cached_and_is_retried_next_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A transient provider failure must never pin a batch to the rule fallback - the
    very next call for the same batch has to try the model again."""
    monkeypatch.setattr("src.shared.llm.client.time.sleep", lambda _seconds: None)

    class _FailsThreeTimesThenSucceeds:
        def __init__(self) -> None:
            self.calls = 0

        def ask(self, system: str, user: str, max_tokens: int = 0) -> str:
            self.calls += 1
            if self.calls <= 3:  # retry_with_backoff's max_attempts for one cluster() call
                raise RuntimeError("provider down")
            return json.dumps(
                {"clusters": [{"label": "x", "verdict": "SAFE_TO_RESEND", "ids": ["a"]}]}
            )

    client = _FailsThreeTimesThenSucceeds()
    clusterer = LlmDeadLetterClusterer(lambda: client)

    first = clusterer.cluster([_dl("a")])
    assert first[0].verdict_source == "RULE"
    assert client.calls == 3

    second = clusterer.cluster([_dl("a")])
    assert second[0].verdict_source == "AI"
    assert client.calls == 4


def test_empty_input_short_circuits_without_calling_the_client() -> None:
    client = _Client("irrelevant")
    assert LlmDeadLetterClusterer(lambda: client).cluster([]) == []
    assert client.calls == 0


def test_unavailable_clusterer_always_uses_rule_clusters() -> None:
    clusters = UnavailableDeadLetterClusterer().cluster([_dl("a")])
    assert clusters[0].verdict_source == "RULE"
