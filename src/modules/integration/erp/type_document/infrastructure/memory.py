"""In-memory repositories — the memory composition profile, and unit tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..domain.chat_proposal import ChatProposalReply, ProposedFieldChange, available_source_fields

if TYPE_CHECKING:
    from ..domain.models import FieldMapping, InstanceOverride, TypeDocumentVersion


class MemoryTypeDocumentRepository:
    def __init__(self) -> None:
        self._versions: dict[str, list[TypeDocumentVersion]] = {}

    def get_live(self, erp_type: str) -> TypeDocumentVersion | None:
        return next((v for v in self._versions.get(erp_type, []) if v.status == "live"), None)

    def get_draft(self, erp_type: str) -> TypeDocumentVersion | None:
        drafts = [v for v in self._versions.get(erp_type, []) if v.status == "draft"]
        return max(drafts, key=lambda v: v.version) if drafts else None

    def get_version(self, erp_type: str, version: int) -> TypeDocumentVersion | None:
        return next((v for v in self._versions.get(erp_type, []) if v.version == version), None)

    def list_versions(self, erp_type: str) -> list[TypeDocumentVersion]:
        return sorted(self._versions.get(erp_type, []), key=lambda v: v.version)

    def max_version(self, erp_type: str) -> int:
        return max((v.version for v in self._versions.get(erp_type, [])), default=0)

    def add(self, doc: TypeDocumentVersion) -> None:
        self._versions.setdefault(doc.erp_type, []).append(doc)

    def mark_live(self, erp_type: str, version: int, approver: str, approved_at: str) -> None:
        rows = self._versions.get(erp_type, [])
        for index, row in enumerate(rows):
            if row.status == "live":
                rows[index] = row.model_copy(update={"status": "retired"})
            elif row.version == version:
                rows[index] = row.model_copy(
                    update={"status": "live", "approved_at": approved_at, "approved_by": approver}
                )


class MemoryInstanceOverrideRepository:
    def __init__(self) -> None:
        self._overrides: dict[str, InstanceOverride] = {}

    def get(self, erp_instance_id: str) -> InstanceOverride | None:
        return self._overrides.get(erp_instance_id)

    def save(self, override: InstanceOverride) -> None:
        self._overrides[override.erp_instance_id] = override

    def list_for_type(self, erp_type: str) -> list[InstanceOverride]:
        return [o for o in self._overrides.values() if o.erp_type == erp_type]


class StubFieldMappingChatProposer:
    """Deterministic, offline stand-in for the LLM (BE-13) — same reasoning as
    `StubMappingProposer`/`StubSampleRequestSuggester`: it understands only a narrow,
    literal shape ("use <source> for <field>"/"<field> should be <value>"), case
    insensitively, never guessing beyond that. Enough for local dev and tests to see a
    real proposal without a provider key; the real proposer is Bedrock-backed."""

    def propose(
        self,
        fields: list[FieldMapping],
        message: str,
        history: list[tuple[str, str]],
        open_field_id: str | None,
    ) -> ChatProposalReply:
        del history  # no real NLU here to use conversation context with
        text = message.lower()
        field = self._resolve_field(fields, text, open_field_id)
        if field is None:
            return ChatProposalReply(
                change=None, clarification="I can't tell which field you mean — could you name it?"
            )
        sources = available_source_fields(fields)
        for source in sources:
            if source.lower() in text and ("use" in text or "copy" in text or "from" in text):
                new_rule = {"from": source}
                if field.transform == "copy" and field.rule == new_rule:
                    return ChatProposalReply(
                        change=None, clarification=f"'{field.target}' is already mapped that way."
                    )
                return ChatProposalReply(
                    change=ProposedFieldChange(
                        field_id=field.id,
                        target=field.target,
                        old_transform=field.transform,
                        old_rule=field.rule,
                        new_transform="copy",
                        new_rule=new_rule,
                        why=f"'{source}' is named as the source for {field.target!r}.",
                        confidence=90,
                    ),
                    clarification=None,
                )
        return ChatProposalReply(
            change=None,
            clarification=(
                f"I can only propose copying from a known source field or a fixed value yet. "
                f"Known sources: {', '.join(sorted(sources)) or '(none yet)'}."
            ),
        )

    @staticmethod
    def _resolve_field(
        fields: list[FieldMapping], text: str, open_field_id: str | None
    ) -> FieldMapping | None:
        for field in fields:
            if field.target.lower() in text or field.technical_name.lower() in text:
                return field
        return next((f for f in fields if f.id == open_field_id), None)
