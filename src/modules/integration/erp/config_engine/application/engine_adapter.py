"""`ConfigEngineAdapter` — one `ErpAdapter` implementation for every config-driven ERP type,
reading its `Profile` from a `ProfileRepository` and executing it via `executor.run_operation`.
Replaces the hand-written `NetSuiteAdapter`/`OdooAdapter`/`SapAdapter` classes; the ERP-specific
knowledge they hard-coded in Python now lives in a `Profile` (`infrastructure/builtin_profiles.py`).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from src.modules.integration.erp.application.ports import (
    ErpInvoice,
    ErpPartnerOrder,
    ErpPartnerOrderLine,
    ErpShipment,
    ErpShipmentLine,
    SubmissionResult,
)

from ..domain.errors import ProfileHttpError
from ..domain.mapping import MISSING, HoldForReview, MappingError, Scope
from .executor import run_operation, run_steps
from .order_lines import normalize_order_lines
from .reads import _records, run_list_operation

if TYPE_CHECKING:
    from src.modules.integration.erp.application.ports import ErpTarget

    from ..domain.models import Profile, Resolution
    from .ports import HttpSender, JsonRpcSender, ProfileRepository


def _terminal(exc: Exception) -> bool:
    return True if isinstance(exc, MappingError) else getattr(exc, "terminal", True)


_SIGN_IN_STATUSES = (401, 403)


def _is_connection_problem(exc: Exception) -> bool:
    """BE-12: whether `exc` says something about *the connection* (unreachable, rejected
    auth, a classified 4xx/5xx) rather than about one order (a bad SKU, a missing field,
    an ERP business-rule rejection). `MappingError` is always about this order/mapping,
    never the connection. A `ProfileHttpError` counts only when it's transient (a network
    bounce, a 5xx) or an auth rejection (401/403) — a terminal, non-auth `ProfileHttpError`
    (Odoo's own validation errors arrive this way, inside an HTTP 200 JSON-RPC envelope,
    `status_code=None`) is an order-level rejection, same as a `MappingError`."""
    return isinstance(exc, ProfileHttpError) and (
        not exc.terminal or exc.status_code in _SIGN_IN_STATUSES
    )


class ConfigEngineAdapter:
    def __init__(
        self,
        erp_type: str,
        *,
        profiles: ProfileRepository,
        sender: HttpSender,
        jsonrpc: JsonRpcSender,
        timeout_seconds: float = 10.0,
        capabilities: frozenset[str] = frozenset(),
    ) -> None:
        self._erp_type = erp_type
        self._profiles = profiles
        self._sender = sender
        self._jsonrpc = jsonrpc
        self._timeout = timeout_seconds
        self.capabilities = capabilities
        # A missing profile must fail here, at construction, not on the first order that
        # hits `submit`/`fetch_status` — the registry builds every adapter once at startup.
        profile = self._profile()
        if profile is None:
            raise ValueError(f"no built-in profile for ERP type {erp_type!r}")
        # Exposed only when the profile actually defines the operation — a plain
        # `getattr(adapter, "test_connection", None)` capability check (composition.py,
        # reconcile.py) must see no attribute at all for an ERP that doesn't offer it (e.g.
        # SAP has no `test_connection`), not a method that always answers something.
        if "test_connection" in profile.operations:
            self.test_connection = self._test_connection
            self.test_connection_detail = self._test_connection_detail
        if "fetch_order" in profile.operations:
            self.fetch_order = self._fetch_order

    def _profile(self, connection_id: str | None = None) -> Profile | None:
        # The 1-arg call shape every pre-BE-17 `ProfileRepository` fake/implementation
        # already has keeps working with no connection in play — only a real connection
        # id needs the 2-arg form a document-aware repository actually reads.
        if connection_id is None:
            return self._profiles.get(self._erp_type)
        return self._profiles.get(self._erp_type, connection_id)

    def _scope(self, profile: Profile, target: ErpTarget, root: dict[str, Any]) -> Scope:
        settings: dict[str, Any] = {
            key: spec.default for key, spec in profile.instance_settings.items()
        }
        settings.update(target.credentials)
        base = {
            "settings": settings,
            "today": datetime.now(UTC).date().isoformat(),
        }
        return Scope([root, base])

    def _run(
        self, profile: Profile, operation, scope: Scope, target: ErpTarget
    ) -> tuple[Any, dict[str, Any]]:
        return run_operation(
            profile,
            operation,
            scope,
            sender=self._sender,
            jsonrpc=self._jsonrpc,
            target=target,
            timeout=self._timeout,
        )

    def _resolve_lines(
        self, profile: Profile, scope: Scope, target: ErpTarget, lines: list[dict[str, Any]]
    ) -> None:
        """Fills each line's `Resolution` values (an item id, a unit, a tax code) by
        querying the live ERP, one query per candidate value — matching what every
        hand-written adapter did (`_resolve_item`/`_resolve_product` etc. called per line,
        never a single bulk "fetch everything" lookup)."""
        for line in lines:
            for resolution in profile.line_resolutions:
                raw = line.get(resolution.values_from, MISSING)
                if raw is MISSING or raw is None or raw == "":
                    continue
                candidates = raw if isinstance(raw, list) else [raw]
                resolved = self._run_resolution(profile, scope, target, resolution, candidates)
                if resolved is MISSING:
                    if resolution.on_missing == "fail":
                        message = resolution.missing_message or (
                            f"{resolution.values_from}: '{raw}' did not resolve"
                        )
                        raise MappingError(message.replace("{value}", str(raw)))
                    continue
                line[resolution.name] = resolved

    def _run_resolution(
        self,
        profile: Profile,
        scope: Scope,
        target: ErpTarget,
        resolution: Resolution,
        candidates: list[Any],
    ) -> Any:
        found = []
        for candidate in candidates:
            if candidate in (None, "", MISSING):
                continue
            step_result, _saved = run_steps(
                profile,
                resolution.operation,
                scope.with_value("value", candidate),
                sender=self._sender,
                jsonrpc=self._jsonrpc,
                target=target,
                timeout=self._timeout,
            )
            value = step_result.get("result") if isinstance(step_result, dict) else None
            if value in (None, "", MISSING):
                continue
            if resolution.collect == "first":
                return value
            found.append(value)
        return found if found else MISSING

    # --- ErpAdapter port ---
    def submit(self, target: ErpTarget, order_payload: dict[str, Any]) -> SubmissionResult:
        try:
            # Resolved per connection (BE-17): a live Field Mapping document for this
            # erp_type, with this connection's own live override applied, patches the
            # static profile's request body before it's built — inside the `try` so a
            # badly-authored document (an unplaceable `technical_name`, a `missing: "hold"`
            # policy) is reported the same way any other mapping problem is, not an
            # unhandled exception.
            profile = self._profile(target.erp_instance_id)
            if profile is None:
                return SubmissionResult(
                    success=False,
                    error=f"no ERP profile for '{self._erp_type}'",
                    terminal=True,
                    connection_problem=True,
                )
            root = dict(order_payload)
            root["lines"] = normalize_order_lines(order_payload)
            scope = self._scope(profile, target, root)
            # The idempotency check runs before any live resolution: a redelivered order
            # that already exists in the ERP must short-circuit here even if its SKU has
            # since been renamed — matching every hand-written adapter's own check-then-
            # resolve-then-create order.
            if "find_existing" in profile.operations:
                existing, _saved = self._run(profile, "find_existing", scope, target)
                existing_id = existing.get("erp_order_id") if isinstance(existing, dict) else None
                if existing_id:
                    return SubmissionResult(success=True, erp_order_id=str(existing_id))
            _check_required(profile, root)
            self._resolve_lines(profile, scope, target, root["lines"])
            result, saved = self._run(profile, "submit", scope, target)
        except (MappingError, ProfileHttpError, HoldForReview) as exc:
            return SubmissionResult(
                success=False,
                error=str(exc),
                terminal=_terminal(exc),
                connection_problem=_is_connection_problem(exc),
            )
        erp_order_id = result.get("erp_order_id") if isinstance(result, dict) else None
        if not erp_order_id:
            # Odoo's own shape: create returns a bare id, then a second step reads back its
            # display name — if that second read comes back empty (the record exists but
            # wasn't readable yet), fall back to the id we already know exists, the same way
            # the original adapter's own `name = record[0]["name"] if record else str(order_id)`
            # never turns "created but unreadable" into a reported failure.
            created = saved.get("created") if isinstance(saved, dict) else None
            erp_order_id = created.get("id") if isinstance(created, dict) else None
        if not erp_order_id:
            return SubmissionResult(
                success=False,
                error="the ERP accepted the order but returned no order id",
                terminal=True,
            )
        # BE-07: the ERP-native item code per platform line_id, for display next to the
        # portal's own `product_key` — the first `line_resolutions` entry is always the
        # item/product lookup (Odoo's `item_id`, NetSuite's `item_id`), by the same
        # convention every built-in profile follows.
        item_field = profile.line_resolutions[0].name if profile.line_resolutions else None
        line_item_codes = (
            {
                str(line["line_id"]): str(line[item_field])
                for line in root["lines"]
                if item_field and line.get("line_id") and line.get(item_field) not in (None, "")
            }
            if item_field
            else {}
        )
        request_body = saved.get("_request")
        return SubmissionResult(
            success=True,
            erp_order_id=str(erp_order_id),
            request_body=json.dumps(request_body) if request_body is not None else None,
            line_item_codes=line_item_codes,
        )

    def fetch_status(self, target: ErpTarget, erp_order_id: str) -> dict[str, str] | None:
        fields, _ok = self._fetch_status_result(target, erp_order_id)
        return fields

    def fetch_status_detail(
        self, target: ErpTarget, erp_order_id: str
    ) -> tuple[dict[str, str] | None, bool | None]:
        """Same read as `fetch_status`, plus `ok` (BE-12): `False` only for a genuine
        connection-level problem (no profile, or an exception `_is_connection_problem`
        recognizes as one) — an ordinary "no matching record yet" (a step's own
        `not_found_ok`, which never raises) is `ok=True` with `fields=None`, same as
        `fetch_status` already treats it. `None` means this read says nothing about the
        *connection* (e.g. a `MappingError`, or an order-level rejection on this one
        order) — the caller must not record anything for `None`, the same "don't guess"
        rule `run_checks` applies to an unproven `sign_in`. Lets `ReconcileSweeper` feed
        the real `reading` connection check without ever treating `fetch_status`'s
        already-overloaded `None` result, or one bad order, as a connection failure."""
        return self._fetch_status_result(target, erp_order_id)

    def _fetch_status_result(
        self, target: ErpTarget, erp_order_id: str
    ) -> tuple[dict[str, str] | None, bool | None]:
        profile = self._profile()
        if profile is None:
            return None, False
        scope = self._scope(profile, target, {"erp_order_id": erp_order_id})
        try:
            result, _saved = self._run(profile, "fetch_status", scope, target)
        except (MappingError, ProfileHttpError) as exc:
            return None, (False if _is_connection_problem(exc) else None)
        if isinstance(result, dict) and "records" in result:
            # A profile whose server can't be trusted to filter server-side (SAP's mock
            # ignores `$filter`) reads every record and picks the matching one client-side
            # via `ListExtract.pick_where` — same "records" convention `reads.py` uses.
            records = result.get("records") or []
            result = records[0] if records else None
        if not isinstance(result, dict) or not result:
            return None, True
        # Odoo's JSON-RPC sends an unset field as `false`, never `null` — both mean "no
        # value", same as the original adapter's own `str(x or "")`.
        fields = {k: ("" if v in (None, False) else str(v)) for k, v in result.items()}
        return fields, True

    def cancel(self, target: ErpTarget, erp_order_id: str) -> SubmissionResult:
        profile = self._profile()
        if profile is None:
            return SubmissionResult(
                success=False, error=f"no ERP profile for '{self._erp_type}'", terminal=True
            )
        scope = self._scope(profile, target, {"erp_order_id": erp_order_id})
        try:
            self._run(profile, "cancel", scope, target)
        except (MappingError, ProfileHttpError) as exc:
            return SubmissionResult(success=False, error=str(exc), terminal=_terminal(exc))
        return SubmissionResult(success=True, erp_order_id=erp_order_id)

    def _test_connection(self, target: ErpTarget) -> str | None:
        """Bound onto the instance only when the profile defines a `test_connection`
        operation (NetSuite/Odoo-style real reachability+auth check); `None` means success,
        any other string is the error text — matching the hand-written adapters' own
        `test_connection` exactly, since `composition.py`'s connection-test probe reads it
        the same way regardless of which adapter kind answered."""
        profile = self._profile()
        if profile is None:
            return f"no ERP profile for '{self._erp_type}'"
        scope = self._scope(profile, target, {})
        try:
            self._run(profile, "test_connection", scope, target)
        except (MappingError, ProfileHttpError) as exc:
            return str(exc)
        return None

    def _test_connection_detail(self, target: ErpTarget) -> tuple[str | None, int | None]:
        """Same check as `_test_connection`, but also returns the HTTP status behind a
        failure (BE-12), so a caller (the connection-health probe) can tell "rejected our
        credentials" (401/403) from any other failure without parsing the message text.
        A second method, not `_test_connection` itself, so every existing caller of the
        plain `str | None` form keeps working unchanged."""
        profile = self._profile()
        if profile is None:
            return f"no ERP profile for '{self._erp_type}'", None
        scope = self._scope(profile, target, {})
        try:
            self._run(profile, "test_connection", scope, target)
        except ProfileHttpError as exc:
            return str(exc), exc.status_code
        except MappingError as exc:
            return str(exc), None
        return None, None

    def _fetch_order(self, target: ErpTarget, erp_order_id: str) -> ErpPartnerOrder | None:
        """Bound onto the instance only when the profile defines a `fetch_order` operation
        (NetSuite's value-divergence check, ADR-0027). Convention: the header step must
        `save_as: "order"` (fields including `erp_order_id`), the lines step must
        `save_as: "lines"` with a `"records"` `ListExtract` — the same per-step `save_as`
        convention `reads.py` uses for a list of orders, here for just the one."""
        profile = self._profile()
        if profile is None:
            return None
        scope = self._scope(profile, target, {"erp_order_id": erp_order_id})
        try:
            _result, saved = self._run(profile, "fetch_order", scope, target)
        except (MappingError, ProfileHttpError):
            return None
        order = saved.get("order")
        if not isinstance(order, dict) or not order.get("erp_order_id"):
            return None
        lines = _lines(
            _records(saved.get("lines")), ErpPartnerOrderLine, quantity_text=profile.quantity_text
        )
        return ErpPartnerOrder(
            erp_order_id=str(order["erp_order_id"]),
            client_reference=str(order.get("client_reference") or order["erp_order_id"]),
            lines=tuple(lines),
            erp_company_id=str(order.get("erp_company_id") or ""),
        )

    def fetch_partner_orders(self, target: ErpTarget, partner_id: str) -> list[ErpPartnerOrder]:
        profile = self._profile()
        if profile is None:
            return []
        scope = self._scope(profile, target, {"partner_id": partner_id})
        try:
            rows = run_list_operation(
                profile,
                "fetch_partner_orders",
                scope,
                sender=self._sender,
                jsonrpc=self._jsonrpc,
                target=target,
                timeout=self._timeout,
            )
        except (MappingError, ProfileHttpError):
            return []
        orders = []
        for row in rows:
            lines = _lines(
                row.get("lines") or [],
                ErpPartnerOrderLine,
                default_currency=row.get("currency"),
                quantity_text=profile.quantity_text,
            )
            if not lines or not row.get("erp_order_id"):
                continue
            orders.append(
                ErpPartnerOrder(
                    erp_order_id=str(row["erp_order_id"]),
                    client_reference=str(row.get("client_reference") or row["erp_order_id"]),
                    lines=tuple(lines),
                    erp_company_id=str(row.get("erp_company_id") or ""),
                )
            )
        return orders

    def fetch_shipments(self, target: ErpTarget, erp_order_id: str) -> list[ErpShipment]:
        return self._fetch_documents(
            target, erp_order_id, "fetch_shipments", ErpShipment, "erp_shipment_id"
        )

    def fetch_invoices(self, target: ErpTarget, erp_order_id: str) -> list[ErpInvoice]:
        return self._fetch_documents(
            target, erp_order_id, "fetch_invoices", ErpInvoice, "erp_invoice_id"
        )

    def _fetch_documents(
        self, target: ErpTarget, erp_order_id: str, operation: str, cls: type, id_field: str
    ) -> list[Any]:
        profile = self._profile()
        if profile is None:
            return []
        scope = self._scope(profile, target, {"erp_order_id": erp_order_id})
        try:
            rows = run_list_operation(
                profile,
                operation,
                scope,
                sender=self._sender,
                jsonrpc=self._jsonrpc,
                target=target,
                timeout=self._timeout,
            )
        except (MappingError, ProfileHttpError):
            return []
        documents = []
        for row in rows:
            lines = _lines(
                row.get("lines") or [], ErpShipmentLine, quantity_text=profile.quantity_text
            )
            doc_id = row.get(id_field)
            if not lines or not doc_id:
                continue
            kwargs = {id_field: str(doc_id), "lines": tuple(lines)}
            extra = "proof_of_delivery" if cls is ErpShipment else "number"
            if row.get(extra) is not None:
                kwargs[extra] = str(row[extra])
            documents.append(cls(**kwargs))
        return documents


def _check_required(profile: Profile, order_payload: dict[str, Any]) -> None:
    for req in profile.require_before_submit:
        raw = order_payload.get(req.name)
        if raw in (None, ""):
            raise MappingError(req.missing_message)
        if req.format == "integer":
            try:
                int(str(raw))
            except ValueError as exc:
                message = req.invalid_message or f"{req.name} {{value}} is invalid"
                raise MappingError(message.replace("{value}", repr(raw))) from exc


def _num(value: Any, quantity_text: str) -> str:
    """Decimal-as-text matching the shipment event shape. `"drop_trailing_zero"` (NetSuite's
    own `_num`) drops a redundant trailing `.0` (`2.0` -> `"2"`) — opt-in per profile, since
    Odoo's own adapter sends `"2.0"` unchanged, and `%g` mangles a large value besides."""
    if (
        quantity_text == "drop_trailing_zero"
        and isinstance(value, int | float)
        and not isinstance(value, bool)
    ):
        return f"{value:g}"
    return str(value)


def _lines(
    raw: list[dict[str, Any]],
    cls: type,
    *,
    default_currency: Any = None,
    quantity_text: str = "plain",
) -> list[Any]:
    """`default_currency` is the parent order's own currency field (SAP/Odoo: the order
    carries one currency for all its lines; the per-line `currency` field, when present,
    always wins)."""
    out = []
    for row in raw:
        code = row.get("product_key")
        quantity = row.get("quantity")
        if not code or quantity in (None, "", 0, "0"):
            continue
        kwargs = {"product_key": str(code), "quantity": _num(quantity, quantity_text)}
        if cls is ErpPartnerOrderLine:
            if row.get("unit_price") is not None:
                kwargs["unit_price"] = str(row["unit_price"])
            currency = row.get("currency") or default_currency
            if currency:
                kwargs["currency"] = str(currency)
        out.append(cls(**kwargs))
    return out
