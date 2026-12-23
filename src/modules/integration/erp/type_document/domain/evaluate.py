"""Evaluation shared between the real mapping path and BE-08's UI-facing tools (live test,
saved-example replay, status-rule trial) — the acceptance criterion that a calculator and
the production path "are guaranteed to agree once built" (ticket's own wording). Reuses
`config_engine.domain.mapping.build()`/`Scope` and `.status.first_match_index` directly;
no separate evaluator.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from src.modules.integration.erp.config_engine.domain.mapping import (
    MISSING,
    HoldForReview,
    MappingError,
    Scope,
    build,
)
from src.modules.integration.erp.config_engine.domain.models import StatusRule
from src.modules.integration.erp.config_engine.domain.status import first_match_index

if TYPE_CHECKING:
    from .models import FieldMapping, SavedExample, StatusRuleSpec


@dataclass(frozen=True)
class FieldTestResult:
    value: str | None  # None when the rule produced nothing (MISSING) or raised
    error: str | None  # None on success


def run_field_rule(field: FieldMapping, inputs: dict[str, Any]) -> FieldTestResult:
    """Runs one field's `rule` against ad-hoc typed `inputs` (the Live Test calculator) or a
    saved example's `inputs` (see `run_example`) — the same `inputs` dict both read from
    directly, so a field addressed as `{"from": "unit_price"}` reads `inputs["unit_price"]`."""
    scope = Scope([dict(inputs), {"settings": dict(inputs.get("settings", {}))}])
    try:
        value = build(field.rule, scope)
    except (MappingError, HoldForReview) as exc:
        return FieldTestResult(value=None, error=str(exc))
    if value is MISSING:
        return FieldTestResult(value=None, error=None)
    return FieldTestResult(value=str(value), error=None)


@dataclass(frozen=True)
class ExampleRun:
    example_id: str
    actual: str | None
    passed: bool


def run_example(field: FieldMapping, example: SavedExample) -> ExampleRun:
    result = run_field_rule(field, example.inputs)
    return ExampleRun(
        example_id=example.id, actual=result.value, passed=result.value == example.expected
    )


@dataclass(frozen=True)
class StatusTrial:
    outcome: str  # CanonicalStatus value, or "NO_CHANGE"
    matched_rule_id: str | None
    trace: list[tuple[str, str]]  # (rule_id, "matched" | "no_match" | "not_checked")


def run_status_trial(rules: list[StatusRuleSpec], sample: dict[str, str]) -> StatusTrial:
    engine_rules = [_to_engine_rule(r) for r in rules]
    index = first_match_index(engine_rules, sample)
    trace = []
    for position, rule in enumerate(rules):
        if index is not None and position == index:
            trace.append((rule.id, "matched"))
        elif index is not None and position > index:
            trace.append((rule.id, "not_checked"))  # first-match-wins: never evaluated
        else:
            trace.append((rule.id, "no_match"))  # checked, didn't match
    outcome = rules[index].then if index is not None else "NO_CHANGE"
    matched_id = rules[index].id if index is not None else None
    return StatusTrial(outcome=outcome, matched_rule_id=matched_id, trace=trace)


def _to_engine_rule(spec: StatusRuleSpec) -> StatusRule:
    return StatusRule(when=spec.when, then=spec.then)
