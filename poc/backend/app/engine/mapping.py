"""Builds request values from mapping rules and a data scope.

A mapping rule is an object with one of these keys:

- ``from``: copy a value by dotted path, e.g. ``"unit_price.amount"``
- ``const``: a fixed value
- ``template``: a string with ``{placeholders}``
- ``each`` + ``map``: repeat ``map`` for every item of a list, e.g. order lines

Optional keys on a rule: ``default``, ``required``, ``lookup``, ``value_map``, ``multiply``,
``format`` (``text``, ``number``, ``upper``, ``sap_date``) and ``max_length``.
Any other object is a plain object whose keys are built one by one.
"""

from __future__ import annotations

import re
import urllib.parse
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

RULE_KEYS = frozenset({"from", "const", "template", "each"})
MISSING: Any = object()

_PLACEHOLDER = re.compile(r"\{([A-Za-z0-9_.]+)(?:\|(raw|url|odata|sql))?\}")


class MappingError(ValueError):
    """A value could not be produced. The message names the field."""


def is_rule(spec: Any) -> bool:
    return isinstance(spec, dict) and bool(RULE_KEYS & spec.keys())


class Scope:
    """Layers of data searched in order: the current order line first, then the order."""

    def __init__(self, layers: list[dict[str, Any]], lookups: dict[str, dict[str, str]]) -> None:
        self.layers = layers
        self.lookups = lookups

    def child(self, layer: dict[str, Any]) -> Scope:
        return Scope([layer, *self.layers], self.lookups)

    def resolve(self, path: str) -> Any:
        for layer in self.layers:
            value = _walk(layer, path)
            if value is not MISSING:
                return value
        return MISSING


def _walk(data: Any, path: str) -> Any:
    current = data
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return MISSING
    return current


def build(spec: Any, scope: Scope, target: str = "body") -> Any:
    """Build one value. Returns ``MISSING`` for an optional value that has no data."""
    if is_rule(spec):
        return _build_rule(spec, scope, target)
    if isinstance(spec, dict):
        out: dict[str, Any] = {}
        for key, child in spec.items():
            value = build(child, scope, f"{target}.{key}")
            if value is not MISSING:
                out[key] = value
        return out
    if isinstance(spec, str | int | float | bool):
        return spec  # a literal value, sent as written
    raise MappingError(f"{target}: expected an object, a value or a mapping rule, got {spec!r}")


def _build_rule(spec: dict[str, Any], scope: Scope, target: str) -> Any:
    if "each" in spec:
        items = scope.resolve(spec["each"])
        if not isinstance(items, list):
            raise MappingError(f"{target}: '{spec['each']}' is not a list")
        return [
            build(spec.get("map", {}), scope.child(item), f"{target}[{index}]")
            for index, item in enumerate(items)
        ]

    if "template" in spec:
        raw: Any = render(spec["template"], scope, "raw", target)
    elif "const" in spec:
        raw = spec["const"]
    else:
        raw = scope.resolve(spec["from"])

    if raw is MISSING or raw is None or raw == "":
        if "default" in spec:
            raw = spec["default"]
        elif spec.get("required", False):
            raise MappingError(f"{target}: required value '{spec.get('from')}' is missing")
        else:
            return MISSING

    if "lookup" in spec:
        raw = _lookup(spec["lookup"], raw, scope, target)
    if "value_map" in spec:
        mapping = spec["value_map"]
        if str(raw) not in mapping:
            raise MappingError(f"{target}: no value mapping for '{raw}'")
        raw = mapping[str(raw)]
    if "multiply" in spec:
        raw = _decimal(raw, target) * _decimal(spec["multiply"], target)

    raw = _format(raw, spec.get("format"), target)

    limit = spec.get("max_length")
    if limit is not None and len(str(raw)) > int(limit):
        raise MappingError(
            f"{target}: '{raw}' is {len(str(raw))} characters; the ERP accepts at most {limit}"
        )
    return raw


def _lookup(table_name: str, raw: Any, scope: Scope, target: str) -> str:
    table = scope.lookups.get(table_name)
    if table is None:
        raise MappingError(f"{target}: lookup list '{table_name}' is not set up on this instance")
    key = str(raw)
    if key not in table:
        # Fail closed: an unknown product must stop the order, never be guessed.
        raise MappingError(
            f"{target}: '{key}' is not in the '{table_name}' lookup list of this instance"
        )
    return table[key]


def _decimal(value: Any, target: str) -> Decimal:
    try:
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise MappingError(f"{target}: '{value}' is not a number") from exc


def _plain_number(value: Decimal) -> int | float:
    return int(value) if value == value.to_integral_value() else float(value)


def _format(value: Any, fmt: str | None, target: str) -> Any:
    if fmt is None:
        return _plain_number(value) if isinstance(value, Decimal) else value
    if fmt == "text":
        if isinstance(value, Decimal):
            return str(_plain_number(value))
        return str(value)
    if fmt == "number":
        return _plain_number(_decimal(value, target))
    if fmt == "upper":
        return str(value).upper()
    if fmt == "sap_date":
        return _sap_date(value, target)
    raise MappingError(f"{target}: unknown format '{fmt}'")


def _sap_date(value: Any, target: str) -> str:
    """SAP OData V2 dates: ``/Date(<milliseconds since 1970, UTC>)/``."""
    try:
        day = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
    except ValueError as exc:
        raise MappingError(f"{target}: '{value}' is not a date (YYYY-MM-DD)") from exc
    millis = int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp() * 1000)
    return f"/Date({millis})/"


def render(template: str, scope: Scope, default_filter: str, target: str) -> str:
    """Fill ``{name}`` placeholders. Filters keep values from breaking out of their place:
    ``url`` percent-encodes, ``odata`` and ``sql`` double single quotes."""

    def replace(match: re.Match[str]) -> str:
        name, chosen = match.group(1), match.group(2) or default_filter
        value = scope.resolve(name)
        if value is MISSING or value is None:
            raise MappingError(f"{target}: placeholder {{{name}}} has no value")
        text = str(value)
        if chosen == "url":
            return urllib.parse.quote(text, safe="")
        if chosen in ("odata", "sql"):
            return text.replace("'", "''")
        return text

    return _PLACEHOLDER.sub(replace, template)
