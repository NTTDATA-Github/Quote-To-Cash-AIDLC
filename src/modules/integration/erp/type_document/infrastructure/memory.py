"""In-memory repositories — the memory composition profile, and unit tests."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ..domain.chat_proposal import ChatProposalReply, ProposedFieldChange, available_source_fields
from ..domain.connection_override_proposal import ConnectionOverrideReply, ProposedFieldOverride

if TYPE_CHECKING:
    from ..domain.connection_override_proposal import OverridableField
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
        self._versions: dict[str, list[InstanceOverride]] = {}

    def get_live(self, erp_instance_id: str) -> InstanceOverride | None:
        return next(
            (v for v in self._versions.get(erp_instance_id, []) if v.status == "live"), None
        )

    def get_draft(self, erp_instance_id: str) -> InstanceOverride | None:
        drafts = [v for v in self._versions.get(erp_instance_id, []) if v.status == "draft"]
        return max(drafts, key=lambda v: v.version) if drafts else None

    def get_version(self, erp_instance_id: str, version: int) -> InstanceOverride | None:
        return next(
            (v for v in self._versions.get(erp_instance_id, []) if v.version == version), None
        )

    def list_versions(self, erp_instance_id: str) -> list[InstanceOverride]:
        return sorted(self._versions.get(erp_instance_id, []), key=lambda v: v.version)

    def max_version(self, erp_instance_id: str) -> int:
        return max((v.version for v in self._versions.get(erp_instance_id, [])), default=0)

    def add(self, override: InstanceOverride) -> None:
        self._versions.setdefault(override.erp_instance_id, []).append(override)

    def mark_live(
        self, erp_instance_id: str, version: int, approver: str, approved_at: str
    ) -> None:
        rows = self._versions.get(erp_instance_id, [])
        for index, row in enumerate(rows):
            if row.status == "live":
                rows[index] = row.model_copy(update={"status": "retired"})
            elif row.version == version:
                rows[index] = row.model_copy(
                    update={"status": "live", "approved_at": approved_at, "approved_by": approver}
                )

    def list_for_type(self, erp_type: str) -> list[InstanceOverride]:
        return [
            v for versions in self._versions.values() for v in versions if v.erp_type == erp_type
        ]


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


_VALUE_CUE = re.compile(r"(?:\bto|\bas|\bsend|=)\s+([A-Za-z0-9_.-]+)\s*\.?$", re.I)


class StubConnectionOverrideProposer:
    """Deterministic, offline stand-in for the LLM (BE-02) — same reasoning as
    `StubFieldMappingChatProposer`: a narrow, literal match ("use <source> for <field>", or
    a value cued by "to"/"as"/"send"/"="), case/spacing insensitive, scoped to fields
    already mapped for this connection. Enough for local dev to see a real proposal without
    a provider key; the real proposer is Bedrock/Foundry-backed."""

    def propose(
        self,
        fields: list[OverridableField],
        connection_name: str,
        message: str,
        history: list[tuple[str, str]],
        open_field_key: str | None,
    ) -> ConnectionOverrideReply:
        del connection_name, history  # no real NLU here to use them with
        text = message.lower()
        overridable = self._resolve_field(fields, text, open_field_key)
        if overridable is None:
            return ConnectionOverrideReply(
                change=None,
                clarification=(
                    "I don't see that field mapped for this connection yet — could you "
                    "name one that's already mapped?"
                ),
            )
        field = overridable.field
        sources = available_source_fields([o.field for o in fields])
        for source in sources:
            if source.lower() in text and ("use" in text or "copy" in text or "from" in text):
                return self._change(
                    overridable,
                    "copy",
                    {"from": source},
                    f"'{source}' is named as the source for {field.target!r}.",
                )
        cue = _VALUE_CUE.search(message.strip())
        if cue is None:
            return ConnectionOverrideReply(
                change=None,
                clarification=f"What value should {field.target!r} use for this connection?",
            )
        return self._change(
            overridable,
            "fixed",
            {"const": cue.group(1)},
            f"'{cue.group(1)}' is named as the value for {field.target!r} on this connection.",
        )

    @staticmethod
    def _change(
        overridable: OverridableField, transform: str, new_rule: dict, why: str
    ) -> ConnectionOverrideReply:
        field = overridable.field
        if field.transform == transform and field.rule == new_rule:
            return ConnectionOverrideReply(
                change=None,
                clarification=f"'{field.target}' is already mapped that way for this connection.",
            )
        return ConnectionOverrideReply(
            change=ProposedFieldOverride(
                field_key=overridable.key,
                target=field.target,
                old_transform=field.transform,
                old_rule=field.rule,
                new_transform=transform,
                new_rule=new_rule,
                why=why,
                confidence=90,
            ),
            clarification=None,
        )

    @staticmethod
    def _resolve_field(
        fields: list[OverridableField], text: str, open_field_key: str | None
    ) -> OverridableField | None:
        for o in fields:
            normalized_target = re.sub(r"[^a-z0-9]", "", o.field.target.lower())
            normalized_text = re.sub(r"[^a-z0-9]", "", text)
            if (normalized_target and normalized_target in normalized_text) or (
                o.field.technical_name.lower() in text
            ):
                return o
        return next((o for o in fields if o.key == open_field_key), None)
