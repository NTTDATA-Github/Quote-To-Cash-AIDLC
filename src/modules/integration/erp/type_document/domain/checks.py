"""The named checks `DocumentView` expects: `syntax | schema | examples | connections |
secrets | approval`. Each is independent, so one failing doesn't block the others except
where a later one genuinely needs what an earlier one would have produced (no parsed
content -> `examples`/`connections` can't run, so they're `waiting`, not `fail`)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .evaluate import run_example

if TYPE_CHECKING:
    from .models import InstanceOverrideContent, TypeDocumentContent

CheckState = str  # "pass" | "fail" | "waiting"


@dataclass(frozen=True)
class DocumentCheck:
    id: str
    label: str
    state: CheckState
    detail: str | None = None


def compute_checks(
    *,
    json_error: str | None,
    schema_error: str | None,
    content: TypeDocumentContent | None,
    doc_status: str,
    instance_secret_refs: dict[str, str],
    instance_overrides: dict[str, InstanceOverrideContent],
) -> list[DocumentCheck]:
    checks = [
        _syntax_check(json_error),
        _schema_check(json_error, schema_error),
    ]
    if content is None:
        checks.append(DocumentCheck("examples", "Examples", "waiting", "fix syntax/schema first"))
        checks.append(
            DocumentCheck("connections", "Connections", "waiting", "fix syntax/schema first")
        )
    else:
        checks.append(_examples_check(content))
        checks.append(_connections_check(content, instance_overrides))
    checks.append(_secrets_check(instance_secret_refs))
    checks.append(_approval_check(doc_status))
    return checks


def _syntax_check(json_error: str | None) -> DocumentCheck:
    if json_error:
        return DocumentCheck("syntax", "Valid JSON", "fail", json_error)
    return DocumentCheck("syntax", "Valid JSON", "pass")


def _schema_check(json_error: str | None, schema_error: str | None) -> DocumentCheck:
    if json_error:
        return DocumentCheck("schema", "Matches the document schema", "waiting", "fix syntax first")
    if schema_error:
        return DocumentCheck("schema", "Matches the document schema", "fail", schema_error)
    return DocumentCheck("schema", "Matches the document schema", "pass")


def _examples_check(content: TypeDocumentContent) -> DocumentCheck:
    failures = []
    for field in content.fields:
        for example in field.examples:
            run = run_example(field, example)
            if not run.passed:
                failures.append(f"{field.target}/{example.label}: got {run.actual!r}")
    if failures:
        return DocumentCheck("examples", "Saved examples still pass", "fail", "; ".join(failures))
    return DocumentCheck("examples", "Saved examples still pass", "pass")


def _connections_check(
    content: TypeDocumentContent, instance_overrides: dict[str, InstanceOverrideContent]
) -> DocumentCheck:
    field_ids = {f.id for f in content.fields}
    rule_ids = {r.id for r in content.status_rules}
    dangling: list[str] = []
    for instance_id, override in instance_overrides.items():
        for field_id in override.field_overrides:
            if field_id not in field_ids:
                dangling.append(f"{instance_id}: field '{field_id}' no longer exists")
        for rule_id in override.status_rule_overrides:
            if rule_id not in rule_ids:
                dangling.append(f"{instance_id}: status rule '{rule_id}' no longer exists")
    if dangling:
        return DocumentCheck(
            "connections", "Connections still resolve", "fail", "; ".join(dangling)
        )
    return DocumentCheck("connections", "Connections still resolve", "pass")


def _secrets_check(instance_secret_refs: dict[str, str]) -> DocumentCheck:
    missing = [instance_id for instance_id, ref in instance_secret_refs.items() if not ref]
    if missing:
        return DocumentCheck(
            "secrets", "Every connection has a secret", "fail", f"missing for: {', '.join(missing)}"
        )
    return DocumentCheck("secrets", "Every connection has a secret", "pass")


def _approval_check(doc_status: str) -> DocumentCheck:
    if doc_status == "live":
        return DocumentCheck("approval", "Approved", "pass")
    return DocumentCheck("approval", "Approved", "waiting", "draft, not yet approved")
