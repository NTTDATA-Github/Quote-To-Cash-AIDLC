"""AI clustering over any `LlmClient`, or the deterministic rule clusterer when no
provider is configured. Never raises and never returns nothing - on any failure (no
client, a provider error even after retry, a reply that doesn't validate), falls back to
`cluster_by_rule` for the whole batch. Only a *validated AI* result is cached - a
transient failure is retried on the very next call, never pinned to the fallback until
the queue happens to change.
"""

from __future__ import annotations

import hashlib
import logging
from typing import TYPE_CHECKING

from src.shared.llm.client import retry_with_backoff

from ..domain.clustering import cluster_by_rule
from ..domain.triage import SYSTEM_PROMPT, build_user_prompt, parse_and_validate

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.shared.llm.client import LlmClient

    from ..domain.models import DeadLetter, DeadLetterCluster

log = logging.getLogger("deadletters")


def _batch_key(dead_letters: list[DeadLetter]) -> str:
    # Sorted so the same set of dead letters hashes the same regardless of list order.
    fingerprint = sorted((dl.id, dl.reason or "") for dl in dead_letters)
    return hashlib.sha256(repr(fingerprint).encode()).hexdigest()


class LlmDeadLetterClusterer:
    def __init__(self, client_factory: Callable[[], LlmClient]) -> None:
        # Built on first use, so a missing key only affects triage, never startup.
        self._client_factory = client_factory
        self._client: LlmClient | None = None
        # Only the one most recent *validated* batch - this is triage over whatever's
        # dead-lettered right now, not a growing history of every batch ever asked about.
        self._last: tuple[str, list[DeadLetterCluster]] | None = None

    def cluster(self, dead_letters: list[DeadLetter]) -> list[DeadLetterCluster]:
        if not dead_letters:
            return []
        key = _batch_key(dead_letters)
        if self._last is not None and self._last[0] == key:
            return self._last[1]
        try:
            if self._client is None:
                self._client = self._client_factory()
            client = self._client
            user_prompt = build_user_prompt(dead_letters)
            answer = retry_with_backoff(lambda: client.ask(SYSTEM_PROMPT, user_prompt))
            clusters = parse_and_validate(answer, dead_letters)
        except Exception:
            log.warning("AI dead-letter triage failed, falling back to rule clusters")
            return cluster_by_rule(dead_letters)
        self._last = (key, clusters)
        return clusters


class UnavailableDeadLetterClusterer:
    """No provider configured - always the rule-based clusterer, never an error. Unlike
    the conflict explainer (which has nothing to show without AI), clustering always has
    a legitimate non-AI answer, so there's no "unavailable" case to report to the UI."""

    def cluster(self, dead_letters: list[DeadLetter]) -> list[DeadLetterCluster]:
        return cluster_by_rule(dead_letters)
