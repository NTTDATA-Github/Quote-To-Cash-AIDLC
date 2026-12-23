"""Status rules: turn the native field values an ERP returns into our canonical status.

Ported from the POC's working status matcher (`preview.py`'s `map_status`, the logic that
was actually wired up — `poc/backend/app/engine/status.py` was dead code: it imported a
`Condition` class `models.py` never defined). A rule is `{"when": {"field": ["A", "B"]}}` —
every named field's (lower-cased, stripped) value must be one of its (also lower-cased,
stripped) listed values. Rules are checked top to bottom; the first full match wins.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from src.shared.canonical_status import CanonicalStatus

if TYPE_CHECKING:
    from .models import StatusRule


def _matches(rule: StatusRule, clean: dict[str, str]) -> bool:
    return all(
        clean.get(name, "") in {v.strip().lower() for v in allowed}
        for name, allowed in rule.when.items()
    )


def evaluate(rules: list[StatusRule], fields: dict[str, Any]) -> CanonicalStatus | None:
    """`then: "NO_CHANGE"` matches like any other rule but maps to `None` (no transition) —
    it exists so a rule can explicitly suppress a transition a later/looser rule would
    otherwise produce (e.g. SAP: a credit hold must block CONFIRMED even though the process
    status alone looks in-progress), by being checked first."""
    clean = {k: str(v if v is not None else "").strip().lower() for k, v in fields.items()}
    for rule in rules:
        if _matches(rule, clean):
            return None if rule.then == "NO_CHANGE" else CanonicalStatus(rule.then)
    return None


def first_match_index(rules: list[StatusRule], fields: dict[str, Any]) -> int | None:
    """Which rule (if any) `evaluate` would act on — BE-08's status-rule trial: the UI
    traces every earlier rule as ``no_match``, this one as ``matched``, and every later one
    as ``not_checked`` (first-match-wins means they were never actually tested)."""
    clean = {k: str(v if v is not None else "").strip().lower() for k, v in fields.items()}
    for index, rule in enumerate(rules):
        if _matches(rule, clean):
            return index
    return None
