"""AI clustering over any `LlmClient`, or the deterministic rule clusterer when no
provider is configured. Never raises and never returns nothing - on any failure (no
client, a provider error even after retry, a reply that doesn't validate), falls back to
`cluster_by_rule` for the whole batch. Cached by a hash of the exact batch asked about, so
reopening the same page with nothing changed doesn't call the model again.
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
        self._cache: dict[str, list[DeadLetterCluster]] = {}

    def cluster(self, dead_letters: list[DeadLetter]) -> list[DeadLetterCluster]:
        if not dead_letters:
            return []
        key = _batch_key(dead_letters)
        if key not in self._cache:
            self._cache[key] = self._cluster_fresh(dead_letters)
        return self._cache[key]

    def _cluster_fresh(self, dead_letters: list[DeadLetter]) -> list[DeadLetterCluster]:
        try:
            if self._client is None:
                self._client = self._client_factory()
            client = self._client
            user_prompt = build_user_prompt(dead_letters)
            answer = retry_with_backoff(lambda: client.ask(SYSTEM_PROMPT, user_prompt))
            return parse_and_validate(answer, dead_letters)
        except Exception:
            log.warning("AI dead-letter triage failed, falling back to rule clusters")
            return cluster_by_rule(dead_letters)


class UnavailableDeadLetterClusterer:
    """No provider configured - always the rule-based clusterer, never an error. Unlike
    the conflict explainer (which has nothing to show without AI), clustering always has
    a legitimate non-AI answer, so there's no "unavailable" case to report to the UI."""

    def cluster(self, dead_letters: list[DeadLetter]) -> list[DeadLetterCluster]:
        return cluster_by_rule(dead_letters)
