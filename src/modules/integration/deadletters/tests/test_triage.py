from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from src.modules.integration.deadletters.domain.models import ClusterVerdict, DeadLetter
from src.modules.integration.deadletters.domain.triage import build_user_prompt, parse_and_validate

NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def _dl(id_: str, reason: str = "x") -> DeadLetter:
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


def _reply(clusters: list[dict]) -> str:
    return json.dumps({"clusters": clusters})


def test_a_well_formed_reply_parses_into_clusters() -> None:
    dls = [_dl("a"), _dl("b"), _dl("c")]
    reply = _reply(
        [
            {"label": "NetSuite timeouts", "verdict": "SAFE_TO_RESEND", "ids": ["a", "b"]},
            {"label": "Schema mismatch", "verdict": "NEEDS_HUMAN", "ids": ["c"]},
        ]
    )

    clusters = parse_and_validate(reply, dls)

    assert len(clusters) == 2
    by_label = {c.label: c for c in clusters}
    assert by_label["NetSuite timeouts"].verdict is ClusterVerdict.SAFE_TO_RESEND
    assert set(by_label["NetSuite timeouts"].member_ids) == {"a", "b"}
    assert by_label["Schema mismatch"].verdict is ClusterVerdict.NEEDS_HUMAN


def test_the_model_can_suggest_purge_unlike_the_rule_clusterer() -> None:
    reply = _reply([{"label": "Cancelled order", "verdict": "PURGE", "ids": ["a"]}])
    clusters = parse_and_validate(reply, [_dl("a")])
    assert clusters[0].verdict is ClusterVerdict.PURGE
    assert clusters[0].verdict_source == "AI"


def test_an_unknown_id_in_the_reply_is_rejected() -> None:
    reply = _reply([{"label": "x", "verdict": "SAFE_TO_RESEND", "ids": ["ghost"]}])
    with pytest.raises(ValueError, match="unknown dead-letter id"):
        parse_and_validate(reply, [_dl("a")])


def test_an_id_in_two_clusters_is_rejected() -> None:
    reply = _reply(
        [
            {"label": "x", "verdict": "SAFE_TO_RESEND", "ids": ["a"]},
            {"label": "y", "verdict": "NEEDS_HUMAN", "ids": ["a"]},
        ]
    )
    with pytest.raises(ValueError, match="more than one cluster"):
        parse_and_validate(reply, [_dl("a")])


def test_a_dropped_id_is_rejected_not_silently_left_out() -> None:
    reply = _reply([{"label": "x", "verdict": "SAFE_TO_RESEND", "ids": ["a"]}])
    with pytest.raises(ValueError, match="unclustered"):
        parse_and_validate(reply, [_dl("a"), _dl("b")])


def test_an_invalid_verdict_is_rejected() -> None:
    reply = _reply([{"label": "x", "verdict": "DELETE_EVERYTHING", "ids": ["a"]}])
    with pytest.raises(ValueError, match="invalid verdict"):
        parse_and_validate(reply, [_dl("a")])


def test_malformed_json_is_rejected() -> None:
    with pytest.raises(ValueError, match="did not return a JSON object"):
        parse_and_validate("I cannot comply with this request.", [_dl("a")])


def test_an_empty_clusters_list_is_rejected() -> None:
    with pytest.raises(ValueError, match="no non-empty"):
        parse_and_validate(_reply([]), [_dl("a")])


def test_the_user_prompt_never_includes_a_stream_id_or_order_id() -> None:
    """Only metadata should ever reach the model - never anything that could identify
    a specific order or customer."""
    prompt = build_user_prompt([_dl("a"), _dl("b")])
    assert "ord_a" not in prompt
    assert "ord_b" not in prompt


def test_the_user_prompt_truncates_long_reasons() -> None:
    long_reason = "x" * 5000
    prompt = build_user_prompt([_dl("a", reason=long_reason)])
    assert len(prompt) < 1000
