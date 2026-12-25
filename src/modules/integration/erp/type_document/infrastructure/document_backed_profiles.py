"""`DocumentBackedProfileRepository` — the live `erp_type_document` (BE-08) overlaid onto the
static builtin `Profile` (BE-17): each live, `direction == "send"` field mapping patches one
value inside the first step of the matching operation's own request payload; everything else
(auth, steps, line resolutions, extracts) stays exactly as the static profile declares it,
since a Field Mapping document carries none of that.

A field's `technical_name` names where it lands: `"<operation>.body.<path>"` for a REST/OData
profile (NetSuite today), whose first step's `body` dict IS the request; `"<operation>.args.
<path>"` for a JSON_RPC profile (Odoo), whose first step's `args` (a positional list — e.g.
`create`'s `[[{...fields...}], {}]`) carries the payload instead. `<path>` is dotted, each
segment either a dict key or (when the node it meets is a list) a 0-based index — the same
convention `config_engine.domain.mapping`'s own paths use for reading, just walked to assign
instead of to resolve.

A live error-action rule (BE-27) overlays `Profile.errors` the same way: `classify_status`
(`config_engine.domain.errors`) decides terminal-vs-transient from `errors.transient`/
`.body_rules`, so a rule whose `action` is `retry_backoff` adds its exact HTTP status codes
to `transient`; any other action removes them, forcing that status terminal even if the
static profile's own list would otherwise have retried it. `match.message_contains` becomes
a `BodyRule` per known error-body shape (`config_engine.domain.errors.message_body_rules`),
checked ahead of the static profile's own `body_rules` so an approved rule wins. Only exact
int `match.statuses` (not the `"5XX"` wildcard, and not `"TIMEOUT"`, which is a network-level
failure `classify_status` never sees) and `message_contains` are wired — `header_name`/
`header_value` and `after_sending` have no matching call site in the executor yet (and, as
of BE-27, aren't even exposed to an operator authoring a rule — only built-in/system rules
use them) and are left for later (BE-27's resolution notes have the detail).

With no live document for an erp_type (or one with no `send` fields and no error rules at
all), `get()` returns the static profile completely unchanged — a connection with no
document authored yet keeps working exactly as it did before this ticket.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING, Any

from src.modules.integration.erp.config_engine.domain.errors import message_body_rules
from src.modules.integration.erp.config_engine.domain.mapping import MappingError

if TYPE_CHECKING:
    from src.modules.integration.erp.config_engine.application.ports import ProfileRepository
    from src.modules.integration.erp.config_engine.domain.models import (
        BodyRule,
        ErrorRules,
        Profile,
        Step,
    )

    from ..application.service import TypeDocumentService
    from ..domain.models import ErrorRuleSpec, FieldMapping

_ANCHORS = ("body", "args")


class DocumentBackedProfileRepository:
    def __init__(self, builtin: ProfileRepository, documents: TypeDocumentService) -> None:
        self._builtin = builtin
        self._documents = documents

    def get(self, erp_type: str, connection_id: str | None = None) -> Profile | None:
        base = self._builtin.get(erp_type, connection_id)
        if base is None:
            return None
        fields = self._documents.get_live_fields(erp_type, connection_id)
        error_rules = self._documents.get_live_error_rules(erp_type)
        if not fields and not error_rules:
            return base
        updates: dict[str, Any] = {}
        if fields:
            operations = dict(base.operations)
            for field in fields:
                _apply_field(operations, field)
            updates["operations"] = operations
        if error_rules:
            updates["errors"] = _apply_error_rules(base.errors, error_rules)
        return base.model_copy(update=updates)


def _apply_field(operations: dict[str, list[Step]], field: FieldMapping) -> None:
    parts = field.technical_name.split(".")
    if len(parts) < 3 or parts[1] not in _ANCHORS:
        raise MappingError(
            f"field mapping '{field.id}': technical_name {field.technical_name!r} is not "
            "an '<operation>.body.<path>' or '<operation>.args.<path>' request path"
        )
    op_name, anchor, path = parts[0], parts[1], parts[2:]
    steps = operations.get(op_name)
    if not steps:
        raise MappingError(f"field mapping '{field.id}': no '{op_name}' operation on this profile")
    steps = list(steps)
    step = steps[0]
    current = getattr(step, anchor)
    container: Any = copy.deepcopy(current) if isinstance(current, dict | list) else {}
    node = container
    try:
        for key in path[:-1]:
            node = _step_into(node, key)
        _assign(node, path[-1], field.rule)
    except (KeyError, IndexError, ValueError) as exc:
        raise MappingError(
            f"field mapping '{field.id}': {field.technical_name!r} does not fit this "
            f"profile's '{op_name}' request shape"
        ) from exc
    steps[0] = step.model_copy(update={anchor: container})
    operations[op_name] = steps


def _apply_error_rules(errors: ErrorRules, rules: list[ErrorRuleSpec]) -> ErrorRules:
    transient = list(errors.transient)
    message_rules: list[BodyRule] = []
    for rule in rules:
        retry = rule.action == "retry_backoff"
        for status in rule.match.statuses:
            if not isinstance(status, int):
                continue  # "TIMEOUT": a network-level failure, not an HTTP status code
            if retry:
                if status not in transient:
                    transient.append(status)
            elif status in transient:
                # Forcing a status terminal only works when it's listed individually — a
                # status only covered by the "5XX" wildcard can't be safely carved out of
                # it without guessing at every other 5xx code the ERP might return.
                transient.remove(status)
        if rule.match.message_contains:
            message_rules.extend(
                message_body_rules(
                    rule.match.message_contains,
                    then="transient" if retry else "terminal",
                    reseller_message=rule.reseller_message,
                )
            )
    if not message_rules and transient == errors.transient:
        return errors
    # The document's own rules are checked first — an approved rule wins over whatever the
    # static profile would otherwise have classified this error as, same "operator's
    # document overrides the static default" principle as `_apply_field` above.
    return errors.model_copy(
        update={"transient": transient, "body_rules": [*message_rules, *errors.body_rules]}
    )


def _step_into(node: Any, key: str) -> Any:
    if isinstance(node, list):
        index = int(key)
        child = node[index]  # IndexError on a bad position — caught by the caller
        if not isinstance(child, dict | list):
            child = {}
            node[index] = child
        return child
    child = node.get(key)
    if not isinstance(child, dict | list):
        child = {}
        node[key] = child
    return child


def _assign(node: Any, key: str, value: Any) -> None:
    if isinstance(node, list):
        node[int(key)] = value
    else:
        node[key] = value
