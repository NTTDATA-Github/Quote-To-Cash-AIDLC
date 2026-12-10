"""Live preview: the request an operation would produce, built while the operator types.

Unlike ``preview.build_request`` this never fails. Missing or invalid input becomes a visible
marker (``‹missing: settings.sales_org›``) plus an entry in ``issues``. Every part of the URL and
every body field records where its value came from, so the UI can highlight what an edited
field changes.

Source names used in the result:

- ``base_url``             the instance's base URL
- ``path``                 fixed text from the ERP type's path
- ``settings.<key>``       an instance setting
- ``order.<field>``        a field of the sample order
- ``erp_order_id``         the ERP order ID returned by Create sales order (a sample here)
- ``today``                the current date
- ``auth``                 the authentication method
- ``lookup:<list>``        a product mapping list
- ``const``                a fixed value in the ERP type
"""

from __future__ import annotations

import urllib.parse
from typing import Any

from .mapping import MISSING, Scope, build, is_rule, render, split_template
from .merge import combine, instance_issues
from .models import Instance, Profile

SAMPLE_ERP_ORDER_ID = "1000123"

_AUTH_HEADER = {
    "NONE": None,
    "BASIC": "Basic ••••  (user name setting + stored password)",
    "BEARER_TOKEN": "Bearer ••••  (stored token)",
    "OAUTH2_CLIENT_CREDENTIALS": "Bearer ••••  (token fetched from the token URL)",
    "OAUTH1_HMAC_SHA256": 'OAuth realm="…", oauth_signature="••••"  (signed per request)',
}


def lenient_instance(data: dict[str, Any], profile: Profile) -> Instance:
    """An Instance built from a half-filled form, without validation."""

    def as_dict(value: Any) -> dict[str, Any]:
        return value if isinstance(value, dict) else {}

    auth = data.get("auth_method")
    return Instance.model_construct(
        instance_id=str(data.get("instance_id") or "new"),
        label=str(data.get("label") or ""),
        erp_type=profile.erp_type,
        base_url=str(data.get("base_url") or ""),
        auth_method=auth if auth in _AUTH_HEADER else profile.auth.default,
        settings={k: v for k, v in as_dict(data.get("settings")).items() if v not in (None, "")},
        lookups={k: as_dict(v) for k, v in as_dict(data.get("lookups")).items()},
        override=as_dict(data.get("override")),
    )


def _source_of(name: str, order: dict[str, Any]) -> str:
    if name.startswith("settings.") or name in ("today", "erp_order_id"):
        return name
    return f"order.{name}"


def _settings(profile: Profile, instance: Instance) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for key, spec in profile.instance_settings.items():
        value = instance.settings.get(key)
        values[key] = value if value not in (None, "") else spec.default
    values.update({k: v for k, v in instance.settings.items() if v not in (None, "")})
    return {k: v for k, v in values.items() if v not in (None, "")}


def _url_parts(
    profile: Profile, instance: Instance, op_path: str, query: dict[str, str], scope: Scope
) -> list[dict[str, str]]:
    parts: list[dict[str, str]] = []
    base = instance.base_url.rstrip("/")
    if base:
        parts.append({"text": base, "source": "base_url"})
    else:
        parts.append({"text": "‹missing: base URL›", "source": "base_url", "missing": "1"})
        scope.issues.append("Base URL is empty")
    for text, name in split_template(op_path):
        if name is None:
            parts.append({"text": text, "source": "path"})
        else:
            value = render(text, scope, "url", "path")
            part = {"text": value, "source": _source_of(name, {})}
            if "‹" in value:
                part["missing"] = "1"
            parts.append(part)

    first = True
    for key, template in query.items():
        parts.append({"text": "?" if first else "&", "source": "path"})
        first = False
        parts.append({"text": f"{urllib.parse.quote(key, safe='$')}=", "source": "path"})
        segments = split_template(template)
        for text, name in segments:
            if name is None:
                parts.append({"text": urllib.parse.quote(text, safe=",'$()"), "source": "path"})
            else:
                value = render(text, scope, "raw", f"query.{key}")
                part = {
                    "text": value if "‹" in value else urllib.parse.quote(value, safe=",'$()"),
                    "source": _source_of(name, {}),
                }
                if "‹" in value:
                    part["missing"] = "1"
                parts.append(part)

    for key, spec in profile.instance_settings.items():
        if not spec.query_param:
            continue
        value = _settings(profile, instance).get(key)
        if value in (None, ""):
            continue  # optional URL parameter left empty: not sent
        parts.append({"text": "?" if first else "&", "source": "path"})
        first = False
        parts.append({"text": f"{spec.query_param}=", "source": f"settings.{key}"})
        parts.append({"text": urllib.parse.quote(str(value), safe=""), "source": f"settings.{key}"})
    return parts


def _body_fields(spec: Any, prefix: str = "") -> list[dict[str, Any]]:
    """One entry per body field: its path (lists as ``name[]``), source and lookup list."""
    out: list[dict[str, Any]] = []
    if is_rule(spec) and "each" in spec:
        for item in _body_fields(spec.get("map", {}), ""):
            item = dict(item)
            item["target"] = f"{prefix}[].{item['target']}" if item["target"] else f"{prefix}[]"
            out.append(item)
        return out
    if isinstance(spec, dict) and not is_rule(spec):
        for key, child in spec.items():
            out += _body_fields(child, f"{prefix}.{key}" if prefix else key)
        return out
    if is_rule(spec):
        if "from" in spec:
            source = _source_of(str(spec["from"]), {})
        elif "template" in spec:
            names = [n for _, n in split_template(str(spec["template"])) if n]
            source = _source_of(names[0], {}) if names else "const"
        else:
            source = "const"
        out.append({"target": prefix, "source": source, "lookup": spec.get("lookup")})
    else:
        out.append({"target": prefix, "source": "const", "lookup": None})
    return out


def settings_usage(profile: Profile) -> dict[str, list[str]]:
    """For each instance setting, every place in the requests where it is used."""
    labels = {
        "find_existing": "Duplicate check",
        "submit": "Create sales order",
        "fetch_status": "Read status",
    }
    usage: dict[str, list[str]] = {key: [] for key in profile.instance_settings}

    def add(key: str, text: str) -> None:
        if text not in usage.setdefault(key, []):
            usage[key].append(text)

    for key, spec in profile.instance_settings.items():
        if spec.query_param:
            add(key, f"every URL: ?{spec.query_param}=…")
        if key == "timeout_seconds":
            add(key, "request timeout")
    for name, op in profile.operations.items():
        label = labels.get(name, name)
        for _, ph in split_template(op.path):
            if ph and ph.startswith("settings."):
                add(ph.removeprefix("settings."), f"{label}: URL path")
        for qkey, template in op.query.items():
            for _, ph in split_template(template):
                if ph and ph.startswith("settings."):
                    add(ph.removeprefix("settings."), f"{label}: URL ?{qkey}=")
        for field in _body_fields(op.body or {}):
            if field["source"].startswith("settings."):
                add(field["source"].removeprefix("settings."), f"{label}: body {field['target']}")
    return usage


def live_request(
    profile: Profile,
    instance_data: dict[str, Any],
    order: dict[str, Any],
    *,
    operation: str = "submit",
    today: str = "2025-03-04",
    sample_lookups: bool = False,
    check_instance: bool = True,
) -> dict[str, Any]:
    """The request ``operation`` would produce for this (possibly half-filled) instance.

    ``sample_lookups`` fills every lookup list with labelled sample codes; the ERP type page
    uses it because no real product mapping exists there yet.
    """
    instance = lenient_instance(instance_data, profile)
    try:
        combined = combine(profile, instance)
    except Exception as exc:  # an override that does not parse yet  # noqa: BLE001
        combined = profile
        override_problem = f"Overrides ignored in this preview: {exc}"
    else:
        override_problem = None
    issues: list[str] = []
    if override_problem:
        issues.append(override_problem)
    if check_instance:
        issues += [i for i in instance_issues(profile, instance) if "lookup list" not in i]

    if operation not in combined.operations:
        return {"operation": operation, "available": False, "issues": issues}
    op = combined.operations[operation]

    lookups = instance.lookups
    if sample_lookups:
        keys = [
            str(line.get("product_key"))
            for line in order.get("lines", [])
            if isinstance(line, dict)
        ]
        lookups = {
            name: {k: f"‹{name} code for {k}›" for k in keys}
            for name in {f["lookup"] for f in _body_fields(op.body or {}) if f["lookup"]}
        }
    scope = Scope(
        [
            order,
            {
                "settings": _settings(combined, instance),
                "today": today,
                "erp_order_id": SAMPLE_ERP_ORDER_ID,
            },
        ],
        lookups,
        issues,
    )

    url_parts = _url_parts(combined, instance, op.path, op.query, scope)
    body = build(op.body, scope) if op.body is not None else None
    if body is MISSING:
        body = {}

    headers = [{"name": "Accept", "value": "application/json", "source": "const"}]
    if body is not None:
        headers.append({"name": "Content-Type", "value": "application/json", "source": "const"})
    auth = _AUTH_HEADER.get(instance.auth_method)
    if auth:
        headers.append({"name": "Authorization", "value": auth, "source": "auth"})
    for name, template in op.headers.items():
        headers.append(
            {
                "name": name,
                "value": render(template, scope, "raw", f"headers.{name}"),
                "source": "path",
            }
        )

    steps = []
    if combined.api_style == "SAP_ODATA_V2" and op.method != "GET":
        steps.append("A CSRF token is fetched first and sent with this request.")
    if operation == "submit" and "find_existing" in combined.operations:
        steps.append("The duplicate check runs before this request.")
    if operation != "submit" and "{erp_order_id" in op.path:
        steps.append(
            "{erp_order_id} is the ID returned by Create sales order "
            f"(sample: {SAMPLE_ERP_ORDER_ID})."
        )

    return {
        "operation": operation,
        "available": True,
        "method": op.method,
        "url_parts": url_parts,
        "url": "".join(p["text"] for p in url_parts),
        "headers": headers,
        "body": body,
        "body_fields": _body_fields(op.body) if op.body is not None else [],
        "reads": {
            k: (v if isinstance(v, str) else v.model_dump(exclude_none=True))
            for k, v in op.extract.items()
        },
        "steps_before": steps,
        "settings_usage": settings_usage(combined),
        "issues": issues,
    }
