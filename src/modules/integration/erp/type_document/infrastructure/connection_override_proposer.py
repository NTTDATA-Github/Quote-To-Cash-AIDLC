"""`LlmConnectionOverrideProposer` over any `LlmClient` — same split as
`chat_proposer.py`: the prompt/parsing is framework-free
(`domain/connection_override_proposal.py`), only the provider call and its retries live
here. Model choice is Haiku-class — structured extraction, not coding.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.shared.llm.client import retry_with_backoff

from ..domain.connection_override_proposal import (
    available_source_fields,
    build_system_prompt,
    build_user_prompt,
    parse_response,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..application.ports import LlmClient
    from ..domain.connection_override_proposal import ConnectionOverrideReply, OverridableField


class LlmConnectionOverrideProposer:
    def __init__(self, client_factory: Callable[[], LlmClient]) -> None:
        # Built on first use, not here — same shape as LlmConflictExplainer/
        # LlmFieldMappingChatProposer: a misconfigured provider fails the first chat
        # message, not every request this process ever serves.
        self._client_factory = client_factory
        self._client: LlmClient | None = None

    def propose(
        self,
        fields: list[OverridableField],
        connection_name: str,
        message: str,
        history: list[tuple[str, str]],
        open_field_key: str | None,
    ) -> ConnectionOverrideReply:
        if self._client is None:
            self._client = self._client_factory()
        sources = available_source_fields([o.field for o in fields])
        system = build_system_prompt(fields, connection_name, sources)
        user = build_user_prompt(message, history, open_field_key)
        return retry_with_backoff(
            lambda: parse_response(self._client.ask(system, user), fields, sources)
        )
