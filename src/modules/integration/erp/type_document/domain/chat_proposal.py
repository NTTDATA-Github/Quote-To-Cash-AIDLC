"""Turns a plain-language request about one Field Mapping field ("use the price before
discount for unit_price") into a structured, reviewable proposed change (BE-13) — never
free text, never applied automatically. Same split as `mapping/domain/proposal.py`: pure
prompt-building and reply-parsing here, stdlib only; the LLM call lives in
`infrastructure/chat_proposer.py`.

Deliberately narrow: a one-line request can unambiguously specify only two of BE-08's
transform kinds — `copy` (`{"from": <path>}`) and `fixed` (`{"const": <value>}`). The rest
(`lookup`/`translate`/`calculate`/`condition`/`rules`/`format`/`unset`) need a UI this
ticket doesn't build; a request that needs one of those is reported as a clarification,
not guessed at. Likewise there is no catalog of a real ERP's native fields at this layer,
so the only source paths considered "known" are ones this document already reads from
somewhere (another field's `rule.from`, or a saved example's `inputs` keys) — never
invented.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .models import FieldMapping

_OBJECT = re.compile(r"\{.*\}", re.S)
_SUPPORTED_TRANSFORMS = ("copy", "fixed")
_REQUIRED_CHANGE_KEYS = {"field_id", "new_transform", "new_rule", "why", "confidence"}


def available_source_fields(fields: list[FieldMapping]) -> set[str]:
    """Every `from` path this document's own rules or saved examples already reference —
    the only source fields a proposal may point at without inventing one."""
    sources: set[str] = set()
    for field in fields:
        rule_from = field.rule.get("from") if isinstance(field.rule, dict) else None
        if isinstance(rule_from, str):
            sources.add(rule_from)
        for example in field.examples:
            sources.update(example.inputs.keys())
    return sources


@dataclass(frozen=True)
class ProposedFieldChange:
    field_id: str
    target: str
    old_transform: str
    old_rule: dict[str, Any]
    new_transform: str
    new_rule: dict[str, Any]
    why: str
    confidence: int


@dataclass(frozen=True)
class ChatProposalReply:
    """Exactly one of the two is set — a change to review, or a question to ask back."""

    change: ProposedFieldChange | None
    clarification: str | None


def build_system_prompt(fields: list[FieldMapping], source_fields: set[str]) -> str:
    field_lines = (
        "\n".join(
            f"- id={f.id!r} target={f.target!r} technical_name={f.technical_name!r} "
            f"transform={f.transform!r} rule={json.dumps(f.rule)}"
            for f in fields
        )
        or "(no fields are mapped yet)"
    )
    sources = ", ".join(sorted(source_fields)) or "(none known yet)"
    return f"""You help an integration operator change one Field Mapping field by \
describing the change in plain language, e.g. "use the price before discount for \
unit_price".

The fields currently mapped:
{field_lines}

Source field paths this document is already known to read from (the only ones you may \
use in a "from"):
{sources}

Rules:
- Resolve the request to exactly ONE of the fields listed above, by its id, target, or \
technical_name. The user message may name the field explicitly, or may be about "the \
field currently open" given to you separately — when the message doesn't name a field, \
assume it's about that one.
- Any change you propose here applies to every connection of this ERP type — there is no \
way from this message to limit it to one connection, region, or country. If the request \
itself names one (e.g. "for EU", "just for the US distributor"), do NOT silently widen it \
to everyone — reply with a clarifying question saying this edits every connection, and \
ask them to confirm that or to make the change on that one connection's own page instead.
- You may propose only these two kinds of change:
  - "copy": new_rule is {{"from": "<a path from the known source fields above>"}} — fills \
the field from another field's value.
  - "fixed": new_rule is {{"const": <a literal string, number, or boolean>}} — always the \
same value.
- If the request needs anything else — a lookup table, a calculation, a conditional \
rule, a formatted value, or any transform other than the two above — do NOT guess. \
Reply with a clarifying question instead, and say plainly that kind of change isn't \
supported here yet.
- If the field is ambiguous, or the request names a source field that is not in the \
known list above, do NOT guess — reply with a clarifying question instead.
- If the request already describes exactly how the field is mapped today, say so instead \
of proposing a no-op change.
- `confidence` is an integer 0-100, calibrated: only go above 80 when both the field and \
(for "copy") the source are named explicitly and unambiguously in the message.
- Reply with ONLY one JSON object, no prose, no markdown fences. Either:
  {{"change": {{"field_id": str, "new_transform": "copy"|"fixed", "new_rule": object, \
"why": str, "confidence": int}}}}
  or, when you can't confidently produce a change:
  {{"clarification": str}}
"""


def build_user_prompt(
    message: str, history: list[tuple[str, str]], open_field_id: str | None
) -> str:
    return json.dumps(
        {
            "message": message,
            "history": [{"role": role, "text": text} for role, text in history],
            "field_currently_open": open_field_id,
        }
    )


def parse_response(
    text: str,
    fields: list[FieldMapping],
    source_fields: set[str],
    open_field_id: str | None = None,
) -> ChatProposalReply:
    """Raises `ValueError` on a malformed reply so the caller retries. An ambiguous field,
    an unknown source, an unsupported transform kind, or a no-op is never an exception —
    each becomes an honest clarification instead (BE-13's own acceptance criterion).

    `open_field_id` (BE-29) is a fallback only, not an override: the model's own
    `field_id` wins whenever it names a real field, even a different one (the message may
    genuinely be about another field) — this only catches the model missing or
    misreading it entirely, the turn-5 failure BE-24 live-verified."""
    match = _OBJECT.search(text)
    if not match:
        raise ValueError(f"model did not return a JSON object: {text[:200]!r}")
    result = json.loads(match.group(0))

    clarification = result.get("clarification")
    if clarification:
        return ChatProposalReply(change=None, clarification=str(clarification))

    change = result.get("change")
    if not isinstance(change, dict):
        raise ValueError(f"malformed reply, no 'change' or 'clarification': {result}")
    if not change.keys() >= _REQUIRED_CHANGE_KEYS:
        raise ValueError(f"malformed change, missing keys: {change}")

    fields_by_id = {f.id: f for f in fields}
    field = fields_by_id.get(str(change["field_id"]))
    if field is None and open_field_id is not None:
        field = fields_by_id.get(open_field_id)
    if field is None:
        return ChatProposalReply(
            change=None,
            clarification="I can't tell which field you mean — could you name it directly?",
        )

    new_transform = str(change["new_transform"])
    if new_transform not in _SUPPORTED_TRANSFORMS:
        return ChatProposalReply(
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
            return ChatProposalReply(
                change=None,
                clarification=(
                    f"I don't recognize a source field called {source!r}. Could you name "
                    "one this mapping already uses?"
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
        return ChatProposalReply(
            change=None,
            clarification=f"'{field.target}' is already mapped that way.",
        )

    return ChatProposalReply(
        change=ProposedFieldChange(
            field_id=field.id,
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
