"""The ERP type document (BE-08): one JSON document per `erp_type` covering Field Mapping,
Status Rules and Error Handling together — the thing `ui/src/data/mapping/types.ts`,
`typeDocument/types.ts` and `types.ts`'s `StatusRule`/`ErrorRule` sections actually edit.

Deliberately its own schema, not a serialized `config_engine.domain.models.Profile`: a
`Profile` describes how to *call* an ERP (HTTP steps, auth, request/response shape); this
document describes how to *translate* canonical fields into/out of one, for an operator to
read and approve. `rule` on a `FieldMapping` is a `config_engine.domain.mapping` rule dict
(`from`/`const`/`template`/`each`/`cases`/...) so the same `build()`/`Scope` evaluate it for
a live test.

BE-17 wires both halves into live delivery, from `TypeDocumentService`'s live-only
accessors (`get_live_fields`/`get_live_status_rules` — never the draft-aware
`get_merged_fields`/`get_merged_status_rules` the editor/preview use): a live Field Mapping
row's `rule` patches the matching `<operation>.body.<path>`/`<operation>.args.<path>`
position in a `Profile` fetched via `infrastructure.document_backed_profiles.
DocumentBackedProfileRepository` (a `ProfileRepository` `ConfigEngineAdapter.submit` reads
instead of the static builtin one directly); a live Status Rules row is evaluated via
`TypeDocumentService.resolve_canonical_status`, which falls back to the hardcoded
`status_mapping.STATUS_MAPPERS` registry when no document has been authored yet. Nothing
regenerates a `Profile`'s steps, resolutions or extracts from a document — only the one
declared request position per field mapping is patched, so the static profile still
supplies everything a document doesn't (BE-17's own report has the detail, including the
gaps it left for later: error-settings wiring, and — fixed by BE-26, see `InstanceOverride`
below — instance-override drafts clobbering a live override).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Direction = Literal["send", "read"]
Transform = Literal[
    "copy", "lookup", "translate", "calculate", "condition", "fixed", "rules", "format", "unset"
]
MissingChoice = Literal["leave_empty", "hold", "use_connection_setting"]
RuleOutcome = Literal["CONFIRMED", "CLOSED", "CANCELLED", "NO_CHANGE"]
ErrorAction = Literal[
    "refresh_token_retry_once",
    "stop_alert",
    "needs_decision",
    "retry_backoff",
    "verify_then_decide",
]
DocStatus = Literal["draft", "live", "retired"]


class _Doc(BaseModel):
    """Unknown keys are an error — same reasoning as `config_engine.domain.models._Strict`:
    a typo in an operator-edited document should fail the `syntax`/`schema` check, not be
    silently ignored."""

    model_config = ConfigDict(extra="forbid")


class MissingPolicy(_Doc):
    situation: str
    choice: MissingChoice
    setting_key: str | None = None  # required, and only meaningful, for use_connection_setting

    @model_validator(mode="after")
    def _setting_key_matches_choice(self) -> MissingPolicy:
        if self.choice == "use_connection_setting" and not self.setting_key:
            raise ValueError("'use_connection_setting' needs a setting_key")
        if self.choice != "use_connection_setting" and self.setting_key:
            raise ValueError("setting_key only applies to 'use_connection_setting'")
        return self


class SavedExample(_Doc):
    id: str
    label: str
    inputs: dict[str, Any] = Field(default_factory=dict)
    expected: str


class FieldMapping(_Doc):
    id: str
    direction: Direction = "send"
    target: str
    technical_name: str
    transform: Transform
    rule: dict[str, Any] = Field(default_factory=dict)
    missing: MissingPolicy | None = None
    examples: list[SavedExample] = Field(default_factory=list)


class StatusRuleSpec(_Doc):
    id: str
    name: str
    when: dict[str, list[str]] = Field(min_length=1)
    then: RuleOutcome
    why: str = ""


class ErrorMatch(_Doc):
    statuses: list[int | Literal["TIMEOUT"]] = Field(default_factory=list)
    message_contains: str | None = None
    header_name: str | None = None
    header_value: str | None = None
    after_sending: bool = False
    otherwise: bool = False


class ErrorRuleSpec(_Doc):
    id: str
    match: ErrorMatch
    action: ErrorAction
    reseller_message: str | None = None
    silent_note: str | None = None
    built_in: bool = False


class RetryPolicySpec(_Doc):
    schedule_minutes: list[int] = Field(default_factory=list)
    then_every_minutes: int = 60
    give_up_after_hours: int = 24
    message_path: str = ""


class TypeDocumentContent(_Doc):
    """One section per tab (`DocumentView.tabMap`); `fields`/`status_rules` may be
    overridden per erp_instance (`InstanceOverrideContent`), `error_rules`/`retry` may not —
    see the BE-08 report for why."""

    fields: list[FieldMapping] = Field(default_factory=list)
    status_rules: list[StatusRuleSpec] = Field(default_factory=list)
    error_rules: list[ErrorRuleSpec] = Field(default_factory=list)
    retry: RetryPolicySpec = Field(default_factory=RetryPolicySpec)


class TypeDocumentVersion(_Doc):
    erp_type: str
    version: int
    status: DocStatus
    content: TypeDocumentContent
    created_at: str
    created_by: str
    approved_at: str | None = None
    approved_by: str | None = None


class InstanceOverrideContent(_Doc):
    """Keyed by the type-level id each override replaces (`FieldMapping.id` /
    `StatusRuleSpec.id`); a fresh key with no matching type-level id is a connection-only
    addition. A `null` value means "remove the type-level one for this connection"."""

    field_overrides: dict[str, FieldMapping | None] = Field(default_factory=dict)
    status_rule_overrides: dict[str, StatusRuleSpec | None] = Field(default_factory=dict)


class InstanceOverride(_Doc):
    """One version of a connection's own override, same draft/live/retired lifecycle as
    `TypeDocumentVersion` (BE-26) — `(erp_instance_id, version)` identifies a row, never
    `erp_instance_id` alone, so saving a new draft can never overwrite the row real
    delivery (`TypeDocumentService._live_override`) is still reading."""

    erp_instance_id: str
    erp_type: str
    version: int
    status: DocStatus
    content: InstanceOverrideContent
    updated_at: str
    updated_by: str
    approved_at: str | None = None
    approved_by: str | None = None
