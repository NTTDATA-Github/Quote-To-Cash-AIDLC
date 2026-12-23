"""Reads named values out of a response (body + headers) per a step's `extract` specs."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import jmespath
from jmespath.exceptions import JMESPathError

from .models import Extract, HeaderExtract, ListExtract

if TYPE_CHECKING:
    from .mapping import Scope


def _search(expression: str, data: Any) -> Any:
    """A malformed value (e.g. `abs()` on a null/string quantity) must drop that one field,
    not blow up the whole read — every hand-written adapter tolerates a messy row the same
    way (a bad line is skipped downstream, not a crash)."""
    try:
        return jmespath.search(expression, data)
    except JMESPathError:
        return None


def run_extract(
    specs: dict[str, Extract], *, body: Any, headers: dict[str, str], scope: Scope | None = None
) -> dict[str, Any]:
    return {
        name: _one(spec, body=body, headers=headers, scope=scope) for name, spec in specs.items()
    }


def _one(spec: Extract, *, body: Any, headers: dict[str, str], scope: Scope | None) -> Any:
    if isinstance(spec, str):
        # `body is not None`, not `isinstance(body, dict|list)` — a JSON-RPC call like
        # Odoo's "create" returns a bare scalar (the new record's id), and `"@"` (JMESPath
        # identity) must still read it.
        return _search(spec, body) if body is not None else None
    if isinstance(spec, HeaderExtract):
        value = headers.get(spec.header.lower())
        if value is None or spec.pattern is None:
            return value
        match = re.search(spec.pattern, value)
        return match.group(1) if match else None
    if isinstance(spec, list):
        for item in spec:
            value = _one(item, body=body, headers=headers, scope=scope)
            if value is not None:
                return value
        return None
    return _list_extract(spec, body, scope)


def _list_extract(spec: ListExtract, body: Any, scope: Scope | None) -> list[dict[str, Any]]:
    rows = _search(spec.list_path, body) if isinstance(body, dict | list) else None
    if not isinstance(rows, list):
        return []
    if spec.pick_where and scope is not None:
        wanted = {
            row_path: scope.resolve(scope_path) for row_path, scope_path in spec.pick_where.items()
        }
        rows = [
            row
            for row in rows
            if isinstance(row, dict)
            and all(_search(row_path, row) == value for row_path, value in wanted.items())
        ]
    records = [
        {name: _search(path, row) for name, path in spec.fields.items()}
        for row in rows
        if isinstance(row, dict)
    ]
    if spec.group_by is None:
        return records
    grouped: dict[Any, dict[str, Any]] = {}
    for record in records:
        key = record.get(spec.group_by)
        if key not in grouped:
            grouped[key] = dict(record)
            grouped[key]["_group"] = []
        grouped[key]["_group"].append(record)
    return list(grouped.values())
