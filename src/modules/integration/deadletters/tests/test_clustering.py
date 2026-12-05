from __future__ import annotations

from datetime import UTC, datetime

from src.modules.integration.deadletters.domain.clustering import cluster_by_rule
from src.modules.integration.deadletters.domain.models import ClusterVerdict, DeadLetter

NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def _dl(
    id_: str,
    source: str = "order-delivery",
    event_type: str = "OrderSentToErp",
    reason: str | None = "Request timed out",
    description: str | None = None,
) -> DeadLetter:
    return DeadLetter(
        id=id_,
        source=source,
        event_id=id_,
        event_type=event_type,
        stream_id=f"ord_{id_}",
        reason=reason,
        description=description,
        delivery_count=3,
        enqueued_at=NOW,
        dead_lettered_at=NOW,
    )


def test_dead_letters_with_the_same_source_type_and_reason_cluster_together() -> None:
    clusters = cluster_by_rule([_dl("a"), _dl("b"), _dl("c", reason="Something else")])

    assert len(clusters) == 2
    sizes = sorted(len(c.member_ids) for c in clusters)
    assert sizes == [1, 2]


def test_different_source_or_type_never_clusters_together_even_with_same_reason() -> None:
    clusters = cluster_by_rule(
        [
            _dl("a", source="order-delivery"),
            _dl("b", source="order-processing"),
            _dl("c", event_type="InvoiceIssued"),
        ]
    )
    assert len(clusters) == 3


def test_a_timeout_like_reason_is_safe_to_resend() -> None:
    clusters = cluster_by_rule([_dl("a", reason="Request timed out")])
    assert clusters[0].verdict is ClusterVerdict.SAFE_TO_RESEND


def test_an_unrecognised_reason_defaults_to_needs_human_not_purge() -> None:
    clusters = cluster_by_rule([_dl("a", reason="KeyError: missing field")])
    assert clusters[0].verdict is ClusterVerdict.NEEDS_HUMAN


def test_the_rule_clusterer_never_produces_a_purge_verdict() -> None:
    """Purge is destructive - only a human, or a future AI *suggestion* a human still
    has to click, should ever propose it. The deterministic rule layer never does."""
    many_different_reasons = [
        _dl(str(i), reason=reason)
        for i, reason in enumerate(
            ["Request timed out", "KeyError: x", "ErpInstance reset by peer", "Unknown error", None]
        )
    ]
    clusters = cluster_by_rule(many_different_reasons)
    assert all(c.verdict is not ClusterVerdict.PURGE for c in clusters)


def test_clusters_are_sorted_biggest_first() -> None:
    clusters = cluster_by_rule(
        [_dl("a"), _dl("b"), _dl("c"), _dl("d", reason="rare"), _dl("e", reason="rare")]
    )
    assert [len(c.member_ids) for c in clusters] == sorted(
        (len(c.member_ids) for c in clusters), reverse=True
    )


def test_cluster_ids_are_stable_for_the_same_group_within_one_call() -> None:
    clusters = cluster_by_rule([_dl("a"), _dl("b")])
    assert len(clusters) == 1
    assert clusters[0].cluster_id.startswith("rule_")


def test_empty_input_gives_no_clusters() -> None:
    assert cluster_by_rule([]) == []
