"""Dry run and status test: what the engine would do with a configuration. Nothing is sent.

- ``build_request``: the exact submit request an order produces for one instance.
- ``mapping_rows``: one readable row per mapped field, with the value it produced.
- ``map_status``: which status rule matches a set of ERP status values.
"""

from __future__ import annotations

from typing import Any

import httpx

from .mapping import MISSING, MappingError, Scope, build, is_rule, render
from .merge import effective_profile
from .models import Instance, Operation, Profile

AUTH_SHOWN_AS = {
    "NONE": None,
    "BASIC": "Basic •••• (from the user name setting and the stored password)",
    "BEARER_TOKEN": "Bearer •••• (the stored token)",
    "OAUTH2_CLIENT_CREDENTIALS": "Bearer •••• (token fetched from the token URL)",
    "OAUTH1_HMAC_SHA256": 'OAuth realm="…", oauth_signature="••••" (signed per request)',
}


def _setting(profile: Profile, instance: Instance, key: str) -> Any:
    value = instance.settings.get(key)
    if value not in (None, ""):
        return value
    spec = profile.instance_settings.get(key)
    return spec.default if spec is not None else None


def _scope(profile: Profile, instance: Instance, order: dict[str, Any], today: str) -> Scope:
    settings = {k: _setting(profile, instance, k) for k in profile.instance_settings}
    settings.update(instance.settings)
    return Scope([order, {"settings": settings, "today": today}], instance.lookups)


def _query(profile: Profile, instance: Instance, op: Operation, scope: Scope) -> dict[str, str]:
    query = {k: render(v, scope, "raw", f"query.{k}") for k, v in op.query.items()}
    for key, spec in profile.instance_settings.items():
        value = _setting(profile, instance, key)
        if spec.query_param and value not in (None, ""):
            query[spec.query_param] = str(value)
    return query


def build_request(
    profile: Profile,
    instance: Instance,
    order: dict[str, Any],
    *,
    operation: str = "submit",
    today: str = "2025-03-04",
) -> dict[str, Any]:
    """The request the engine would send. Raises ``MappingError`` with the field name when
    the order cannot be mapped (e.g. an unknown product)."""
    effective = effective_profile(profile, instance)
    op = effective.operations[operation]
    scope = _scope(effective, instance, order, today)
    path = render(op.path, scope, "url", "path")
    query = _query(effective, instance, op, scope)
    headers = {"Accept": "application/json"}
    headers.update({k: render(v, scope, "raw", f"headers.{k}") for k, v in op.headers.items()})
    body = build(op.body, scope) if op.body is not None else None
    if body is not None:
        headers["Content-Type"] = "application/json"
    shown_auth = AUTH_SHOWN_AS[instance.auth_method]
    if shown_auth:
        headers["Authorization"] = shown_auth
    steps = []
    if effective.api_style == "SAP_ODATA_V2" and op.method != "GET":
        steps.append(
            "Fetch a CSRF token first (x-csrf-token: Fetch), then send it with this request"
        )
    if "find_existing" in effective.operations and operation == "submit":
        steps.append("Run the duplicate check (find_existing) before creating")
    url = str(httpx.URL(instance.base_url.rstrip("/") + path, params=query))
    order_id_spec = op.extract.get("erp_order_id")
    return {
        "method": op.method,
        "url": url,
        "headers": headers,
        "body": body,
        "steps_before": steps,
        "erp_order_id_from": order_id_spec
        if order_id_spec is None or isinstance(order_id_spec, str)
        else order_id_spec.model_dump(exclude_none=True),
    }


def _describe(rule: dict[str, Any]) -> tuple[str, list[str]]:
    if "const" in rule:
        source = f"fixed value {rule['const']!r}"
    elif "template" in rule:
        source = f"template {rule['template']!r}"
    else:
        source = str(rule["from"])
    how: list[str] = []
    if "default" in rule:
        how.append(f"default {rule['default']!r}")
    if rule.get("required"):
        how.append("required")
    if "lookup" in rule:
        how.append(f"look up in '{rule['lookup']}'")
    if "value_map" in rule:
        pairs = ", ".join(f"{k} → {v}" for k, v in rule["value_map"].items())
        how.append(f"value map ({pairs})")
    if "multiply" in rule:
        how.append(f"× {rule['multiply']}")
    if "format" in rule:
        how.append(f"format {rule['format']}")
    if "max_length" in rule:
        how.append(f"max {rule['max_length']} characters")
    return source, how


def _leaf_paths(spec: Any, prefix: str = "") -> list[tuple[str, Any]]:
    """(target path, rule or literal) for every leaf. List items show as ``name[]``."""
    out: list[tuple[str, Any]] = []
    if is_rule(spec) and "each" in spec:
        for path, child in _leaf_paths(spec.get("map", {}), ""):
            out.append((f"{prefix}[].{path}" if path else f"{prefix}[]", child))
        return out
    if isinstance(spec, dict) and not is_rule(spec):
        for key, child in spec.items():
            out += _leaf_paths(child, f"{prefix}.{key}" if prefix else key)
        return out
    return [(prefix, spec)]


def _values_at(data: Any, path: str) -> list[Any]:
    current: list[Any] = [data]
    for part in path.split("."):
        nxt: list[Any] = []
        is_list = part.endswith("[]")
        key = part[:-2] if is_list else part
        for item in current:
            if not isinstance(item, dict) or key not in item:
                continue
            value = item[key]
            if is_list and isinstance(value, list):
                nxt.extend(value)
            else:
                nxt.append(value)
        current = nxt
    return current


def mapping_rows(
    profile: Profile, instance: Instance, body: dict[str, Any] | None, operation: str = "submit"
) -> list[dict[str, Any]]:
    """One row per field the request body sets, marked Standard or Overridden."""
    effective = effective_profile(profile, instance)
    spec = effective.operations[operation].body or {}
    override_body = instance.override.get("operations", {}).get(operation, {}).get("body") or {}
    overridden = {path for path, _ in _leaf_paths(override_body)}
    removed = sorted(path for path, rule in _leaf_paths(override_body) if rule is None)
    rows = []
    for path, rule in _leaf_paths(spec):
        if is_rule(rule):
            source, how = _describe(rule)
        else:
            source, how = f"fixed value {rule!r}", []
        values = _values_at(body, path) if body is not None else []
        rows.append(
            {
                "target": path,
                "source": source,
                "how": how,
                "values": values,
                "origin": "Overridden" if path in overridden else "Standard",
            }
        )
    for path in removed:
        rows.append(
            {
                "target": path,
                "source": "—",
                "how": ["not sent for this instance"],
                "values": [],
                "origin": "Removed",
            }
        )
    return rows


def map_status(profile: Profile, instance: Instance, fields: dict[str, Any]) -> dict[str, Any]:
    """First rule whose every condition matches wins. Case and spaces are ignored."""
    effective = effective_profile(profile, instance)
    clean = {k: str(v if v is not None else "").strip().lower() for k, v in fields.items()}
    for number, rule in enumerate(effective.status_rules, start=1):
        if all(
            clean.get(name, "") in {v.strip().lower() for v in allowed}
            for name, allowed in rule.when.items()
        ):
            return {
                "status": rule.then,
                "rule_number": number,
                "origin": rule.origin,
                "when": rule.when,
            }
    return {"status": "NO_CHANGE", "rule_number": None, "origin": None, "when": None}


def status_inputs(profile: Profile, instance: Instance) -> list[str]:
    """The ERP values the status rules read, i.e. what fetch_status extracts."""
    effective = effective_profile(profile, instance)
    return list(effective.operations["fetch_status"].extract)


__all__ = [
    "MISSING",
    "MappingError",
    "build_request",
    "map_status",
    "mapping_rows",
    "status_inputs",
]
