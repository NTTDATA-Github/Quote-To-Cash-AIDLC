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

With no live document for an erp_type (or one with no `send` fields at all), `get()` returns
the static profile completely unchanged — a connection with no document authored yet keeps
working exactly as it did before this ticket.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING, Any

from src.modules.integration.erp.config_engine.domain.mapping import MappingError

if TYPE_CHECKING:
    from src.modules.integration.erp.config_engine.application.ports import ProfileRepository
    from src.modules.integration.erp.config_engine.domain.models import Profile, Step

    from ..application.service import TypeDocumentService
    from ..domain.models import FieldMapping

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
        if not fields:
            return base
        operations = dict(base.operations)
        for field in fields:
            _apply_field(operations, field)
        return base.model_copy(update={"operations": operations})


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
