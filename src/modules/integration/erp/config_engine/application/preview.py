"""BE-18: dry-run and Request-Tester previews — "what the engine would build", never sent.

Ported from `poc/backend/app/engine/preview.py` (the "raises on a real problem" dry run)
and `poc/backend/app/engine/live.py` (per-field origin tagging), re-targeted at the real
`Step`-list `Profile` and kept here rather than in `poc/`, which is slated for deletion
(BE-15) — the POC had one flat `Operation` per name and no live line resolution, so neither
file maps onto this engine 1:1 (see the BE-18 report for the judgment calls).

`prepare_step` (executor.py) stays STRICT and is reused unchanged for the static checks a
dry run can make without the network (order shape, required fields, formats). Everything
else here is LENIENT at the leaf level: a value a live ERP would normally resolve
(`Profile.line_resolutions`'s own query results — `item_id`, a tax code — never reach
`Scope` before go-live, since that query needs a real, saved connection) is shown as a
placeholder rather than aborting the whole preview. `preview_build`/`preview_render` catch
a failure per leaf/template placeholder and substitute one, instead of raising past it.
"""

from __future__ import annotations

import json
import urllib.parse
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..domain.mapping import (
    MISSING,
    HoldForReview,
    MappingError,
    Scope,
    build,
    is_rule,
    render,
    split_template,
)

if TYPE_CHECKING:
    from ..domain.models import Profile, RequiredField, Step

_LENIENT_EXC = (MappingError, HoldForReview)

# The Request Tester's fixed vocabulary (ui/src/data/tester/types.ts's `RequestOrigin`) —
# every leaf's origin is mapped onto one of these four, never a fifth category, so the UI
# needs no changes to render BE-18's real requests the same way it rendered its fixtures.
Origin = str  # "connection" | "setup" | "order" | "secret"


def _origin_of(name: str) -> Origin:
    if name == "base_url" or name.startswith("settings."):
        return "connection"
    if name == "today":
        return "setup"
    if name == "auth":
        return "secret"
    return "order"  # order.<field>, erp_order_id, a resolution output, ...


def preview_render(
    template: str, scope: Scope, default_filter: str, target: str, issues: list[str]
) -> str:
    try:
        return render(template, scope, default_filter, target)
    except _LENIENT_EXC as exc:
        issues.append(str(exc))
        return f"\u2039missing: {target}\u203a"


def _preview_template(template: str, scope: Scope, issues: list[str]) -> str:
    """Fills a `template` rule (e.g. NetSuite's SuiteQL "q" string) placeholder by
    placeholder, keeping its literal text — the same approach `_url_segments` uses for
    the URL, as opposed to `build()`'s all-or-nothing `render()`. `text` (not a
    `name`-only reconstruction) carries each placeholder's own filter too — `split_
    template` returns the whole original match (e.g. "{erp_order_id|int}"), and
    rebuilding just "{erp_order_id}" would silently drop it."""
    return "".join(
        text if name is None else preview_render(text, scope, "raw", name, issues)
        for text, name in split_template(template)
    )


def preview_build(
    spec: Any,
    scope: Scope,
    target: str,
    issues: list[str],
    resolution_names: frozenset[str] = frozenset(),
) -> Any:
    """Same recursion `mapping.build` uses, except a rule leaf that fails is caught and
    turned into a placeholder instead of propagating. A leaf that reads straight from a
    `Resolution`'s own output (`resolution_names`) is shown as a live-lookup placeholder
    with no issue raised — a draft/preview genuinely cannot run that query (no saved,
    live connection yet), so this is expected, not a problem to report."""
    if is_rule(spec):
        source = spec.get("from")
        is_lookup_field = isinstance(source, str) and source in resolution_names
        if is_lookup_field and scope.resolve(source) is MISSING:
            return f"\u2039looked up live in the ERP: {source}\u203a"
        try:
            # `build()` first, always — it applies `value_map`/`multiply`/`format`/
            # `max_length` after rendering a `template`, which a preview must match
            # exactly when nothing is actually missing.
            return build(spec, scope, target)
        except _LENIENT_EXC as exc:
            issues.append(str(exc))
            if "template" in spec:
                # Per-placeholder, like `_url_segments` — a SuiteQL "q" string with one
                # missing field must keep its literal SQL text, not disappear entirely
                # behind one opaque "missing" placeholder for the whole query. Only a
                # fallback for the field(s) that actually failed inside `build()`, not
                # the normal path — a throwaway issues list, since `issues` just got the
                # real one above.
                return _preview_template(str(spec["template"]), scope, [])
            return f"\u2039missing: {target}\u203a"
    if isinstance(spec, dict):
        out: dict[str, Any] = {}
        for key, child in spec.items():
            value = preview_build(child, scope, f"{target}.{key}", issues, resolution_names)
            if value is not MISSING:
                out[key] = value
        return MISSING if (spec and not out) else out
    if isinstance(spec, list):
        return [
            preview_build(item, scope, f"{target}[{i}]", issues, resolution_names)
            for i, item in enumerate(spec)
        ]
    return spec  # a literal value, shown as written


def _leaf_origin(spec: Any) -> Origin:
    if not is_rule(spec):
        return "setup"
    if "from" in spec:
        return _origin_of(str(spec["from"]))
    if "template" in spec:
        names = [n for _, n in split_template(str(spec["template"])) if n]
        return _origin_of(names[0]) if names else "setup"
    if "cases" in spec:
        return "order"  # decided by an order-scoped field; good enough for display
    return "setup"  # const/unset/anything else is baked into the profile


def _field_rows(
    spec: Any,
    scope: Scope,
    prefix: str,
    issues: list[str],
    resolution_names: frozenset[str],
) -> list[PreviewField]:
    """Walks a body/args spec AND the scope together (unlike `preview_build`, which only
    returns the built value) so every leaf's displayed value and its origin line up — the
    same dotted/indexed path BE-17's `technical_name` convention uses. ``each`` resolves
    the real list and, when the sample order actually has at least one line, shows ITS
    first item's real fields (`[0].<path>`) rather than only the static per-item shape —
    this is the one place preview intentionally looks past the first order line, matching
    the Request Tester's own "first few fields" convention."""
    if is_rule(spec) and "each" in spec:
        items = scope.resolve(spec["each"])
        if isinstance(items, list) and items:
            return _field_rows(
                spec.get("map", {}), scope.child(items[0]), f"{prefix}[0]", issues, resolution_names
            )
        return [
            PreviewField(
                f"{prefix}[].{path}" if path else f"{prefix}[]", "\u2039no lines\u203a", origin
            )
            for path, origin in _static_shape(spec.get("map", {}))
        ]
    if is_rule(spec):
        value = preview_build(spec, scope, prefix, issues, resolution_names)
        if value is MISSING:
            return []
        return [PreviewField(prefix, _display(value), _leaf_origin(spec))]
    if isinstance(spec, dict):
        out: list[PreviewField] = []
        for key, child in spec.items():
            path = f"{prefix}.{key}" if prefix else key
            out += _field_rows(child, scope, path, issues, resolution_names)
        return out
    if isinstance(spec, list):
        out = []
        for i, child in enumerate(spec):
            out += _field_rows(child, scope, f"{prefix}[{i}]", issues, resolution_names)
        return out
    return [PreviewField(prefix, _display(spec), "setup")]  # a literal baked into the profile


def _static_shape(spec: Any, prefix: str = "") -> list[tuple[str, Origin]]:
    """(path, origin) for every leaf of a per-item mapping shape, with no scope at all —
    the fallback when there is no sample line to show a real value for."""
    if is_rule(spec) and "each" in spec:
        return [
            (f"{prefix}[].{path}" if path else f"{prefix}[]", origin)
            for path, origin in _static_shape(spec.get("map", {}))
        ]
    if is_rule(spec):
        return [(prefix, _leaf_origin(spec))]
    if isinstance(spec, dict):
        out: list[tuple[str, Origin]] = []
        for key, child in spec.items():
            out += _static_shape(child, f"{prefix}.{key}" if prefix else key)
        return out
    if isinstance(spec, list):
        out = []
        for i, child in enumerate(spec):
            out += _static_shape(child, f"{prefix}[{i}]")
        return out
    return [(prefix, "setup")]


@dataclass(frozen=True)
class PreviewField:
    path: str
    value: str
    origin: Origin


@dataclass(frozen=True)
class UrlSegment:
    text: str
    origin: Origin
    missing: bool = False


@dataclass(frozen=True)
class StepPreview:
    step_name: str
    method: str  # always "POST" for a JSON_RPC step — every call is `POST {base}/jsonrpc`
    url_segments: list[UrlSegment]
    url: str
    fields: list[PreviewField]  # body (REST/OData) or args (JSON_RPC) leaves
    headers: list[PreviewField]
    body: Any = None  # the real nested request body/args — what "Copy as cURL" must send
    issues: list[str] = field(default_factory=list)


def _header_fields(profile: Profile) -> list[PreviewField]:
    fields_ = [PreviewField("Accept", "application/json", "setup")]
    if profile.auth.default != "NONE":
        fields_.append(PreviewField("Authorization", "", "secret"))
    return fields_


def _url_segments(
    step: Step, scope: Scope, base_url: str, issues: list[str]
) -> tuple[list[UrlSegment], str]:
    segments: list[UrlSegment] = []
    base = base_url.rstrip("/")
    if base:
        segments.append(UrlSegment(base, "connection"))
    else:
        segments.append(UrlSegment("\u2039missing: base url\u203a", "connection", missing=True))
    for text, name in split_template(step.path):
        if name is None:
            segments.append(UrlSegment(text, "setup"))
        else:
            # `target=name` (the placeholder, e.g. "erp_order_id"), not `step.name` — a
            # missing value must say what's missing, not which step it's missing from.
            # `text` (not a `name`-only reconstruction) carries the placeholder's own
            # filter too, e.g. "{erp_order_id|int}" — `split_template` returns the whole
            # original match, and rebuilding just "{erp_order_id}" would drop it.
            value = preview_render(text, scope, "url", name, issues)
            segments.append(UrlSegment(value, _origin_of(name), missing="\u2039" in value))
    first = True
    for key, template in step.query.items():
        segments.append(UrlSegment("?" if first else "&", "setup"))
        first = False
        segments.append(UrlSegment(f"{urllib.parse.quote(key, safe='$')}=", "setup"))
        for text, name in split_template(template):
            if name is None:
                segments.append(UrlSegment(urllib.parse.quote(text, safe=",'$()"), "setup"))
            else:
                target = f"{step.name}.query.{key}"
                value = preview_render(text, scope, "raw", target, issues)
                encoded = value if "\u2039" in value else urllib.parse.quote(value, safe=",'$()")
                segments.append(UrlSegment(encoded, _origin_of(name), missing="\u2039" in value))
    return segments, "".join(s.text for s in segments)


def preview_step(
    profile: Profile,
    step: Step,
    scope: Scope,
    *,
    base_url: str,
    resolution_names: frozenset[str] = frozenset(),
) -> StepPreview:
    """Lenient, never-raising counterpart to `executor.prepare_step`, with every leaf
    tagged by where its value came from — the Request Tester's own display shape."""
    issues: list[str] = []
    if profile.api_style == "JSON_RPC":
        # There's no literal request path — every call is `POST {base}/jsonrpc`, the model
        # and action travel in the body, not the URL (`OdooJsonRpcSender._jsonrpc`).
        base = base_url.rstrip("/")
        url_segments = [
            UrlSegment(base, "connection")
            if base
            else UrlSegment("\u2039missing: base url\u203a", "connection", missing=True),
            UrlSegment("/jsonrpc", "setup"),
        ]
        database = scope.resolve("settings.database") or ""
        secret_placeholder = "\u2022\u2022\u2022\u2022\u2022\u2022"
        args_spec = step.args if step.args is not None else []
        if step.rpc_model is None:
            # `test_connection`: the real call is `common.authenticate`, not
            # `object.execute_kw` — there's no model/action, just a login attempt.
            service, rpc_method = "common", "authenticate"
            username = scope.resolve("settings.username") or ""
            rpc_args: list[Any] = [database, username, secret_placeholder, {}]
            fields_ = [PreviewField("model", "", "setup"), PreviewField("action", "", "setup")]
        else:
            service, rpc_method = "object", "execute_kw"
            # A throwaway issues list: `_field_rows` below walks the same spec and already
            # records the real ones; this call exists only to build the nested value.
            built_args = preview_build(args_spec, scope, step.name, [], resolution_names)
            rpc_args = [
                database,
                "\u2039uid: resolved at sign-in\u203a",
                secret_placeholder,
                step.rpc_model,
                step.rpc_action,
                *built_args,
            ]
            fields_ = [
                PreviewField("model", step.rpc_model, "setup"),
                PreviewField("action", step.rpc_action, "setup"),
                *_field_rows(args_spec, scope, "", issues, resolution_names),
            ]
        body = {
            "jsonrpc": "2.0",
            "method": "call",
            "params": {"service": service, "method": rpc_method, "args": rpc_args},
            "id": 1,
        }
        headers = [PreviewField("Content-Type", "application/json", "setup")]
        return StepPreview(
            step_name=step.name,
            method="POST",
            url_segments=url_segments,
            url="".join(s.text for s in url_segments),
            fields=fields_,
            headers=headers,
            body=body,
            issues=issues,
        )
    url_segments, url = _url_segments(step, scope, base_url, issues)
    headers = [
        PreviewField(
            k,
            v if (v := preview_render(t, scope, "raw", f"{step.name}.headers.{k}", issues)) else "",
            "secret" if k.lower() == "authorization" else "setup",
        )
        for k, t in step.headers.items()
    ] + _header_fields(profile)
    fields_ = (
        _field_rows(step.body, scope, "", issues, resolution_names) if step.body is not None else []
    )
    # A throwaway issues list: `_field_rows` above walks the same spec and already
    # records the real ones; this call exists only to build the nested value.
    body = (
        preview_build(step.body, scope, step.name, [], resolution_names)
        if step.body is not None
        else None
    )
    return StepPreview(
        step_name=step.name,
        method=step.method,
        url_segments=url_segments,
        url=url,
        fields=fields_,
        headers=headers,
        body=body,
        issues=issues,
    )


def _display(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value)


def pick_main_step(profile: Profile, operation: str) -> Step | None:
    """BE-18 judgment call: a multi-step operation (idempotency check, resolve, create) is
    previewed one step at a time by `preview_operation`; the UI shows only one of them per
    operation. The step named ``create`` (every `submit`) is the interesting one.
    `cancel`'s real work is its LAST step (NetSuite: its only step; Odoo: `do_cancel`,
    after a `find` step) — it genuinely depends on the previous step's live result, same
    as a resolution, so it's shown as a placeholder rather than previewed for real.
    Every other (read) operation uses its FIRST step: a later step in a multi-step read
    (NetSuite's `fetch_partner_orders`/`fetch_shipments`/`fetch_invoices`, Odoo's
    `fetch_partner_orders`/`fetch_shipments`/`fetch_invoices`) has `each: primary.records`
    — it can only run against the first step's live response, so it can never be built,
    previewed or shown without one."""
    steps = profile.operations.get(operation)
    if not steps:
        return None
    create = next((s for s in steps if s.name == "create"), None)
    if create is not None:
        return create
    return steps[-1] if operation == "cancel" else steps[0]


def preview_operation(
    profile: Profile,
    operation: str,
    scope: Scope,
    *,
    base_url: str,
    resolution_names: frozenset[str] = frozenset(),
) -> StepPreview | None:
    """The Request Tester's own entry point: any operation, lenient, no network."""
    step = pick_main_step(profile, operation)
    if step is None:
        return None
    return preview_step(profile, step, scope, base_url=base_url, resolution_names=resolution_names)


# ---------- Dry run (Connect wizard, BE-18 AC1) ----------


@dataclass(frozen=True)
class DryRunCheck:
    label: str
    outcome: str  # "passed" | "warning" | "failed"


@dataclass(frozen=True)
class DryRunPreview:
    checks: list[DryRunCheck]
    fields: list[PreviewField]
    step: StepPreview | None


def check_required_fields(profile: Profile, order_payload: dict[str, Any]) -> None:
    """Ported from `engine_adapter._check_required` — the same static, no-network check a
    real `submit()` runs before any live line resolution. Shared so the dry run reports
    exactly the same problem a real send would."""
    for req in profile.require_before_submit:
        _check_one_required(req, order_payload)


def _check_one_required(req: RequiredField, order_payload: dict[str, Any]) -> None:
    raw = order_payload.get(req.name)
    if raw in (None, ""):
        raise MappingError(req.missing_message)
    if req.format == "integer":
        try:
            int(str(raw))
        except ValueError as exc:
            message = req.invalid_message or f"{req.name} {{value}} is invalid"
            raise MappingError(message.replace("{value}", repr(raw))) from exc


def dry_run_submit(
    profile: Profile, order_payload: dict[str, Any], scope: Scope, *, base_url: str
) -> DryRunPreview:
    """No network at all (unlike a real `submit()`, which runs the idempotency check and
    line resolution live) — see the module docstring for why a resolution's own output is
    shown as a placeholder rather than attempted for real."""
    if "submit" in profile.unsupported:
        return DryRunPreview(
            checks=[DryRunCheck(profile.unsupported["submit"], "failed")], fields=[], step=None
        )
    step = pick_main_step(profile, "submit")
    if step is None:
        return DryRunPreview(
            checks=[DryRunCheck("This ERP type has no submit request configured.", "failed")],
            fields=[],
            step=None,
        )
    checks: list[DryRunCheck] = []
    if "find_existing" in profile.operations:
        checks.append(
            DryRunCheck("We check the order isn't already in the ERP before sending.", "passed")
        )
    if profile.line_resolutions:
        checks.append(
            DryRunCheck(
                "Product, unit and tax codes are looked up in the live ERP right before "
                "sending \u2014 shown below as placeholders until this connection is live.",
                "passed",
            )
        )
    try:
        check_required_fields(profile, order_payload)
    except MappingError as exc:
        checks.append(DryRunCheck(str(exc), "failed"))
        return DryRunPreview(checks=checks, fields=[], step=None)
    resolution_names = frozenset(r.name for r in profile.line_resolutions)
    step_preview = preview_step(
        profile, step, scope, base_url=base_url, resolution_names=resolution_names
    )
    for issue in step_preview.issues:
        checks.append(DryRunCheck(issue, "failed"))
    checks.append(
        DryRunCheck(
            "The order is ready to send."
            if not step_preview.issues
            else "The order would be held until these are fixed.",
            "passed" if not step_preview.issues else "failed",
        )
    )
    return DryRunPreview(checks=checks, fields=step_preview.fields, step=step_preview)
