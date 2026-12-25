"""SAP S/4HANA adapter (OData `API_SALES_ORDER_SRV`) implementing the read side of the
ErpAdapter port.

Stdlib-only client with explicit timeouts and transient/terminal error classification, the
same shape the hand-written NetSuite/Odoo adapters had before BE-15 retired them in favor of
the config engine (`config_engine/`) — `SapAdapter` itself is kept: read-only, MCP-only, and
deliberately never registered for delivery (ADR-0021/0022/0026). Talks SAP's published
OData v2 Sales Order API (`/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder` +
`A_SalesOrderItem`) with HTTP Basic auth, and reads back the `{"d": {"results": [...]}}`
envelope SAP returns.

Scope (ADR-0026): this is a **read-only** adapter. SAP order *creation* is a CSRF-token +
deep-insert affair the dev mock does not model and a real SAP sandbox with write access does
not exist, so `submit`/`cancel` return a terminal "not supported" result rather than pretend.
It implements `fetch_partner_orders` and `fetch_status` against the real OData surface;
`fetch_shipments`/`fetch_invoices` return `[]` because the sales-order OData surface carries
no delivery/billing documents. Exercised end-to-end against the faithful in-process mock
(`scripts/mock_sap.py`, `tests/integration/test_sap_adapter_against_mock.py`); the same code
path hits a live SAP account by changing only `ErpTarget.base_url` + the resolved secret.

Secret model: `ErpTarget.credentials["username"]` is the (non-secret) OData user and
`ErpTarget.secret` is the password; together they form the HTTP Basic credential.

NOTE: deliberately NOT registered in `infrastructure/registry.py` — adding it there would
flip SAP from "mapping-eligible via generic onboarding" to "has adapter" and change platform
routing (ADR-0021/0022). The MCP server (`scripts/mcp_erp.py`, ADR-0026) selects it directly.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from ..application.ports import (
    ErpInvoice,
    ErpPartnerOrder,
    ErpPartnerOrderLine,
    ErpShipment,
    ErpTarget,
    SubmissionResult,
)

_SERVICE = "/sap/opu/odata/sap/API_SALES_ORDER_SRV"
_ORDER_SET = f"{_SERVICE}/A_SalesOrder"
_ITEM_SET = f"{_SERVICE}/A_SalesOrderItem"

# SAP OverallSDProcessStatus codes -> human text (A = open, B = in process, C = complete).
_SD_STATUS_TEXT = {"A": "Not Processed", "B": "In Process", "C": "Completed"}

_READ_ONLY_ERROR = (
    "SAP adapter is read-only: order create/cancel is not wired (no write surface on the "
    "mock, and real SAP order creation needs CSRF + deep insert). See ADR-0026."
)


class _SapError(Exception):
    def __init__(self, message: str, *, terminal: bool) -> None:
        super().__init__(message)
        self.terminal = terminal


# --- pure helpers (no live server needed) ---
def basic_auth_header(username: str, password: str) -> str:
    """HTTP Basic `Authorization` header value from username + password."""
    token = base64.b64encode(f"{username}:{password}".encode()).decode("ascii")
    return f"Basic {token}"


def odata_results(body: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Unwrap SAP's OData v2 `{"d": {"results": [...]}}` envelope (also tolerates a bare
    `{"results": [...]}` or a top-level list), returning the row list."""
    if not body:
        return []
    envelope = body.get("d", body) if isinstance(body, dict) else body
    rows = envelope.get("results") if isinstance(envelope, dict) else envelope
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def decode_sd_status(code: str) -> str:
    """Human text for an OverallSDProcessStatus code; echoes the raw code if unknown."""
    return _SD_STATUS_TEXT.get(code.upper(), code)


class SapAdapter:
    # Declares nothing: read-only, no create/tax/uom behaviour to advertise (ADR-0015 style).
    capabilities: frozenset[str] = frozenset()

    def __init__(self, timeout_seconds: float = 10.0) -> None:
        self._timeout = timeout_seconds

    # --- ErpAdapter port ---
    def submit(self, target: ErpTarget, order_payload: dict[str, Any]) -> SubmissionResult:
        return SubmissionResult(success=False, error=_READ_ONLY_ERROR, terminal=True)

    def cancel(self, target: ErpTarget, erp_order_id: str) -> SubmissionResult:
        return SubmissionResult(success=False, error=_READ_ONLY_ERROR, terminal=True)

    def fetch_status(self, target: ErpTarget, erp_order_id: str) -> dict[str, str] | None:
        try:
            order = self._order_row(target, erp_order_id)
        except _SapError:
            return None
        if order is None:
            return None
        code = str(order.get("OverallSDProcessStatus") or "")
        return {"status": code, "status_text": decode_sd_status(code)}

    def fetch_partner_orders(self, target: ErpTarget, partner_id: str) -> list[ErpPartnerOrder]:
        """Sales orders already in SAP for this SoldToParty. We only read them."""
        try:
            orders = self._query(
                target, _ORDER_SET, f"SoldToParty eq '{_odata_escape(partner_id)}'"
            )
            items_by_order = self._items_by_order(target)
        except _SapError:
            return []
        found: list[ErpPartnerOrder] = []
        for order in orders:
            if str(order.get("SoldToParty") or "") != partner_id:
                continue  # defensive: the mock ignores $filter and returns every row
            order_id = str(order.get("SalesOrder") or "")
            if not order_id:
                continue
            currency = str(order.get("TransactionCurrency") or "USD") or "USD"
            lines = [
                ErpPartnerOrderLine(
                    product_key=str(item.get("Material") or ""),
                    quantity=str(item.get("RequestedQuantity") or "0"),
                    currency=currency,
                )
                for item in items_by_order.get(order_id, [])
                if item.get("Material")
            ]
            if not lines:
                continue
            found.append(
                ErpPartnerOrder(
                    erp_order_id=order_id,
                    client_reference=order_id,
                    lines=tuple(lines),
                    erp_company_id=str(order.get("SalesOrganization") or ""),
                    # SAP's sales-order OData surface has no reseller-reference field at
                    # all (BE-04) — the ERP order id always stands in for one.
                    client_reference_is_erp_native=True,
                )
            )
        return found

    def fetch_shipments(self, target: ErpTarget, erp_order_id: str) -> list[ErpShipment]:
        """The sales-order OData surface carries no delivery documents, so nothing to read."""
        return []

    def fetch_invoices(self, target: ErpTarget, erp_order_id: str) -> list[ErpInvoice]:
        """The sales-order OData surface carries no billing documents, so nothing to read."""
        return []

    # --- OData plumbing ---
    def _order_row(self, target: ErpTarget, erp_order_id: str) -> dict[str, Any] | None:
        rows = self._query(target, _ORDER_SET, f"SalesOrder eq '{_odata_escape(erp_order_id)}'")
        return next(
            (r for r in rows if str(r.get("SalesOrder") or "") == erp_order_id),
            None,
        )

    def _items_by_order(self, target: ErpTarget) -> dict[str, list[dict[str, Any]]]:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for item in self._query(target, _ITEM_SET, None):
            grouped.setdefault(str(item.get("SalesOrder") or ""), []).append(item)
        return grouped

    def _query(
        self, target: ErpTarget, path: str, odata_filter: str | None
    ) -> list[dict[str, Any]]:
        # Send $filter for real SAP; the mock ignores it (callers also filter client-side).
        query = {"$format": "json"}
        if odata_filter:
            query["$filter"] = odata_filter
        status, body = self._request(target, path, query)
        if status == 404:
            return []
        return odata_results(body)

    def _request(
        self, target: ErpTarget, path: str, query: dict[str, str]
    ) -> tuple[int, dict[str, Any] | None]:
        username = target.credentials.get("username", "")
        if not username or not target.secret:
            raise _SapError("SAP credentials need a username and a password secret", terminal=True)
        url = target.base_url.rstrip("/") + path
        if query:
            url = f"{url}?{urllib.parse.urlencode(query)}"
        request = urllib.request.Request(
            url,
            headers={
                "Authorization": basic_auth_header(username, target.secret),
                "Accept": "application/json",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                raw = response.read()
                return response.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return 404, None
            message = _error_message(exc.read()) or f"HTTP {exc.code}"
            # 4xx (auth/validation) = terminal; 429 + 5xx = transient (retryable).
            terminal = not (exc.code == 429 or 500 <= exc.code < 600)
            raise _SapError(message, terminal=terminal) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise _SapError(f"cannot reach SAP: {exc}", terminal=False) from exc


def _odata_escape(value: str) -> str:
    """Escape a single-quoted OData string literal (single quotes are doubled)."""
    return str(value).replace("'", "''")


def _error_message(raw: bytes) -> str | None:
    """Pull the human message out of SAP's `{"error": {"message": {"value": ...}}}` body."""
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return None
    error = parsed.get("error") if isinstance(parsed, dict) else None
    message = error.get("message") if isinstance(error, dict) else None
    if isinstance(message, dict) and message.get("value"):
        return str(message["value"])
    if isinstance(message, str):
        return message
    return None
