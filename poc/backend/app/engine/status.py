"""Status rules: turn the values an ERP returns into our order status.

A rule is either the short form ``{"when": {"field": ["A", "B"]}}`` (every field must be one of
its values) or the full form ``{"conditions": [...], "match": "all" | "any"}``. Rules are
checked top to bottom; the first that matches decides. Text comparison ignores case and
surrounding spaces.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from .models import Condition, StatusRule

OPERATOR_WORDS = {
    "in": "is any of",
    "not_in": "is none of",
    "empty": "is empty",
    "not_empty": "is not empty",
    "contains": "contains",
    "starts_with": "starts with",
    "gt": "is greater than",
    "lt": "is less than",
}
STATUS_WORDS = {
    "CONFIRMED": "Confirmed",
    "CLOSED": "Closed",
    "CANCELLED": "Cancelled",
    "NO_CHANGE": "No change",
}


def _clean(value: Any) -> str:
    return str(value if value is not None else "").strip().lower()


def _number(text: str) -> Decimal | None:
    try:
        return Decimal(text)
    except (InvalidOperation, ValueError):
        return None


def condition_matches(condition: Condition, fields: dict[str, Any]) -> bool:
    actual = _clean(fields.get(condition.field))
    wanted = [_clean(v) for v in condition.values]
    op = condition.op
    if op == "in":
        return actual in wanted
    if op == "not_in":
        return actual not in wanted
    if op == "empty":
        return actual == ""
    if op == "not_empty":
        return actual != ""
    if op == "contains":
        return any(w in actual for w in wanted)
    if op == "starts_with":
        return any(actual.startswith(w) for w in wanted)
    number = _number(actual)
    limit = _number(wanted[0]) if wanted else None
    if number is None or limit is None:
        return False
    return number > limit if op == "gt" else number < limit


def rule_matches(rule: StatusRule, fields: dict[str, Any]) -> bool:
    results = [condition_matches(c, fields) for c in rule.normalized()]
    return all(results) if rule.match == "all" else any(results)


def describe(rule: StatusRule) -> str:
    """E.g. 'rejection is any of C' or 'status contains billed or amount is greater than 0'."""
    joiner = " and " if rule.match == "all" else " or "
    parts = []
    for c in rule.normalized():
        words = OPERATOR_WORDS[c.op]
        parts.append(f"{c.field} {words}" + (f" {', '.join(c.values)}" if c.values else ""))
    return joiner.join(parts)


def evaluate(rules: list[StatusRule], fields: dict[str, Any]) -> dict[str, Any]:
    for number, rule in enumerate(rules, start=1):
        if rule_matches(rule, fields):
            return {
                "status": rule.then,
                "rule_number": number,
                "origin": rule.origin,
                "text": describe(rule),
            }
    return {"status": "NO_CHANGE", "rule_number": None, "origin": None, "text": None}


def evaluate_draft(raw_rules: Any, fields: dict[str, Any]) -> dict[str, Any]:
    """For a half-edited rule list: invalid rules are reported and skipped, not fatal."""
    from pydantic import ValidationError

    checked: list[dict[str, Any]] = []
    result: dict[str, Any] | None = None
    for number, raw in enumerate(raw_rules if isinstance(raw_rules, list) else [], start=1):
        try:
            rule = StatusRule.model_validate(raw)
        except ValidationError as exc:
            message = "; ".join(e["msg"].removeprefix("Value error, ") for e in exc.errors())
            checked.append({"number": number, "valid": False, "error": message, "matched": False})
            continue
        matched = result is None and rule_matches(rule, fields)
        if matched:
            result = {"status": rule.then, "rule_number": number}
        checked.append(
            {"number": number, "valid": True, "text": describe(rule), "matched": matched}
        )
    return {"result": result or {"status": "NO_CHANGE", "rule_number": None}, "rules": checked}
