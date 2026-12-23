from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from src.shared.llm.client import LlmClient as LlmClient  # re-exported for this module's own code

if TYPE_CHECKING:
    from ..domain.chat_proposal import ChatProposalReply
    from ..domain.connection_override_proposal import ConnectionOverrideReply, OverridableField
    from ..domain.models import FieldMapping, InstanceOverride, TypeDocumentVersion


class TypeDocumentRepository(Protocol):
    def get_live(self, erp_type: str) -> TypeDocumentVersion | None: ...
    def get_draft(self, erp_type: str) -> TypeDocumentVersion | None: ...
    def get_version(self, erp_type: str, version: int) -> TypeDocumentVersion | None: ...
    def list_versions(self, erp_type: str) -> list[TypeDocumentVersion]: ...
    def max_version(self, erp_type: str) -> int: ...
    def add(self, doc: TypeDocumentVersion) -> None: ...
    def mark_live(self, erp_type: str, version: int, approver: str, approved_at: str) -> None:
        """Flips `version` to live and any previously-live row for this erp_type to
        retired, atomically."""
        ...


class InstanceOverrideRepository(Protocol):
    def get(self, erp_instance_id: str) -> InstanceOverride | None: ...
    def save(self, override: InstanceOverride) -> None: ...
    def list_for_type(self, erp_type: str) -> list[InstanceOverride]: ...


class FieldMappingChatProposer(Protocol):
    def propose(
        self,
        fields: list[FieldMapping],
        message: str,
        history: list[tuple[str, str]],
        open_field_id: str | None,
    ) -> ChatProposalReply:
        """Call the LLM and return a structured change to review, or a clarifying
        question (see `domain/chat_proposal.py`). Raises on an unrecoverable
        provider/parse error after its own retries."""
        ...


class ConnectionOverrideProposer(Protocol):
    def propose(
        self,
        fields: list[OverridableField],
        connection_name: str,
        message: str,
        history: list[tuple[str, str]],
        open_field_key: str | None,
    ) -> ConnectionOverrideReply:
        """Call the LLM and return a structured connection-scoped field override to
        review, or a clarifying question (see `domain/connection_override_proposal.py`).
        Raises on an unrecoverable provider/parse error after its own retries."""
        ...
