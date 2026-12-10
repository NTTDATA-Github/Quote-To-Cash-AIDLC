"""Builds request values from mapping rules and a data scope.

A mapping rule is an object with one of these keys:

- ``from``: copy a value by dotted path, e.g. ``"unit_price.amount"``
- ``const``: a fixed value
- ``template``: a string with ``{placeholders}``
- ``each`` + ``map``: repeat ``map`` for every item of a list, e.g. order lines

Optional keys on a rule: ``default``, ``required``, ``lookup``, ``value_map``, ``multiply``,
``format`` (``text``, ``number``, ``upper``, ``sap_date``) and ``max_length``.
Any other object is a plain object whose keys are built one by one.

Two modes. Strict (the default) raises ``MappingError`` at the first problem: that is what a
real order uses. Preview (a ``Scope`` created with ``issues=[]``) never raises: a value that
cannot be produced is replaced by a visible marker such as ``‹missing: settings.sales_org›``
and the problem is added to ``issues``. The UI uses preview mode to show a request while the
operator is still typing.
"""

from __future__ import annotations

import re
import urllib.parse
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

RULE_KEYS = frozenset({"from", "const", "template", "each"})
MISSING: Any = object()
MARK_OPEN, MARK_CLOSE = "‹", "›"

_PLACEHOLDER = re.compile(r"\{([A-Za-z0-9_.]+)(?:\|(raw|url|odata|sql))?\}")


class MappingError(ValueError):
    """A value could not be produced. The message names the field; ``marker`` is the short
    text shown in its place in preview mode."""

    def __init__(self, message: str, marker: str = "error") -> None:
        super().__init__(message)
        self.marker = f"{MARK_OPEN}{marker}{MARK_CLOSE}"


def is_marker(value: Any) -> bool:
    return isinstance(value, str) and MARK_OPEN in value


def is_rule(spec: Any) -> bool:
    return isinstance(spec, dict) and bool(RULE_KEYS & spec.keys())


class Scope:
    """Layers of data searched in order: the current order line first, then the order.
    Pass ``issues=[]`` for preview mode (see the module docstring)."""

    def __init__(
        self,
        layers: list[dict[str, Any]],
        lookups: dict[str, dict[str, str]],
        issues: list[str] | None = None,
    ) -> None:
        self.layers = layers
        self.lookups = lookups
        self.issues = issues

    def child(self, layer: dict[str, Any]) -> Scope:
        return Scope([layer, *self.layers], self.lookups, self.issues)

    def resolve(self, path: str) -> Any:
        for layer in self.layers:
            value = _walk(layer, path)
            if value is not MISSING:
                return value
        return MISSING

    def problem(self, exc: MappingError) -> str:
        """Strict mode: raise. Preview mode: record the problem and return its marker."""
        if self.issues is None:
            raise exc
        if str(exc) not in self.issues:
            self.issues.append(str(exc))
        return exc.marker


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
        try:
            return _build_rule(spec, scope, target)
        except MappingError as exc:
            return scope.problem(exc)
    if isinstance(spec, dict):
        out: dict[str, Any] = {}
        for key, child in spec.items():
            value = build(child, scope, f"{target}.{key}")
            if value is not MISSING:
                out[key] = value
        return out
    if isinstance(spec, str | int | float | bool):
        return spec  # a literal value, sent as written
    return scope.problem(
        MappingError(
            f"{target}: expected an object, a value or a mapping rule, got {spec!r}", "invalid rule"
        )
    )


def _build_rule(spec: dict[str, Any], scope: Scope, target: str) -> Any:
    if "each" in spec:
        items = scope.resolve(spec["each"])
        if not isinstance(items, list):
            raise MappingError(
                f"{target}: '{spec['each']}' is not a list", f"not a list: {spec['each']}"
            )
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
            raise MappingError(
                f"{target}: required value '{spec.get('from')}' is missing",
                f"missing: {spec.get('from')}",
            )
        else:
            return MISSING

    if "lookup" in spec:
        raw = _lookup(spec["lookup"], raw, scope, target)
    if "value_map" in spec:
        mapping = spec["value_map"]
        if str(raw) not in mapping:
            raise MappingError(
                f"{target}: no value mapping for '{raw}'", f"no value mapping: {raw}"
            )
        raw = mapping[str(raw)]
    if "multiply" in spec:
        raw = _decimal(raw, target) * _decimal(spec["multiply"], target)

    raw = _format(raw, spec.get("format"), target)

    limit = spec.get("max_length")
    if limit is not None and len(str(raw)) > int(limit):
        raise MappingError(
            f"{target}: '{raw}' is {len(str(raw))} characters; the ERP accepts at most {limit}",
            f"too long: max {limit}",
        )
    return raw


def _lookup(table_name: str, raw: Any, scope: Scope, target: str) -> str:
    table = scope.lookups.get(table_name)
    if table is None:
        raise MappingError(
            f"{target}: lookup list '{table_name}' is not set up on this instance",
            f"no list: {table_name}",
        )
    key = str(raw)
    if key not in table:
        # Fail closed: an unknown product must stop the order, never be guessed.
        raise MappingError(
            f"{target}: '{key}' is not in the '{table_name}' lookup list of this instance",
            f"not mapped: {key}",
        )
    return table[key]


def _decimal(value: Any, target: str) -> Decimal:
    try:
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise MappingError(
            f"{target}: '{value}' is not a number", f"not a number: {value}"
        ) from exc


def _plain_number(value: Decimal) -> int | float:
    return int(value) if value == value.to_integral_value() else float(value)


def _format(value: Any, fmt: str | None, target: str) -> Any:
    if is_marker(value):
        return value  # a marker from a lookup or placeholder in preview mode; keep it visible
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
    raise MappingError(f"{target}: unknown format '{fmt}'", f"unknown format: {fmt}")


def _sap_date(value: Any, target: str) -> str:
    """SAP OData V2 dates: ``/Date(<milliseconds since 1970, UTC>)/``."""
    try:
        day = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
    except ValueError as exc:
        raise MappingError(f"{target}: '{value}' is not a date (YYYY-MM-DD)", "not a date") from exc
    millis = int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp() * 1000)
    return f"/Date({millis})/"


def render(template: str, scope: Scope, default_filter: str, target: str) -> str:
    """Fill ``{name}`` placeholders. Filters keep values from breaking out of their place:
    ``url`` percent-encodes, ``odata`` and ``sql`` double single quotes."""

    def replace(match: re.Match[str]) -> str:
        name, chosen = match.group(1), match.group(2) or default_filter
        value = scope.resolve(name)
        if value is MISSING or value is None or value == "":
            return scope.problem(
                MappingError(f"{target}: placeholder {{{name}}} has no value", f"missing: {name}")
            )
        text = str(value)
        if chosen == "url":
            return urllib.parse.quote(text, safe="")
        if chosen in ("odata", "sql"):
            return text.replace("'", "''")
        return text

    return _PLACEHOLDER.sub(replace, template)


def placeholders(template: str) -> list[str]:
    return [m.group(1) for m in _PLACEHOLDER.finditer(template)]


def split_template(template: str) -> list[tuple[str, str | None]]:
    """``"/orders/{id}?x"`` -> ``[("/orders/", None), ("{id}", "id"), ("?x", None)]``."""
    parts: list[tuple[str, str | None]] = []
    last = 0
    for m in _PLACEHOLDER.finditer(template):
        if m.start() > last:
            parts.append((template[last : m.start()], None))
        parts.append((m.group(0), m.group(1)))
        last = m.end()
    if last < len(template):
        parts.append((template[last:], None))
    return parts
