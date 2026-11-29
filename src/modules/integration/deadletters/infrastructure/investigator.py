"""AI exception investigator over any `LlmClient`. Unlike LlmDeadLetterClusterer,
nothing downstream parses this answer into ids or verdicts, so there's no validation
layer and no cache - an operator clicks "Investigate" deliberately and infrequently; a
stale cached answer would be worse than a short fresh wait.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from src.shared.llm.client import retry_with_backoff

from ..domain.investigation import SYSTEM_PROMPT, build_user_prompt
from ..domain.models import Investigation

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.shared.llm.client import LlmClient

    from ..domain.models import ClusterVerdict, DeadLetter, HealthPoint

log = logging.getLogger("deadletters")


class LlmExceptionInvestigator:
    def __init__(self, client_factory: Callable[[], LlmClient]) -> None:
        self._client_factory = client_factory
        self._client: LlmClient | None = None

    def investigate(
        self,
        *,
        label: str,
        verdict: ClusterVerdict,
        members: list[DeadLetter],
        health: list[HealthPoint],
    ) -> Investigation:
        try:
            if self._client is None:
                self._client = self._client_factory()
            client = self._client
            user_prompt = build_user_prompt(
                label=label, verdict=verdict, members=members, health=health
            )
            text = retry_with_backoff(lambda: client.ask(SYSTEM_PROMPT, user_prompt))
        except Exception:
            log.warning("AI exception investigation failed")
            return Investigation(available=False, explanation="")
        return Investigation(available=True, explanation=text.strip())


class UnavailableExceptionInvestigator:
    """No provider configured. Unlike clustering, there's no non-AI answer to an
    "explain this" request, so this is a real "unavailable" case the UI shows, the same
    way conflictExplanation does."""

    def investigate(
        self,
        *,
        label: str,
        verdict: ClusterVerdict,
        members: list[DeadLetter],
        health: list[HealthPoint],
    ) -> Investigation:
        return Investigation(available=False, explanation="")
