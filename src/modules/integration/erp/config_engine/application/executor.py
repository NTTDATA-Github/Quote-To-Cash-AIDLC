"""Runs one profile operation (its ordered `Step`s) against a live ERP, via the injected
`HttpSender`/`JsonRpcSender` ports — the piece the POC never had (it only ever built a
request to *show*, never sent one)."""

from __future__ import annotations

import urllib.parse
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..domain.errors import ProfileHttpError, classify_status
from ..domain.extract import run_extract
from ..domain.mapping import MISSING, MappingError, Scope, build, render
from .ports import TransportError

if TYPE_CHECKING:
    from src.modules.integration.erp.application.ports import ErpTarget

    from ..domain.models import OperationName, Profile, ReadLookup, Step
    from .ports import HttpSender, JsonRpcSender


@dataclass(frozen=True)
class PreparedStep:
    """One step's request, built but not yet sent — shared by the real sender
    (`_run_step_once`) and BE-18's dry-run/tester preview, so both read exactly the request
    the engine would actually produce. REST/OData: `method`/`url`/`headers`/`body` are set,
    `rpc_model`/`args` are `None`. JSON_RPC: `rpc_model`/`rpc_action`/`args` are set, the
    HTTP fields are empty/`None` — the executor wraps `args` in the JSON-RPC envelope
    itself, so there is no literal "request" URL to show for that api_style."""

    method: str
    url: str
    headers: dict[str, str]
    body: Any
    rpc_model: str | None = None
    rpc_action: str | None = None
    args: Any = None


def prepare_step(profile: Profile, step: Step, scope: Scope, *, base_url: str) -> PreparedStep:
    """Builds one step's request from the profile/step/scope, raising `MappingError` (or
    `HoldForReview`) on a real problem — never sends anything. `base_url` is the target's
    (REST/OData only; JSON_RPC calls `{base_url}/jsonrpc`, left for the caller/sender)."""
    if profile.api_style == "JSON_RPC":
        if step.args is None:
            args: Any = []
        else:
            args = build(step.args, scope, step.name)
            if args is MISSING:
                # Never silently fall back to `[]` — an empty search domain matches every
                # record, which is worse than failing loudly on a value that didn't resolve.
                raise MappingError(f"{step.name}: args resolved to no value")
        return PreparedStep(
            method="",
            url="",
            headers={},
            body=None,
            rpc_model=step.rpc_model,
            rpc_action=step.rpc_action,
            args=args,
        )
    path = render(step.path, scope, "url", step.name) if step.path else ""
    query = {k: render(v, scope, "raw", f"{step.name}.query.{k}") for k, v in step.query.items()}
    headers = {
        k: render(v, scope, "raw", f"{step.name}.headers.{k}") for k, v in step.headers.items()
    }
    body = build(step.body, scope, step.name) if step.body is not None else None
    body = None if body is MISSING else body
    url = base_url.rstrip("/") + path
    if query:
        url = f"{url}?{urllib.parse.urlencode(query)}"
    return PreparedStep(method=step.method, url=url, headers=headers, body=body)


def _non_empty(value: Any) -> bool:
    if isinstance(value, dict):
        return any(_non_empty(v) for v in value.values())
    if isinstance(value, list):
        return len(value) > 0
    return value not in (None, "", MISSING)


def run_operation(
    profile: Profile,
    operation: OperationName,
    scope: Scope,
    *,
    sender: HttpSender,
    jsonrpc: JsonRpcSender,
    target: ErpTarget,
    timeout: float,
) -> tuple[Any, dict[str, Any]]:
    """`(result, saved)`: `result` is the last step's result; `saved` has every step's result
    that named a `save_as`, for a caller that needs more than one step's output (e.g. joining
    a list of records with a separately-fetched list of their lines — see `reads.py`).

    Raises `MappingError`/`ProfileHttpError` (both terminal in spirit — see
    `engine_adapter.py`) or `ProfileHttpError(terminal=False)` for a transient network/HTTP
    failure."""
    if operation in profile.unsupported:
        raise ProfileHttpError(profile.unsupported[operation], terminal=True)
    steps = profile.operations.get(operation)
    if not steps:
        raise ProfileHttpError(
            f"operation '{operation}' is not defined for {profile.erp_type}", terminal=True
        )
    return run_steps(
        profile, steps, scope, sender=sender, jsonrpc=jsonrpc, target=target, timeout=timeout
    )


def run_steps(
    profile: Profile,
    steps: list[Step],
    scope: Scope,
    *,
    sender: HttpSender,
    jsonrpc: JsonRpcSender,
    target: ErpTarget,
    timeout: float,
) -> tuple[Any, dict[str, Any]]:
    """The step-runner loop itself, shared by a named operation (`run_operation`) and a
    per-line `Resolution`'s own little operation (`engine_adapter.py`)."""
    result: Any = {}
    saved: dict[str, Any] = {}
    for step in steps:
        if step.when is not None and not _non_empty(scope.resolve(step.when)):
            continue
        step_result = _run_step(
            profile, step, scope, sender=sender, jsonrpc=jsonrpc, target=target, timeout=timeout
        )
        # BE-07: the "create" step's own resolved request body, surfaced for display
        # ("the exact request, with secrets redacted" — ui/src/data/orders/types.ts's
        # `OrderEvent`'s "sent" kind). Popped off before `save_as`/scope see it, so a later
        # step's `{"from": "created.id"}` reads the same shape as before this existed.
        if (
            step.name == "create"
            and isinstance(step_result, dict)
            and "_raw_request" in step_result
        ):
            saved["_request"] = step_result.pop("_raw_request")
        if step.save_as:
            scope = scope.with_value(step.save_as, step_result)
            saved[step.save_as] = step_result
        result = step_result
    return result, saved


def _run_step(
    profile: Profile,
    step: Step,
    scope: Scope,
    *,
    sender: HttpSender,
    jsonrpc: JsonRpcSender,
    target: ErpTarget,
    timeout: float,
) -> Any:
    if step.each is not None:
        items = scope.resolve(step.each)
        if not isinstance(items, list):
            raise MappingError(f"{step.name}: '{step.each}' is not a list")
        return [
            _run_step_once(
                profile,
                step,
                scope.child(item),
                sender=sender,
                jsonrpc=jsonrpc,
                target=target,
                timeout=timeout,
            )
            for item in items
        ]
    return _run_step_once(
        profile, step, scope, sender=sender, jsonrpc=jsonrpc, target=target, timeout=timeout
    )


def _run_step_once(
    profile: Profile,
    step: Step,
    scope: Scope,
    *,
    sender: HttpSender,
    jsonrpc: JsonRpcSender,
    target: ErpTarget,
    timeout: float,
) -> dict[str, Any]:
    prepared = prepare_step(profile, step, scope, base_url=target.base_url)

    if profile.api_style == "JSON_RPC":
        try:
            raw_body = jsonrpc.call(
                target=target,
                base_url=target.base_url,
                model=prepared.rpc_model,
                action=prepared.rpc_action,
                args=prepared.args,
                timeout=timeout,
            )
        except TransportError as exc:
            raise ProfileHttpError(
                f"cannot reach {profile.name.split(' (')[0]}: {exc}", terminal=False
            ) from exc
        if not raw_body and step.not_found_ok:
            return {}
        extracted = run_extract(step.extract, body=raw_body, headers={}, scope=scope)
        if step.name == "create":
            extracted["_raw_request"] = prepared.args
        return _finish_step(step, extracted, profile, sender, jsonrpc, target, timeout)

    try:
        response = sender.send(
            method=prepared.method,
            url=prepared.url,
            headers=prepared.headers,
            body=prepared.body,
            timeout=timeout,
            target=target,
            auth_method=profile.auth.default,
        )
    except TransportError as exc:
        raise ProfileHttpError(
            f"cannot reach {profile.name.split(' (')[0]}: {exc}", terminal=False
        ) from exc
    if response.status == 404 and step.not_found_ok:
        return {}
    if response.status >= 400:
        raise classify_status(profile.errors, response.status, response.body)
    extracted = run_extract(step.extract, body=response.body, headers=response.headers, scope=scope)
    if step.name == "create":
        extracted["_raw_request"] = prepared.body
    return _finish_step(step, extracted, profile, sender, jsonrpc, target, timeout)


def _finish_step(
    step: Step,
    extracted: dict[str, Any],
    profile: Profile,
    sender: HttpSender,
    jsonrpc: JsonRpcSender,
    target: ErpTarget,
    timeout: float,
) -> dict[str, Any]:
    if step.lookup is not None:
        _apply_lookup(
            step.lookup,
            extracted,
            profile=profile,
            sender=sender,
            jsonrpc=jsonrpc,
            target=target,
            timeout=timeout,
        )
    if step.require is not None and not _non_empty(extracted.get(step.require)):
        raise MappingError(
            step.require_message or f"{step.name}: required value '{step.require}' is missing"
        )
    return extracted


def _apply_lookup(
    lookup: ReadLookup,
    extracted: dict[str, Any],
    *,
    profile: Profile,
    sender: HttpSender,
    jsonrpc: JsonRpcSender,
    target: ErpTarget,
    timeout: float,
) -> None:
    """Mutates `extracted["records"]` in place, setting `lookup.into` on each record from
    one batched query over every distinct `lookup.values_from` value — see `ReadLookup`.

    A `group_by`'d `ListExtract` nests the real per-line rows under each group's `_group`
    (the grouped record itself just mirrors its first row) — resolve and set the value on
    those inner rows too, since that's what `reads.py`'s grouped join actually reads."""
    records = extracted.get("records")
    if not isinstance(records, list) or not records:
        return
    leaves = [
        row
        for record in records
        for row in (record.get("_group") if isinstance(record.get("_group"), list) else [record])
    ]
    distinct = list(
        dict.fromkeys(
            value
            for row in leaves
            if (value := row.get(lookup.values_from)) not in (None, "", MISSING)
        )
    )
    if not distinct:
        return
    scope = Scope([{"ids": distinct}])
    step_result, _saved = run_steps(
        profile,
        lookup.operation,
        scope,
        sender=sender,
        jsonrpc=jsonrpc,
        target=target,
        timeout=timeout,
    )
    rows = step_result.get("records") if isinstance(step_result, dict) else None
    table = {
        row.get("key"): row.get("value")
        for row in (rows or [])
        if isinstance(row, dict) and row.get("key") is not None
    }
    for row in leaves:
        value = table.get(row.get(lookup.values_from))
        if value is not None:
            row[lookup.into] = value
