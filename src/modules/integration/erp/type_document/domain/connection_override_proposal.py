"""Turns a plain-language request about one connection's own field override ("send 01 for
shipping condition here") into a structured, reviewable change (BE-02) — same split as
`chat_proposal.py`: pure prompt-building and reply-parsing here, stdlib only; the LLM call
lives in `infrastructure/connection_override_proposer.py`.

A different domain from `chat_proposal.py`, not a reuse of it: this scopes a request to one
connection's own override of a field that is already mapped for it (the merged type-level
+ connection-override view `TypeDocumentService.get_merged_fields` already computes,
`direction == "send"` rows only — see `OverridableField`). There is still no catalog of a
real ERP's native fields at this layer, so a field the operator names that isn't already
mapped for this connection is reported as a clarification ("isn't mapped here yet"), never
invented with a guessed request path — inventing one could silently write a `technical_name`
that never reaches a real request (see `document_backed_profiles.py`). Only `copy`/`fixed`
are supported, the same narrowing `chat_proposal.py` uses and for the same reason.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from .chat_proposal import available_source_fields

if TYPE_CHECKING:
    from .models import FieldMapping

_OBJECT = re.compile(r"\{.*\}", re.S)
_SUPPORTED_TRANSFORMS = ("copy", "fixed")
_REQUIRED_CHANGE_KEYS = {"field_key", "new_transform", "new_rule", "why", "confidence"}


@dataclass(frozen=True)
class OverridableField:
    """One field this connection can override. `key` is what `field_overrides` must be
    keyed by to replace it for this connection only — the merged row's `replaces` id when
    it's already a connection override, otherwise the field's own type-level id."""

    key: str
    field: FieldMapping


@dataclass(frozen=True)
class ProposedFieldOverride:
    field_key: str
    target: str
    old_transform: str
    old_rule: dict[str, Any]
    new_transform: str
    new_rule: dict[str, Any]
    why: str
    confidence: int


@dataclass(frozen=True)
class ConnectionOverrideReply:
    """Exactly one of the two is set — a change to review, or a question to ask back."""

    change: ProposedFieldOverride | None
    clarification: str | None


def build_system_prompt(
    fields: list[OverridableField], connection_name: str, source_fields: set[str]
) -> str:
    field_lines = (
        "\n".join(
            f"- key={o.key!r} target={o.field.target!r} technical_name={o.field.technical_name!r} "
            f"transform={o.field.transform!r} rule={json.dumps(o.field.rule)}"
            for o in fields
        )
        or "(no fields are mapped for this connection yet)"
    )
    sources = ", ".join(sorted(source_fields)) or "(none known yet)"
    return f"""You help an integration operator change one field's mapping for a single ERP \
connection, {connection_name!r}, by describing the change in plain language, e.g. "send 01 \
for the shipping condition on this connection".

The fields currently mapped for this connection (type-level, or already its own override):
{field_lines}

Source field paths this connection is already known to read from (the only ones you may \
use in a "from"):
{sources}

Rules:
- Resolve the request to exactly ONE of the fields listed above, by its key, target, or \
technical_name. The user message may name the field explicitly, or may be about "the field \
currently open" given to you separately — when the message doesn't name a field, assume \
it's about that one.
- If the request names a field that is NOT in the list above, do NOT invent one — reply \
with a clarifying question saying plainly that field isn't mapped for this connection yet.
- You may propose only these two kinds of change, applying to this connection only (other \
connections of the same type are never affected):
  - "copy": new_rule is {{"from": "<a path from the known source fields above>"}} — fills \
the field from another field's value, for this connection only.
  - "fixed": new_rule is {{"const": <a literal string, number, or boolean>}} — always the \
same value, for this connection only.
- If the request needs anything else — a lookup table, a calculation, a conditional rule, \
a formatted value, or any transform other than the two above — do NOT guess. Reply with a \
clarifying question instead, and say plainly that kind of change isn't supported here yet.
- If the field is ambiguous, the request names no value at all, or it names a source field \
that is not in the known list above, do NOT guess — reply with a clarifying question asking \
for exactly what's missing.
- If the request already describes exactly how the field is mapped today for this \
connection, say so instead of proposing a no-op change.
- `confidence` is an integer 0-100, calibrated: only go above 80 when both the field and \
(for "copy") the source are named explicitly and unambiguously in the message.
- Reply with ONLY one JSON object, no prose, no markdown fences. Either:
  {{"change": {{"field_key": str, "new_transform": "copy"|"fixed", "new_rule": object, \
"why": str, "confidence": int}}}}
  or, when you can't confidently produce a change:
  {{"clarification": str}}
"""


def build_user_prompt(
    message: str, history: list[tuple[str, str]], open_field_key: str | None
) -> str:
    return json.dumps(
        {
            "message": message,
            "history": [{"role": role, "text": text} for role, text in history],
            "field_currently_open": open_field_key,
        }
    )


def parse_response(
    text: str, fields: list[OverridableField], source_fields: set[str]
) -> ConnectionOverrideReply:
    """Raises `ValueError` on a malformed reply so the caller retries. An ambiguous field,
    an unmapped field, an unknown source, an unsupported transform kind, or a no-op is never
    an exception — each becomes an honest clarification instead (same bar as
    `chat_proposal.parse_response`)."""
    match = _OBJECT.search(text)
    if not match:
        raise ValueError(f"model did not return a JSON object: {text[:200]!r}")
    result = json.loads(match.group(0))

    clarification = result.get("clarification")
    if clarification:
        return ConnectionOverrideReply(change=None, clarification=str(clarification))

    change = result.get("change")
    if not isinstance(change, dict):
        raise ValueError(f"malformed reply, no 'change' or 'clarification': {result}")
    if not change.keys() >= _REQUIRED_CHANGE_KEYS:
        raise ValueError(f"malformed change, missing keys: {change}")

    fields_by_key = {o.key: o for o in fields}
    overridable = fields_by_key.get(str(change["field_key"]))
    if overridable is None:
        return ConnectionOverrideReply(
            change=None,
            clarification=(
                "I don't see that field mapped for this connection yet — could you name "
                "one that's already mapped, or add it through the manual editor first?"
            ),
        )
    field = overridable.field

    new_transform = str(change["new_transform"])
    if new_transform not in _SUPPORTED_TRANSFORMS:
        return ConnectionOverrideReply(
            change=None,
            clarification=(
                f"I can only propose a plain copy or a fixed value here, not "
                f"'{new_transform}'. Could you rephrase it as one of those, or make the "
                "change by hand?"
            ),
        )

    new_rule = change["new_rule"]
    if not isinstance(new_rule, dict):
        raise ValueError(f"malformed change, 'new_rule' must be an object: {change}")

    if new_transform == "copy":
        source = new_rule.get("from")
        if not isinstance(source, str) or source not in source_fields:
            return ConnectionOverrideReply(
                change=None,
                clarification=(
                    f"I don't recognize a source field called {source!r}. Could you name "
                    "one this connection already uses?"
                ),
            )
    elif "const" not in new_rule:
        raise ValueError(f"malformed 'fixed' change, no 'const': {change}")

    confidence = change["confidence"]
    if (
        not isinstance(confidence, int | float)
        or isinstance(confidence, bool)
        or not (0 <= confidence <= 100)
    ):
        raise ValueError(f"malformed change, confidence must be 0-100: {change}")

    if field.transform == new_transform and field.rule == new_rule:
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
            new_transform=new_transform,
            new_rule=new_rule,
            why=str(change["why"]),
            confidence=int(confidence),
        ),
        clarification=None,
    )


__all__ = [
    "ConnectionOverrideReply",
    "OverridableField",
    "ProposedFieldOverride",
    "available_source_fields",
    "build_system_prompt",
    "build_user_prompt",
    "parse_response",
]
