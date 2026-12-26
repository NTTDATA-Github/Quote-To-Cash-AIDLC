"""`FieldMappingChatProposer` over any `LlmClient` (Bedrock in the postgres profile) — same
split as `mapping`'s own LLM infra classes (`llm_proposer.py`/`request_suggester.py`): the
prompt/parsing is framework-free (`domain/chat_proposal.py`), only the provider call and
its retries live here. Model choice is Haiku-class — structured extraction, not coding.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.shared.llm.client import retry_with_backoff

from ..domain.chat_proposal import (
    available_source_fields,
    build_system_prompt,
    build_user_prompt,
    parse_response,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..application.ports import LlmClient
    from ..domain.chat_proposal import ChatProposalReply
    from ..domain.models import FieldMapping


class LlmFieldMappingChatProposer:
    def __init__(self, client_factory: Callable[[], LlmClient]) -> None:
        # Built on first use, not here — same shape as LlmConflictExplainer: a provider
        # that's misconfigured (e.g. MAPPING_LLM_PROVIDER=foundry with no FOUNDRY_ENDPOINT)
        # fails the first chat message, not every request this process ever serves.
        self._client_factory = client_factory
        self._client: LlmClient | None = None

    def propose(
        self,
        fields: list[FieldMapping],
        message: str,
        history: list[tuple[str, str]],
        open_field_id: str | None,
    ) -> ChatProposalReply:
        if self._client is None:
            self._client = self._client_factory()
        sources = available_source_fields(fields)
        system = build_system_prompt(fields, sources)
        user = build_user_prompt(message, history, open_field_id)
        return retry_with_backoff(
            lambda: parse_response(self._client.ask(system, user), fields, sources, open_field_id)
        )
