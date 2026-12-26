"""`TypeDocumentService` — the one place that reads/writes the ERP type document and its
per-instance overrides, computes diffs/checks, and merges connection overrides onto the
type-level content. GraphQL resolvers call this; they hold no persistence or merge logic
of their own.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from src.modules.integration.erp.config_engine.domain.models import StatusRule
from src.modules.integration.erp.config_engine.domain.status import evaluate
from src.modules.integration.erp.domain.status_mapping import map_native_status
from src.modules.reference.erp_instances.domain.models import normalize_erp_type

from ..domain.checks import DocumentCheck, compute_checks
from ..domain.diff import changed_line_numbers
from ..domain.errors import (
    InstanceOverrideNotFound,
    InvalidDocument,
    StaleOverride,
    StaleVersion,
    TypeDocumentNotFound,
)
from ..domain.evaluate import ExampleRun, FieldTestResult, StatusTrial, run_example, run_field_rule
from ..domain.evaluate import run_status_trial as _run_status_trial
from ..domain.models import (
    ErrorRuleSpec,
    FieldMapping,
    InstanceOverride,
    InstanceOverrideContent,
    RetryPolicySpec,
    StatusRuleSpec,
    TypeDocumentContent,
    TypeDocumentVersion,
)

if TYPE_CHECKING:
    from src.shared.canonical_status import CanonicalStatus

    from .ports import InstanceOverrideRepository, TypeDocumentRepository

_EMPTY_CONTENT_TEXT = TypeDocumentContent().model_dump_json(indent=2, by_alias=True)


@dataclass(frozen=True)
class DocumentView:
    erp_type: str
    version: int
    status: str
    text: str
    changed_lines: list[int]
    changes: list[str]
    checks: list[DocumentCheck]
    merged_connection_id: str | None
    merged_text: str | None
    merged_changed_lines: list[int]


@dataclass(frozen=True)
class SaveResult:
    saved: bool
    checks: list[DocumentCheck]
    view: DocumentView


@dataclass(frozen=True)
class MergedFieldMapping:
    field: FieldMapping
    connection_id: str | None  # set when this row IS a connection's own override
    replaces: str | None  # the type-level id it overrides, when connection_id is set


class TypeDocumentService:
    def __init__(
        self,
        documents: TypeDocumentRepository,
        overrides: InstanceOverrideRepository,
        *,
        secret_ref_lookup: object = None,
    ) -> None:
        self._documents = documents
        self._overrides = overrides
        # erp_type -> {erp_instance_id: secret_ref}; injected so the `secrets` check doesn't
        # need its own dependency on the erp_instances module. Optional: an empty lookup
        # just passes every instance (no erp_instances wired, e.g. in a unit test).
        self._secret_ref_lookup = secret_ref_lookup

    # ---------- reading ----------

    def _effective_for_edit(self, erp_type: str) -> TypeDocumentVersion | None:
        return self._documents.get_draft(erp_type) or self._documents.get_live(erp_type)

    def _effective_override(self, erp_instance_id: str) -> InstanceOverride | None:
        """The override the editor/preview should show for this connection (BE-26): its
        own in-progress draft if one exists, else its live version — same draft-or-live
        precedence `_effective_for_edit` uses for the type-level document. Never used by
        real delivery; see `_live_override` for that."""
        return self._overrides.get_draft(erp_instance_id) or self._overrides.get_live(
            erp_instance_id
        )

    def get_document_view(self, erp_type: str, connection_id: str | None = None) -> DocumentView:
        erp_type = normalize_erp_type(erp_type)
        current = self._effective_for_edit(erp_type)
        if current is None:
            return self._empty_view(erp_type, connection_id)
        text = current.content.model_dump_json(indent=2, by_alias=True)
        versions = self._documents.list_versions(erp_type)
        previous = next((v for v in versions if v.version == current.version - 1), None)
        prev_text = previous.content.model_dump_json(indent=2, by_alias=True) if previous else ""
        changed = changed_line_numbers(prev_text, text)
        changes = _summarize_changes(previous.content if previous else None, current.content)
        checks = self._compute_checks(erp_type, current.content, None, None, current.status)

        merged_text: str | None = None
        merged_changed: list[int] = []
        if connection_id is not None:
            live = self._documents.get_live(erp_type)
            if live is not None:
                merged = self._merge(live.content, connection_id)
                merged_text = merged.model_dump_json(indent=2, by_alias=True)
                live_text = live.content.model_dump_json(indent=2, by_alias=True)
                merged_changed = changed_line_numbers(live_text, merged_text)

        return DocumentView(
            erp_type=erp_type,
            version=current.version,
            status=current.status,
            text=text,
            changed_lines=changed,
            changes=changes,
            checks=checks,
            merged_connection_id=connection_id,
            merged_text=merged_text,
            merged_changed_lines=merged_changed,
        )

    def _empty_view(self, erp_type: str, connection_id: str | None) -> DocumentView:
        checks = self._compute_checks(erp_type, TypeDocumentContent(), None, None, "draft")
        return DocumentView(
            erp_type=erp_type,
            version=0,
            status="draft",
            text=_EMPTY_CONTENT_TEXT,
            changed_lines=[],
            changes=[],
            checks=checks,
            merged_connection_id=connection_id,
            merged_text=None,
            merged_changed_lines=[],
        )

    def get_merged_fields(
        self, erp_type: str, connection_id: str | None
    ) -> list[MergedFieldMapping]:
        erp_type = normalize_erp_type(erp_type)
        current = self._effective_for_edit(erp_type)
        content = current.content if current else TypeDocumentContent()
        override = self._effective_override(connection_id) if connection_id else None
        rows: list[MergedFieldMapping] = []
        replaced_ids: set[str] = set()
        overrides_by_replaces = override.content.field_overrides if override else {}
        for field in content.fields:
            if field.id in overrides_by_replaces:
                replaced_ids.add(field.id)
                new_field = overrides_by_replaces[field.id]
                if new_field is not None:
                    rows.append(MergedFieldMapping(new_field, connection_id, field.id))
                # a None override means "removed for this connection" — field is dropped
            else:
                rows.append(MergedFieldMapping(field, None, None))
        for override_id, new_field in overrides_by_replaces.items():
            if override_id not in replaced_ids and new_field is not None:
                rows.append(MergedFieldMapping(new_field, connection_id, None))
        return rows

    def get_merged_status_rules(
        self, erp_type: str, connection_id: str | None
    ) -> list[StatusRuleSpec]:
        erp_type = normalize_erp_type(erp_type)
        current = self._effective_for_edit(erp_type)
        content = current.content if current else TypeDocumentContent()
        override = self._effective_override(connection_id) if connection_id else None
        rule_overrides = override.content.status_rule_overrides if override else {}
        rows: list[StatusRuleSpec] = []
        replaced_ids: set[str] = set()
        # the connection's own rules are checked first (evaluation order — first match wins)
        for new_rule in rule_overrides.values():
            if new_rule is not None:
                rows.append(new_rule)
        for rule in content.status_rules:
            if rule.id in rule_overrides:
                replaced_ids.add(rule.id)
                continue  # dropped (None) or already emitted above (override)
            rows.append(rule)
        return rows

    # ---------- live delivery (BE-17) ----------
    #
    # `get_merged_fields`/`get_merged_status_rules` above read `_effective_for_edit`
    # (draft-or-live) and apply an override regardless of its own status — exactly right
    # for the editor and `runFieldMappingTest`/`runStatusTrial`'s preview, which must show
    # the thing being edited. Real delivery must never do that: an unapproved draft (type
    # or override) would change what a real order sends/how its status resolves before
    # anyone approved it. These two accessors are live-only, both levels, for that reason —
    # callers that build a request or resolve a status use these, never the pair above.

    def get_live_fields(self, erp_type: str, connection_id: str | None) -> list[FieldMapping]:
        """The live, `direction == "send"` field mappings a real request should use. A
        field a live connection override removes (a `None` override row) becomes an
        explicit `unset` rule here rather than just disappearing — so the static profile's
        pre-document default for that same wire path doesn't quietly reappear once a
        document governs it, matching what the removal looks like in the editor."""
        erp_type = normalize_erp_type(erp_type)
        content = self._live_content(erp_type)
        override = self._live_override(erp_type, connection_id)
        field_overrides = override.content.field_overrides if override else {}
        replaced_ids: set[str] = set()
        rows: list[FieldMapping] = []
        for field in content.fields:
            if field.id in field_overrides:
                replaced_ids.add(field.id)
                replacement = field_overrides[field.id]
                rows.append(
                    replacement
                    if replacement is not None
                    else field.model_copy(update={"rule": {"unset": True}})
                )
            else:
                rows.append(field)
        for override_id, replacement in field_overrides.items():
            if override_id not in replaced_ids and replacement is not None:
                rows.append(replacement)
        return [row for row in rows if row.direction == "send"]

    def get_live_status_rules(
        self, erp_type: str, connection_id: str | None
    ) -> list[StatusRuleSpec]:
        """The live status rules a real status resolution should evaluate — same live-only
        rule as `get_live_fields` above."""
        erp_type = normalize_erp_type(erp_type)
        content = self._live_content(erp_type)
        override = self._live_override(erp_type, connection_id)
        rule_overrides = override.content.status_rule_overrides if override else {}
        rows: list[StatusRuleSpec] = []
        for new_rule in rule_overrides.values():
            if new_rule is not None:
                rows.append(new_rule)
        for rule in content.status_rules:
            if rule.id not in rule_overrides:
                rows.append(rule)
        return rows

    def resolve_canonical_status(
        self, erp_type: str, connection_id: str | None, native_fields: dict[str, str]
    ) -> CanonicalStatus | None:
        """The live path's status resolver: the live Status Rules document is authoritative,
        with no fall-through to the hardcoded registry, once it has at least one rule (same
        `evaluate()` `run_status_trial` already uses — `NO_CHANGE` suppresses a transition
        here exactly as it does there). With no live rule at all — nothing has been
        authored for this erp_type yet — this falls back to `STATUS_MAPPERS`, unchanged,
        so every connection with no document keeps working exactly as before BE-17."""
        erp_type = normalize_erp_type(erp_type)
        rules = self.get_live_status_rules(erp_type, connection_id)
        if not rules:
            return map_native_status(erp_type, native_fields)
        engine_rules = [StatusRule(when=rule.when, then=rule.then) for rule in rules]
        return evaluate(engine_rules, native_fields)

    def _live_content(self, erp_type: str) -> TypeDocumentContent:
        live = self._documents.get_live(erp_type)
        return live.content if live is not None else TypeDocumentContent()

    def _live_override(self, erp_type: str, connection_id: str | None) -> InstanceOverride | None:
        if connection_id is None:
            return None
        # `get_live` (BE-26) only ever returns the one version actually marked live — a
        # pending draft override must never reach delivery (BE-17), and now that drafts
        # and live versions are separate rows, saving a new draft can't take this away:
        # the live version keeps applying, unaffected, until the draft is itself approved.
        return self._overrides.get_live(connection_id)

    def get_error_settings(self, erp_type: str) -> tuple[list, object]:
        erp_type = normalize_erp_type(erp_type)
        current = self._effective_for_edit(erp_type)
        content = current.content if current else TypeDocumentContent()
        return content.error_rules, content.retry

    def get_live_error_rules(self, erp_type: str) -> list[ErrorRuleSpec]:
        """BE-27: the live error-action rules real delivery should classify an ERP error
        against — same live-only rule as `get_live_fields`/`get_live_status_rules` above.
        Not instance-overridable (error_rules are type-level only, per BE-08), so unlike
        those two this takes no `connection_id`."""
        return self._live_content(normalize_erp_type(erp_type)).error_rules

    def get_live_retry_policy(self, erp_type: str) -> RetryPolicySpec | None:
        """BE-28: the live retry/backoff schedule real delivery should apply — same
        live-only, type-level-only rule as `get_live_error_rules` above. `None` when
        nothing's been approved for this `erp_type`, OR the approved document's schedule is
        empty (an operator who never touched Error Handling still gets a default, empty
        `RetryPolicySpec` — nothing to compute a delay from) — delivery then falls back to
        the queue's own fixed redrive, unchanged, same as BE-27's own "no live rule" case."""
        retry = self._live_content(normalize_erp_type(erp_type)).retry
        return retry if retry.schedule_minutes else None

    def _merge(self, live_content: TypeDocumentContent, connection_id: str) -> TypeDocumentContent:
        override = self._effective_override(connection_id)
        if override is None:
            return live_content
        field_overrides = override.content.field_overrides
        fields = []
        for field in live_content.fields:
            if field.id in field_overrides:
                replacement = field_overrides[field.id]
                if replacement is not None:
                    fields.append(replacement)
            else:
                fields.append(field)
        for override_id, replacement in field_overrides.items():
            if replacement is not None and override_id not in {f.id for f in live_content.fields}:
                fields.append(replacement)
        rule_overrides = override.content.status_rule_overrides
        rules = [r for r in rule_overrides.values() if r is not None]
        for rule in live_content.status_rules:
            if rule.id not in rule_overrides:
                rules.append(rule)
        return TypeDocumentContent(
            fields=fields,
            status_rules=rules,
            error_rules=live_content.error_rules,
            retry=live_content.retry,
        )

    # ---------- writing ----------

    def save_draft(
        self, erp_type: str, content_text: str, base_version: int, author: str
    ) -> SaveResult:
        erp_type = normalize_erp_type(erp_type)
        max_version = self._documents.max_version(erp_type)
        if base_version != max_version:
            raise StaleVersion(expected=max_version, got=base_version)
        content, json_error, schema_error = self._parse(content_text)
        now = datetime.now(UTC).isoformat()
        new_version = TypeDocumentVersion(
            erp_type=erp_type,
            version=max_version + 1,
            status="draft",
            content=content or TypeDocumentContent(),
            created_at=now,
            created_by=author,
        )
        checks = self._compute_checks(erp_type, content, json_error, schema_error, "draft")
        saved = json_error is None and schema_error is None
        if saved:
            self._documents.add(new_version)
        view = (
            self.get_document_view(erp_type)
            if saved
            else self._failed_view(erp_type, max_version, content_text, checks)
        )
        return SaveResult(saved=saved, checks=checks, view=view)

    def _failed_view(
        self, erp_type: str, version: int, text: str, checks: list[DocumentCheck]
    ) -> DocumentView:
        return DocumentView(
            erp_type=erp_type,
            version=version,
            status="draft",
            text=text,
            changed_lines=[],
            changes=[],
            checks=checks,
            merged_connection_id=None,
            merged_text=None,
            merged_changed_lines=[],
        )

    def apply_field_change(
        self,
        erp_type: str,
        field_id: str,
        new_transform: str,
        new_rule: dict[str, Any],
        base_version: int,
        author: str,
    ) -> SaveResult:
        """Applies one field's chat-proposed transform/rule (BE-13) on top of the current
        draft-or-live content and saves it through `save_draft` — the exact same
        versioning/stale-check/checks path a hand-edited save goes through, so an accepted
        proposal behaves identically to a manual edit."""
        erp_type = normalize_erp_type(erp_type)
        current = self._effective_for_edit(erp_type)
        content = current.content if current else TypeDocumentContent()
        if not any(f.id == field_id for f in content.fields):
            raise TypeDocumentNotFound(f"field {field_id}")
        updated_fields = [
            f.model_copy(update={"transform": new_transform, "rule": new_rule})
            if f.id == field_id
            else f
            for f in content.fields
        ]
        new_content = content.model_copy(update={"fields": updated_fields})
        text = new_content.model_dump_json(indent=2, by_alias=True)
        return self.save_draft(erp_type, text, base_version, author)

    def approve_version(self, erp_type: str, version: int, approver: str) -> DocumentView:
        erp_type = normalize_erp_type(erp_type)
        doc = self._documents.get_version(erp_type, version)
        if doc is None:
            raise TypeDocumentNotFound(f"{erp_type} v{version}")
        self._documents.mark_live(erp_type, version, approver, datetime.now(UTC).isoformat())
        return self.get_document_view(erp_type)

    def save_instance_override_draft(
        self, erp_instance_id: str, erp_type: str, content_text: str, author: str
    ) -> InstanceOverride:
        """Always writes a brand-new version (BE-26) — never a row this connection's
        currently-live override (if any) also occupies, so that live version keeps
        applying to real orders, unaffected, for as long as this draft stays unapproved."""
        erp_type = normalize_erp_type(erp_type)
        try:
            content = InstanceOverrideContent.model_validate_json(content_text)
        except (ValueError, ValidationError) as exc:
            raise InvalidDocument(str(exc)) from exc
        now = datetime.now(UTC).isoformat()
        new_version = self._overrides.max_version(erp_instance_id) + 1
        override = InstanceOverride(
            erp_instance_id=erp_instance_id,
            erp_type=erp_type,
            version=new_version,
            status="draft",
            content=content,
            updated_at=now,
            updated_by=author,
        )
        self._overrides.add(override)
        return override

    def approve_instance_override(
        self, erp_instance_id: str, version: int, approver: str
    ) -> InstanceOverride:
        """Promotes one draft version to live (BE-26, mirrors `approve_version` above) —
        any previously-live version for this instance is retired in the same atomic
        `mark_live` call, never deleted."""
        override = self._overrides.get_version(erp_instance_id, version)
        if override is None:
            raise InstanceOverrideNotFound(f"{erp_instance_id} v{version}")
        now = datetime.now(UTC).isoformat()
        self._overrides.mark_live(erp_instance_id, version, approver, now)
        live = self._overrides.get_live(erp_instance_id)
        assert live is not None  # mark_live just promoted this exact version
        return live

    def get_instance_override(self, erp_instance_id: str) -> InstanceOverride | None:
        """The override to show in the editor/"own changes" read projection: this
        connection's in-progress draft if it has one, else its live version (BE-26) —
        never used to decide what real delivery sends, see `_live_override` for that."""
        return self._effective_override(erp_instance_id)

    def current_version(self, erp_type: str) -> int:
        """The document version a chat proposal is made against — capture this at propose
        time and carry it through to the accept step (`applyFieldMappingChatChange`)
        instead of re-reading it there, or the stale-version guard compares the document
        to itself and never rejects anything."""
        return self._documents.max_version(normalize_erp_type(erp_type))

    def apply_instance_field_override(
        self,
        erp_instance_id: str,
        erp_type: str,
        field_key: str,
        new_transform: str,
        new_rule: dict[str, Any],
        base_token: str | None,
        author: str,
    ) -> InstanceOverride:
        """Merges one chat-proposed field override (BE-02) into this connection's existing
        override draft — unlike `save_instance_override_draft`, which replaces the whole
        document, this touches only `field_key` and keeps every other override exactly as
        it was. `base_token` must be the current (draft-or-live) override's `updated_at`
        (`None` when there is none yet) — a stale value means someone else saved first
        since the proposal was made. Like `save_instance_override_draft`, this always
        writes a fresh version (BE-26): if the current override is `live`, that stays in
        effect for real orders (BE-17) until this new draft is itself approved."""
        erp_type = normalize_erp_type(erp_type)
        current = self._effective_override(erp_instance_id)
        current_token = current.updated_at if current is not None else None
        if base_token != current_token:
            raise StaleOverride(expected=current_token, got=base_token)
        row = next(
            (
                r
                for r in self.get_merged_fields(erp_type, erp_instance_id)
                if (r.replaces or r.field.id) == field_key
            ),
            None,
        )
        if row is None:
            raise TypeDocumentNotFound(f"field {field_key}")
        new_field = row.field.model_copy(update={"transform": new_transform, "rule": new_rule})
        content = current.content if current is not None else InstanceOverrideContent()
        field_overrides = {**content.field_overrides, field_key: new_field}
        new_content = content.model_copy(update={"field_overrides": field_overrides})
        new_version = self._overrides.max_version(erp_instance_id) + 1
        updated = InstanceOverride(
            erp_instance_id=erp_instance_id,
            erp_type=erp_type,
            version=new_version,
            status="draft",
            content=new_content,
            updated_at=datetime.now(UTC).isoformat(),
            updated_by=author,
        )
        self._overrides.add(updated)
        return updated

    def preview_override_examples(
        self,
        erp_type: str,
        erp_instance_id: str,
        field_key: str,
        new_transform: str,
        new_rule: dict[str, Any],
    ) -> list[ExampleRun]:
        """Replays `field_key`'s own saved examples against a not-yet-applied override, for
        a real "N of M saved examples still pass" check on the proposal — never the hardcoded
        `"14 of 14 examples pass"` the old fixture asserted regardless of the change."""
        row = next(
            (
                r
                for r in self.get_merged_fields(erp_type, erp_instance_id)
                if (r.replaces or r.field.id) == field_key
            ),
            None,
        )
        if row is None:
            return []
        candidate = row.field.model_copy(update={"transform": new_transform, "rule": new_rule})
        return [run_example(candidate, example) for example in candidate.examples]

    # ---------- live test / trial ----------

    def run_live_test(
        self, erp_type: str, connection_id: str | None, field_id: str, inputs: dict
    ) -> FieldTestResult:
        field = self._find_field(erp_type, connection_id, field_id)
        return run_field_rule(field, inputs)

    def run_saved_example(
        self, erp_type: str, connection_id: str | None, field_id: str, example_id: str
    ) -> ExampleRun:
        field = self._find_field(erp_type, connection_id, field_id)
        example = next((e for e in field.examples if e.id == example_id), None)
        if example is None:
            raise TypeDocumentNotFound(f"example {example_id} on field {field_id}")
        return run_example(field, example)

    def run_status_trial(
        self, erp_type: str, connection_id: str | None, sample: dict[str, str]
    ) -> StatusTrial:
        rules = self.get_merged_status_rules(erp_type, connection_id)
        return _run_status_trial(rules, sample)

    def _find_field(self, erp_type: str, connection_id: str | None, field_id: str) -> FieldMapping:
        for row in self.get_merged_fields(erp_type, connection_id):
            if row.field.id == field_id:
                return row.field
        raise TypeDocumentNotFound(f"field {field_id}")

    # ---------- checks ----------

    def _effective_overrides_for_type(self, erp_type: str) -> list[InstanceOverride]:
        """One row per instance of `erp_type` — its own in-progress draft if it has one,
        else its live version (BE-26's `_effective_override`, applied across every
        instance `list_for_type` returns versions for) — what the `connections` check
        should validate against, matching what the editor itself shows for each one."""
        by_instance: dict[str, list[InstanceOverride]] = {}
        for row in self._overrides.list_for_type(erp_type):
            by_instance.setdefault(row.erp_instance_id, []).append(row)
        effective: list[InstanceOverride] = []
        for rows in by_instance.values():
            drafts = [r for r in rows if r.status == "draft"]
            draft = max(drafts, key=lambda r: r.version) if drafts else None
            live = next((r for r in rows if r.status == "live"), None)
            chosen = draft or live
            if chosen is not None:
                effective.append(chosen)
        return effective

    def _compute_checks(
        self,
        erp_type: str,
        content: TypeDocumentContent | None,
        json_error: str | None,
        schema_error: str | None,
        doc_status: str,
    ) -> list[DocumentCheck]:
        secret_refs = self._secret_refs_for(erp_type)
        overrides_by_instance = {
            o.erp_instance_id: o.content for o in self._effective_overrides_for_type(erp_type)
        }
        return compute_checks(
            json_error=json_error,
            schema_error=schema_error,
            content=content,
            doc_status=doc_status,
            instance_secret_refs=secret_refs,
            instance_overrides=overrides_by_instance,
        )

    def _secret_refs_for(self, erp_type: str) -> dict[str, str]:
        if self._secret_ref_lookup is None:
            return {}
        return self._secret_ref_lookup(erp_type)  # type: ignore[operator]

    @staticmethod
    def _parse(content_text: str) -> tuple[TypeDocumentContent | None, str | None, str | None]:
        try:
            raw = json.loads(content_text)
        except ValueError as exc:
            return None, str(exc), None
        try:
            content = TypeDocumentContent.model_validate(raw)
        except ValidationError as exc:
            return None, None, str(exc)
        return content, None, None


def _summarize_changes(
    previous: TypeDocumentContent | None, current: TypeDocumentContent
) -> list[str]:
    prev_fields = {f.id: f for f in previous.fields} if previous else {}
    prev_rules = {r.id for r in previous.status_rules} if previous else set()
    changes: list[str] = []
    for field in current.fields:
        if field.id not in prev_fields:
            changes.append(f"Added field mapping '{field.target}'")
        elif prev_fields[field.id] != field:
            changes.append(f"Changed field mapping '{field.target}'")
    current_field_ids = {f.id for f in current.fields}
    for field_id, field in prev_fields.items():
        if field_id not in current_field_ids:
            changes.append(f"Removed field mapping '{field.target}'")
    current_rule_ids = {r.id for r in current.status_rules}
    for rule in current.status_rules:
        if rule.id not in prev_rules:
            changes.append(f"Added status rule '{rule.name}'")
    for rule_id in prev_rules - current_rule_ids:
        changes.append(f"Removed status rule '{rule_id}'")
    return changes
