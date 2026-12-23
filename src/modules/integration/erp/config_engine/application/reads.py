"""Assembles a list-returning read operation's lines onto each of its records.

Every one of `fetch_partner_orders`/`fetch_shipments`/`fetch_invoices` needs the same two
pieces — a list of records, and each record's lines — but the two real ERPs fetch the lines
differently: NetSuite queries one order's lines at a time (`list_join: "per_item"`); SAP
reads every line in one query and groups them by order (`list_join: "grouped"`), since its
mock (and real OData) has no per-order line endpoint. `Profile.list_join` picks which.

Convention every list-returning operation follows: a step that lists records extracts them
under the fixed key ``"records"`` (a `ListExtract`) — `run_extract` always returns a
``{name: value}`` dict, never a bare list, so there has to be a fixed name to unwrap. The
record-listing step must `save_as: "primary"`; for `"per_item"`, the lines step runs
`each: "primary.records"` (one step invocation per record, each with its own ``"records"``
extract) and must `save_as: "lines"`; for `"grouped"`, the lines step (no `each`) extracts
every line in one query via `ListExtract(group_by="_join_key")` and must `save_as: "lines"`.

``_join_key`` is a separate field from the record's own external id (``erp_order_id``) on
purpose: SAP's join key and external id happen to be the same OData field, but Odoo's lines
must be queried/grouped by the order's internal numeric id while the order's external id is
its ``name`` (e.g. "SO001") — every primary record's `ListExtract.fields` and the lines'
`ListExtract.group_by` both use ``_join_key`` so the two concerns never have to be the same
value.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .executor import run_operation

if TYPE_CHECKING:
    from src.modules.integration.erp.application.ports import ErpTarget

    from ..domain.mapping import Scope
    from ..domain.models import OperationName, Profile
    from .ports import HttpSender, JsonRpcSender


def _records(step_result: Any) -> list[dict[str, Any]]:
    if isinstance(step_result, dict):
        records = step_result.get("records")
        return records if isinstance(records, list) else []
    return step_result if isinstance(step_result, list) else []


def run_list_operation(
    profile: Profile,
    operation: OperationName,
    scope: Scope,
    *,
    sender: HttpSender,
    jsonrpc: JsonRpcSender,
    target: ErpTarget,
    timeout: float,
) -> list[dict[str, Any]]:
    result, saved = run_operation(
        profile, operation, scope, sender=sender, jsonrpc=jsonrpc, target=target, timeout=timeout
    )
    if profile.list_join == "none":
        return _records(result)

    primary = _records(saved.get("primary"))
    if profile.list_join == "per_item":
        # `lines` step used `each: "primary.records"` — one per-record step result, same
        # order as `primary`, each unwrapped through the same "records" convention.
        per_record = saved.get("lines", result)
        per_record = per_record if isinstance(per_record, list) else []
        for record, item_result in zip(primary, per_record, strict=False):
            record["lines"] = _records(item_result)
        return primary

    # "grouped": one row per distinct `_join_key`, each carrying every line for that order
    # under "_group" (built by `ListExtract(group_by="_join_key")`). Each line still
    # carries its own join-key field; drop it, it's not part of the line.
    by_order: dict[Any, list[dict[str, Any]]] = {}
    for group in _records(saved.get("lines", result)):
        rows = group.get("_group") or []
        by_order[group.get("_join_key")] = [
            {k: v for k, v in row.items() if k != "_join_key"} for row in rows
        ]
    for record in primary:
        record["lines"] = by_order.get(record.get("_join_key"), [])
    return primary
