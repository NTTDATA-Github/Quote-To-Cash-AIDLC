"""Builds request values from mapping rules and a data scope.

Ported from `poc/backend/app/engine/mapping.py` with one addition: `build()` now also
accepts a plain list spec (each item built recursively), needed for wire shapes a REST body
never has but Odoo's JSON-RPC args do — e.g. a search domain `[["name", "=", "ANVIL"]]` or a
many2many write tuple `[(6, 0, [9])]`. A JSON list can't itself distinguish a Python tuple
from a list; the engine doesn't need to — Odoo's JSON-RPC layer accepts a list wire shape.

A mapping rule is an object with one of these keys:

- ``from``: copy a value by dotted path, e.g. ``"unit_price.amount"``
- ``const``: a fixed value
- ``template``: a string with ``{placeholders}``
- ``each`` + ``map``: repeat ``map`` for every item of a list, e.g. order lines

Optional keys on a rule: ``default``, ``required``, ``value_map``, ``multiply``,
``format`` (``text``, ``number``, ``upper``, ``sap_date``) and ``max_length``.

- ``unset``: (any truthy value) always produces ``MISSING`` — BE-08's ``unset`` transform,
  for a field the document explicitly never sends (as opposed to one that just has no rule
  at all, which the UI would show as not mapped rather than mapped-to-nothing).
- ``cases``: a list of ``{"when": {path: [allowed, ...]}, "then": <spec>}``, checked in
  order against *this* rule's own resolved scope (same ``when`` shape ``status.py`` uses —
  every named path's value, lower-cased and stripped, must be one of its allowed values,
  also lower-cased/stripped); the first match's ``then`` is built and returned. An optional
  ``otherwise`` key is a fallback ``<spec>`` built when nothing matches; with no
  ``otherwise`` and no match, the value is ``MISSING`` (dropped, same as any other optional
  value with no data) — this is the engine's BE-08 ``condition`` transform.

Missing-value policy: with no value (and no ``default``/``required``, see below), a
``missing`` key names what to do instead of silently dropping the field — BE-08's
``leave_empty | hold | use_connection_setting`` (dropping *is* ``leave_empty``, so it needs
no key at all). ``"hold"`` raises `HoldForReview` (non-terminal: the order is left to retry,
not rejected — a human is expected to fix the connection setting or the source data, not
have the order bounce). ``"use_connection_setting"`` reads ``settings.<missing_setting>``
instead. ``missing`` is mutually exclusive with ``default``/``required`` — a rule's own
business is to resolve a value one way, not several; the document service's ``schema``
check enforces this at authoring time, not here.

A value resolved live against the ERP (an item id, a tax code) is not a mapping-rule
concern — it's a `domain.models.Resolution`, run per order line before the mapping runs,
which attaches the resolved value directly onto the line. A rule just reads it with an
ordinary ``from``.

This module always raises `MappingError` on a problem — there is no preview/dry-run mode
here (unlike the POC, which also fed a UI). A mapping problem on a real order is always a
reason to stop and raise, so `Scope` carries no ``issues`` list.
"""

from __future__ import annotations

import re
import urllib.parse
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

RULE_KEYS = frozenset({"from", "const", "template", "each", "cases", "unset"})
MISSING: Any = object()

_PLACEHOLDER = re.compile(r"\{([A-Za-z0-9_.]+)(?:\|(raw|url|odata|sql|int))?\}")


class MappingError(ValueError):
    """A value could not be produced. Always terminal — see `errors.py`: a broken profile
    or an order that doesn't fit it must reject that one order, not retry it forever, and
    never silently drop the field."""


class HoldForReview(Exception):
    """A field's ``missing: "hold"`` policy fired: unlike `MappingError`, this is NOT
    terminal — `engine_adapter._terminal()` reads `.terminal` off a non-`MappingError`
    exception, same as a transient HTTP error, so the order keeps retrying instead of being
    rejected outright. There is no "paused, waiting on a human" lane in this codebase yet
    (BE-08 report); retrying is the closest honest behavior until one exists."""

    terminal = False


def is_rule(spec: Any) -> bool:
    return isinstance(spec, dict) and bool(RULE_KEYS & spec.keys())


class Scope:
    """Layers of data searched in order: the current item first, then its parents."""

    def __init__(self, layers: list[dict[str, Any]]) -> None:
        self.layers = layers

    def child(self, layer: dict[str, Any]) -> Scope:
        return Scope([layer, *self.layers])

    def with_value(self, name: str, value: Any) -> Scope:
        """A new scope with one extra named value visible to every layer search (used to
        make a step's `save_as` result available to later steps)."""
        return self.child({name: value})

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
        elif isinstance(current, list) and part.lstrip("-").isdigit():
            index = int(part)
            if -len(current) <= index < len(current):
                current = current[index]
            else:
                return MISSING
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
        # A non-empty object spec that resolves to nothing (every key inside it was an
        # optional value with no data, e.g. `{"id": {"from": "unit_id"}}` when no unit
        # resolved) is itself missing, not an empty object — so the parent omits it the
        # same way it would omit a plain missing scalar (NetSuite's `units`/`taxCode`,
        # sent only when something actually resolved).
        return MISSING if (spec and not out) else out
    if isinstance(spec, list):
        # A list literal's positions are fixed (e.g. Odoo's many2many tuple `[6, 0, [...]]`
        # or a search-domain clause): one missing position can't just be dropped without
        # changing what the list means, so a `MISSING` item makes the whole list `MISSING`
        # too (the parent then omits the key, same as any other optional value).
        items = [build(item, scope, f"{target}[{index}]") for index, item in enumerate(spec)]
        return MISSING if any(item is MISSING for item in items) else items
    if isinstance(spec, str | int | float | bool) or spec is None:
        return spec  # a literal value, sent as written
    raise MappingError(f"{target}: expected an object, a list, a value or a rule, got {spec!r}")


def _build_rule(spec: dict[str, Any], scope: Scope, target: str) -> Any:
    if "unset" in spec:
        return MISSING  # BE-08's `unset` transform: the field is never sent, deliberately
    if "cases" in spec:
        return _build_cases(spec, scope, target)
    if "each" in spec:
        items = scope.resolve(spec["each"])
        if not isinstance(items, list):
            raise MappingError(f"{target}: '{spec['each']}' is not a list")
        # Unlike a list literal's fixed positions, each item here comes from a different
        # source row — a `MISSING` one (an optional per-row value absent for that row) is
        # just dropped, not turned into a whole-list omission.
        built = [
            build(spec.get("map", {}), scope.child(item), f"{target}[{index}]")
            for index, item in enumerate(items)
        ]
        return [item for item in built if item is not MISSING]

    if "template" in spec:
        raw: Any = render(spec["template"], scope, "raw", target)
    elif "const" in spec:
        raw = spec["const"]
    else:
        raw = scope.resolve(spec["from"])

    if raw is MISSING or raw is None or raw == "":
        if "default" in spec:
            raw = spec["default"]
        else:
            raw = _missing_fallback(spec, scope, target)
            if raw is MISSING:
                return MISSING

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


def _missing_fallback(spec: dict[str, Any], scope: Scope, target: str) -> Any:
    """What to do about a value that resolved to nothing and has no ``default``: ``required``
    (unchanged, pre-BE-08 behavior) or a ``missing`` policy. Returns ``MISSING`` for
    ``leave_empty`` (the old, implicit behavior — dropping the field)."""
    if spec.get("required", False):
        raise MappingError(f"{target}: required value '{spec.get('from', 'cases')}' is missing")
    policy = spec.get("missing")
    if policy is None:
        return MISSING
    if policy == "hold":
        raise HoldForReview(f"{target}: holding for review — value is missing")
    if policy == "use_connection_setting":
        key = spec.get("missing_setting")
        value = scope.resolve(f"settings.{key}")
        if value is MISSING or value is None or value == "":
            raise MappingError(f"{target}: connection setting '{key}' is not configured")
        return value
    if policy == "leave_empty":
        return MISSING
    raise MappingError(f"{target}: unknown missing policy '{policy}'")


def _build_cases(spec: dict[str, Any], scope: Scope, target: str) -> Any:
    """BE-08's ``condition`` transform: ``cases`` is a list of ``{"when": ..., "then":
    ...}``, checked in order (first match wins, same convention as `status.py`'s rules)."""
    for index, case in enumerate(spec["cases"]):
        if _matches_when(case.get("when", {}), scope):
            return build(case.get("then"), scope, f"{target}.cases[{index}]")
    if "otherwise" in spec:
        return build(spec["otherwise"], scope, f"{target}.otherwise")
    return _missing_fallback(spec, scope, target)


def _matches_when(when: dict[str, list[str]], scope: Scope) -> bool:
    for path, allowed in when.items():
        value = scope.resolve(path)
        text = "" if value is MISSING or value is None else str(value)
        if text.strip().lower() not in {str(v).strip().lower() for v in allowed}:
            return False
    return True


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
    if fmt == "integer":
        return _as_int(value, target)
    if fmt == "digits":
        _as_int(value, target)  # validated, but sent as the original string (NetSuite's shape)
        return str(value)
    raise MappingError(f"{target}: unknown format '{fmt}'")


def _as_int(value: Any, target: str) -> int:
    try:
        return int(str(value))
    except (TypeError, ValueError) as exc:
        raise MappingError(f"{target}: '{value}' is not a whole number") from exc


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
    ``url`` percent-encodes, ``odata`` and ``sql`` double single quotes, ``int`` validates a
    bare integer (for a SQL/OData numeric literal spliced in unquoted — a query built by
    string interpolation must never let an uncontrolled, unquoted value through)."""

    def replace(match: re.Match[str]) -> str:
        name, chosen = match.group(1), match.group(2) or default_filter
        value = scope.resolve(name)
        if value is MISSING or value is None or value == "":
            raise MappingError(f"{target}: placeholder {{{name}}} has no value")
        text = str(value)
        if chosen == "url":
            return urllib.parse.quote(text, safe="")
        if chosen in ("odata", "sql"):
            return text.replace("'", "''")
        if chosen == "int":
            try:
                return str(int(text))
            except ValueError as exc:
                raise MappingError(f"{target}: '{text}' is not a whole number") from exc
        return text

    return _PLACEHOLDER.sub(replace, template)


def split_template(template: str) -> list[tuple[str, str | None]]:
    """``"/orders/{id}?x"`` -> ``[("/orders/", None), ("{id}", "id"), ("?x", None)]`` — the
    literal/placeholder segments `render` fills, exposed for a caller (BE-18's preview) that
    needs to say where each part of a rendered string came from, not just its final text."""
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
