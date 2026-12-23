"""`TypeDocumentService` — the one place that reads/writes the ERP type document and its
per-instance overrides, computes diffs/checks, and merges connection overrides onto the
type-level content. GraphQL resolvers call this; they hold no persistence or merge logic
of their own.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from pydantic import ValidationError

from ..domain.checks import DocumentCheck, compute_checks
from ..domain.diff import changed_line_numbers
from ..domain.errors import InvalidDocument, StaleVersion, TypeDocumentNotFound
from ..domain.evaluate import ExampleRun, FieldTestResult, StatusTrial, run_example, run_field_rule
from ..domain.evaluate import run_status_trial as _run_status_trial
from ..domain.models import (
    FieldMapping,
    InstanceOverride,
    InstanceOverrideContent,
    StatusRuleSpec,
    TypeDocumentContent,
    TypeDocumentVersion,
)

if TYPE_CHECKING:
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

    def get_document_view(self, erp_type: str, connection_id: str | None = None) -> DocumentView:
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
        current = self._effective_for_edit(erp_type)
        content = current.content if current else TypeDocumentContent()
        override = self._overrides.get(connection_id) if connection_id else None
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
        current = self._effective_for_edit(erp_type)
        content = current.content if current else TypeDocumentContent()
        override = self._overrides.get(connection_id) if connection_id else None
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

    def get_error_settings(self, erp_type: str) -> tuple[list, object]:
        current = self._effective_for_edit(erp_type)
        content = current.content if current else TypeDocumentContent()
        return content.error_rules, content.retry

    def _merge(self, live_content: TypeDocumentContent, connection_id: str) -> TypeDocumentContent:
        override = self._overrides.get(connection_id)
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

    def approve_version(self, erp_type: str, version: int, approver: str) -> DocumentView:
        doc = self._documents.get_version(erp_type, version)
        if doc is None:
            raise TypeDocumentNotFound(f"{erp_type} v{version}")
        self._documents.mark_live(erp_type, version, approver, datetime.now(UTC).isoformat())
        return self.get_document_view(erp_type)

    def save_instance_override_draft(
        self, erp_instance_id: str, erp_type: str, content_text: str, author: str
    ) -> InstanceOverride:
        try:
            content = InstanceOverrideContent.model_validate_json(content_text)
        except (ValueError, ValidationError) as exc:
            raise InvalidDocument(str(exc)) from exc
        now = datetime.now(UTC).isoformat()
        override = InstanceOverride(
            erp_instance_id=erp_instance_id,
            erp_type=erp_type,
            status="draft",
            content=content,
            updated_at=now,
            updated_by=author,
        )
        self._overrides.save(override)
        return override

    def approve_instance_override(self, erp_instance_id: str, approver: str) -> InstanceOverride:
        override = self._overrides.get(erp_instance_id)
        if override is None:
            raise TypeDocumentNotFound(erp_instance_id)
        now = datetime.now(UTC).isoformat()
        approved = override.model_copy(
            update={"status": "live", "approved_at": now, "approved_by": approver}
        )
        self._overrides.save(approved)
        return approved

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
            o.erp_instance_id: o.content for o in self._overrides.list_for_type(erp_type)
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
