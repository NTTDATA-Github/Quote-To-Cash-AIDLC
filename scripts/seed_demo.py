"""Seed the local demo through the running API (memory profile).

Run after `uvicorn src.api.app:app` starts with APP_PROFILE=memory. The in-memory state
lives in that process, so run this once per API start.

- In Odoo (JSON-RPC, admin/admin): renames company 1, creates the reseller customers, a
  small industrial-distributor catalog, and one confirmed sales order with a PO
  reference. Skip with ODOO_PARTNER_ID=<partner id> when Odoo isn't running (keeps only
  the one Acme Retail reseller below; the other resellers need real Odoo partners).
- Through the operator GraphQL API: registers the Odoo and NetSuite erp_instances, binds
  each reseller to the erp_instance(s) it buys through, routes a subsidiary to each
  erp_instance, and issues + places one quote-backed order per new reseller so the console
  shows more than a single customer and a single order.
- Through the reseller GraphQL API: registers the local reseller webhook endpoint and writes
  its signing secret to .local/reseller-secret for scripts/dev_webhook_receiver.py.

ErpInstance secrets go through the env secret store, so the API must start with
ODOO_WEBHOOK_SECRET and NETSUITE_WEBHOOK_SECRET set (scripts/local.sh does this).

Usage:
    python -m scripts.seed_demo
"""

from __future__ import annotations

import json
import os
import random
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000")
KEYCLOAK_REALM_URL = os.environ.get("KEYCLOAK_REALM_URL", "http://localhost:8080/realms/o2c")
KEYCLOAK_CLIENT_ID = os.environ.get("KEYCLOAK_CLIENT_ID", "o2c-portal")
SEED_USER = os.environ.get("SEED_USER", "operator1")
SEED_PASSWORD = os.environ.get("SEED_PASSWORD", "operator1")
RESELLER_SECRET_FILE = Path(".local/reseller-secret")
# The NetSuite erp_instance id is random each seed, but mock_netsuite.py's webhook push needs
# it at startup - local.sh reads this file and passes it as --webhook-url, after this runs
# and before the mock starts (see local.sh's up()).
NETSUITE_ERP_INSTANCE_ID_FILE = Path(".local/netsuite-erp_instance-id")

ODOO_URL = os.environ.get("ODOO_URL", "http://localhost:8069")
ODOO_DB = "odoo"
ODOO_USER = "admin"
ODOO_PASSWORD = "admin"
ODOO_WEBHOOK_SECRET_REF = "env:ODOO_WEBHOOK_SECRET"
ODOO_SUBSIDIARY_NAME = "Northstar Distribution"
ODOO_PO_REFERENCE = "PO-48213"
# (default_code, name, list_price, order quantity) — a generic industrial-distributor
# catalog, standing in for whatever a real client's products are. Reused across every
# reseller's quote below so the catalog, not the reseller count, stays the fiction.
PRODUCTS: list[tuple[str, str, float, float]] = [
    ("WH-SHLF-500", "Steel Shelving Unit - 5 Tier", 189.00, 4),
    ("PK-WRAP-6CS", "Heavy-Duty Pallet Wrap (Case of 6)", 42.50, 12),
    ("SFT-GLV-12PK", "Cut-Resistant Safety Gloves (Pack of 12)", 58.00, 25),
    ("LED-HB-150W", "Warehouse LED High-Bay Light, 150W", 124.75, 8),
]
RESELLER_NAME = "Acme Retail"

# Three more resellers, all routed through the same Odoo subsidiary as Acme Retail, each
# with one quote-backed order against the catalog above — so the Resellers, Orders and
# Overview pages show a real-looking spread of customers instead of just one of each.
NEW_RESELLERS: list[dict[str, Any]] = [
    {
        "tenant_id": "tnt_bridgeport",
        "name": "Bridgeport Hardware & Supply",
        "end_customer_name": "Lakeside Marina Services",
        "ship_to": "220 Harbor Rd, Bridgeport, CT 06605",
        "po_reference": "PO-10456",
        "lines": [("WH-SHLF-500", 6), ("SFT-GLV-12PK", 30)],
    },
    {
        "tenant_id": "tnt_summit",
        "name": "Summit Industrial Partners",
        "end_customer_name": "Cascade Manufacturing",
        "ship_to": "4410 Industrial Pkwy, Tacoma, WA 98421",
        "po_reference": "PO-77231",
        "lines": [("LED-HB-150W", 12), ("PK-WRAP-6CS", 10)],
    },
    {
        "tenant_id": "tnt_harborview",
        "name": "Harborview Builders Group",
        "end_customer_name": "Crestline Construction Co.",
        "ship_to": "88 Dockside Ave, Norfolk, VA 23510",
        "po_reference": "PO-33892",
        "lines": [("WH-SHLF-500", 3), ("LED-HB-150W", 5), ("SFT-GLV-12PK", 15)],
    },
]

NETSUITE_URL = os.environ.get("NETSUITE_URL", "http://127.0.0.1:8075")
NETSUITE_CUSTOMER_ID = "101"
NETSUITE_SUBSIDIARY_NAME = "Northwind Trading Co."
NETSUITE_WEBHOOK_SECRET_REF = "env:NETSUITE_WEBHOOK_SECRET"
NETSUITE_CREDENTIALS = {
    "account_id": "TSTDRV1458972",
    "consumer_key": "a1b2c3d4e5f60718293a4b5c6d7e8f90",
    "token_id": "90f8e7d6c5b4a3920817f6e5d4c3b2a1",
}
# NetSuite TBA: the adapter reads both components from one JSON secret.
NETSUITE_TBA_SECRET = json.dumps(
    {
        "consumer_secret": "7c1f9a4b2e8d46a3b5c0e9f1a7d2b4c6",
        "token_secret": "a3b5c0e9f1a7d2b4c67c1f9a4b2e8d46",
    }
)

RESELLER_MOCK_URL = "http://127.0.0.1:8090/hooks"


def _jsonrpc(service: str, method: str, args: list[Any]) -> Any:
    body = json.dumps(
        {
            "jsonrpc": "2.0",
            "method": "call",
            "params": {"service": service, "method": method, "args": args},
            "id": random.randint(1, 1_000_000_000),
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        ODOO_URL.rstrip("/") + "/jsonrpc",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        parsed = json.loads(response.read())
    if parsed.get("error"):
        error = parsed["error"]
        message = (error.get("data") or {}).get("message") or error.get("message")
        raise RuntimeError(f"Odoo error: {message}")
    return parsed.get("result")


def _authenticate() -> int:
    uid = _jsonrpc("common", "authenticate", [ODOO_DB, ODOO_USER, ODOO_PASSWORD, {}])
    if not uid:
        raise RuntimeError("Odoo authentication failed (admin/admin)")
    return int(uid)


def _execute(
    uid: int, model: str, method: str, args: list[Any], kwargs: dict[str, Any] | None = None
) -> Any:
    return _jsonrpc(
        "object", "execute_kw", [ODOO_DB, uid, ODOO_PASSWORD, model, method, args, kwargs or {}]
    )


def _get_or_create_partner(uid: int, name: str) -> int:
    found = _execute(uid, "res.partner", "search", [[["name", "=", name]]], {"limit": 1})
    if found:
        return int(found[0])
    return int(
        _execute(
            uid,
            "res.partner",
            "create",
            [{"name": name, "company_type": "company", "customer_rank": 1}],
        )
    )


def _seed_odoo() -> dict[str, str]:
    """Returns each reseller's Odoo partner id (as a string), keyed by tenant_id, for binding."""
    uid = _authenticate()
    _execute(uid, "res.company", "write", [[1], {"name": ODOO_SUBSIDIARY_NAME}])

    partner_ids = {"tnt_acme": str(_get_or_create_partner(uid, RESELLER_NAME))}
    for reseller in NEW_RESELLERS:
        partner_ids[reseller["tenant_id"]] = str(_get_or_create_partner(uid, reseller["name"]))

    product_ids: dict[str, int] = {}
    for code, name, price, _qty in PRODUCTS:
        found = _execute(
            uid, "product.product", "search", [[["default_code", "=", code]]], {"limit": 1}
        )
        if found:
            product_ids[code] = int(found[0])
        else:
            product_ids[code] = int(
                _execute(
                    uid,
                    "product.product",
                    "create",
                    [{"name": name, "default_code": code, "list_price": price}],
                )
            )

    existing_order = _execute(
        uid, "sale.order", "search", [[["client_order_ref", "=", ODOO_PO_REFERENCE]]], {"limit": 1}
    )
    if not existing_order:
        order_lines = [
            (0, 0, {"product_id": product_ids[code], "product_uom_qty": qty})
            for code, _name, _price, qty in PRODUCTS
        ]
        order_id = _execute(
            uid,
            "sale.order",
            "create",
            [
                {
                    "partner_id": int(partner_ids["tnt_acme"]),
                    "client_order_ref": ODOO_PO_REFERENCE,
                    "order_line": order_lines,
                }
            ],
        )
        _execute(uid, "sale.order", "action_confirm", [[order_id]])

    return partner_ids


def _access_token() -> str:
    """The demo operator's Keycloak token. Its tenant_id claim scopes every call below."""
    body = urllib.parse.urlencode(
        {
            "grant_type": "password",
            "client_id": KEYCLOAK_CLIENT_ID,
            "username": SEED_USER,
            "password": SEED_PASSWORD,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{KEYCLOAK_REALM_URL}/protocol/openid-connect/token",
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return str(json.loads(response.read())["access_token"])


def _gql(path: str, query: str, variables: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    request = urllib.request.Request(
        f"{API_URL}{path}",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {_access_token()}",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        parsed = json.loads(response.read())
    if parsed.get("errors"):
        raise RuntimeError(f"GraphQL error on {path}: {parsed['errors'][0]['message']}")
    return parsed["data"]


def _operator(query: str, variables: dict[str, Any]) -> dict[str, Any]:
    return _gql("/graphql/operator", query, variables)


_REGISTER_ERP_INSTANCE = """
mutation($erpType: String!, $label: String!, $baseUrl: String!, $credentials: JSON!,
         $secret: String!, $webhookSecretRef: String!) {
  registerErpInstance(erpType: $erpType, label: $label, baseUrl: $baseUrl,
    credentials: $credentials,
    auth: { authType: "NONE", params: {}, secret: $secret },
    webhookSecretRef: $webhookSecretRef) { erpInstanceId }
}
"""
_CREATE_BINDING = """
mutation($erpInstanceId: String!, $erpCustomerId: String!, $name: String!) {
  createBinding(tenantId: "tnt_acme", erpInstanceId: $erpInstanceId,
    erpCustomerId: $erpCustomerId, name: $name) { bindingId }
}
"""
_CREATE_BINDING_FOR = """
mutation($tenantId: String!, $erpInstanceId: String!, $erpCustomerId: String!, $name: String!) {
  createBinding(tenantId: $tenantId, erpInstanceId: $erpInstanceId,
    erpCustomerId: $erpCustomerId, name: $name) { bindingId }
}
"""
_VERIFY_BINDING = """
mutation($bindingId: String!) { verifyBinding(bindingId: $bindingId) { bindingId } }
"""
_CREATE_SUBSIDIARY = """
mutation($name: String!) {
  createSubsidiary(name: $name, country: "US", language: "en_US") { subsidiaryId }
}
"""
_SET_ERP_ROUTE = """
mutation($subsidiaryId: String!, $erpInstanceId: String!, $erpCompanyId: String!) {
  setErpRoute(subsidiaryId: $subsidiaryId, erpInstanceId: $erpInstanceId,
    erpCompanyId: $erpCompanyId) { subsidiaryId }
}
"""
_RENAME_RESELLER = """
mutation($name: String!) { renameReseller(tenantId: "tnt_acme", name: $name) { tenantId } }
"""
_REGISTER_WEBHOOK = """
mutation($name: String!, $url: String!) {
  registerResellerWebhook(tenantId: "tnt_acme", name: $name, url: $url) { signingSecret }
}
"""
_ISSUE_QUOTE = """
mutation($tenantId: String!, $subsidiaryId: String!, $endCustomerName: String!, $shipTo: String!,
         $validFrom: String!, $validUntil: String!, $lines: [QuoteLineInput!]!) {
  issueQuote(tenantId: $tenantId, subsidiaryId: $subsidiaryId, endCustomerName: $endCustomerName,
    shipTo: $shipTo, currency: "USD", validFrom: $validFrom, validUntil: $validUntil,
    lines: $lines) { quoteId lines { productKey } }
}
"""
_SUBMIT_ORDER = """
mutation($quoteId: String!, $clientReference: String!, $lines: [OrderLineRequestInput!]!) {
  submitOrder(quoteId: $quoteId, clientReference: $clientReference, lines: $lines) {
    orderId status
  }
}
"""


def _seed_operator(partner_ids: dict[str, str]) -> tuple[str, str]:
    """Registers both erp_instances, binds + routes Acme Retail to each, and returns
    (odoo_erp_instance_id, odoo_subsidiary_id) so the new resellers below can reuse them."""
    _operator(_RENAME_RESELLER, {"name": RESELLER_NAME})

    odoo = _operator(
        _REGISTER_ERP_INSTANCE,
        {
            "erpType": "ODOO",
            "label": "Odoo",
            "baseUrl": ODOO_URL,
            "credentials": {"database": ODOO_DB, "username": ODOO_USER},
            "secret": ODOO_PASSWORD,
            "webhookSecretRef": ODOO_WEBHOOK_SECRET_REF,
        },
    )["registerErpInstance"]
    odoo_id = odoo["erpInstanceId"]
    binding = _operator(
        _CREATE_BINDING,
        {"erpInstanceId": odoo_id, "erpCustomerId": partner_ids["tnt_acme"], "name": RESELLER_NAME},
    )["createBinding"]
    _operator(_VERIFY_BINDING, {"bindingId": binding["bindingId"]})
    subsidiary = _operator(_CREATE_SUBSIDIARY, {"name": ODOO_SUBSIDIARY_NAME})["createSubsidiary"]
    odoo_subsidiary_id = subsidiary["subsidiaryId"]
    _operator(
        _SET_ERP_ROUTE,
        {"subsidiaryId": odoo_subsidiary_id, "erpInstanceId": odoo_id, "erpCompanyId": "1"},
    )

    netsuite = _operator(
        _REGISTER_ERP_INSTANCE,
        {
            "erpType": "NETSUITE",
            "label": "NetSuite",
            "baseUrl": NETSUITE_URL,
            "credentials": NETSUITE_CREDENTIALS,
            "secret": NETSUITE_TBA_SECRET,
            "webhookSecretRef": NETSUITE_WEBHOOK_SECRET_REF,
        },
    )["registerErpInstance"]
    netsuite_id = netsuite["erpInstanceId"]
    binding = _operator(
        _CREATE_BINDING,
        {
            "erpInstanceId": netsuite_id,
            "erpCustomerId": NETSUITE_CUSTOMER_ID,
            "name": RESELLER_NAME,
        },
    )["createBinding"]
    _operator(_VERIFY_BINDING, {"bindingId": binding["bindingId"]})
    subsidiary = _operator(_CREATE_SUBSIDIARY, {"name": NETSUITE_SUBSIDIARY_NAME})[
        "createSubsidiary"
    ]
    _operator(
        _SET_ERP_ROUTE,
        {
            "subsidiaryId": subsidiary["subsidiaryId"],
            "erpInstanceId": netsuite_id,
            "erpCompanyId": "NS1",
        },
    )

    print(
        f"erp_instances: Odoo {odoo_id} (partner {partner_ids['tnt_acme']}), NetSuite {netsuite_id}"
    )
    odoo_secret = os.environ.get("ODOO_WEBHOOK_SECRET", "odoo-webhook-demo")
    print(f"odoo webhook: {API_URL}/erp/webhook/{odoo_id}/{odoo_secret}")
    NETSUITE_ERP_INSTANCE_ID_FILE.parent.mkdir(parents=True, exist_ok=True)
    NETSUITE_ERP_INSTANCE_ID_FILE.write_text(netsuite_id, encoding="utf-8")
    print(f"netsuite webhook: {API_URL}/erp/webhook/{netsuite_id}")
    return odoo_id, odoo_subsidiary_id


def _seed_reseller() -> None:
    data = _operator(
        _REGISTER_WEBHOOK,
        {"name": "Local reseller mock", "url": RESELLER_MOCK_URL},
    )
    RESELLER_SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
    secret = data["registerResellerWebhook"]["signingSecret"]
    RESELLER_SECRET_FILE.write_text(secret, encoding="utf-8")
    print(f"reseller webhook -> {RESELLER_MOCK_URL} (secret in {RESELLER_SECRET_FILE})")


def _seed_new_resellers(partner_ids: dict[str, str], odoo_id: str, odoo_subsidiary_id: str) -> None:
    """Binds each of NEW_RESELLERS to the Odoo erp_instance and places one quote-backed
    order for it, so Resellers/Orders/Overview show more than Acme Retail alone."""
    product_names = {code: name for code, name, _price, _qty in PRODUCTS}
    product_prices = {code: price for code, name, price, _qty in PRODUCTS}
    for reseller in NEW_RESELLERS:
        tenant_id = reseller["tenant_id"]
        binding = _operator(
            _CREATE_BINDING_FOR,
            {
                "tenantId": tenant_id,
                "erpInstanceId": odoo_id,
                "erpCustomerId": partner_ids[tenant_id],
                "name": reseller["name"],
            },
        )["createBinding"]
        _operator(_VERIFY_BINDING, {"bindingId": binding["bindingId"]})

        quote = _operator(
            _ISSUE_QUOTE,
            {
                "tenantId": tenant_id,
                "subsidiaryId": odoo_subsidiary_id,
                "endCustomerName": reseller["end_customer_name"],
                "shipTo": reseller["ship_to"],
                "validFrom": "2026-01-01",
                "validUntil": "2026-12-31",
                "lines": [
                    {
                        "productKey": code,
                        "name": product_names[code],
                        "unitPrice": product_prices[code],
                        "unitOfMeasure": "each",
                    }
                    for code, _qty in reseller["lines"]
                ],
            },
        )["issueQuote"]
        order = _operator(
            _SUBMIT_ORDER,
            {
                "quoteId": quote["quoteId"],
                "clientReference": reseller["po_reference"],
                "lines": [{"productKey": code, "quantity": qty} for code, qty in reseller["lines"]],
            },
        )["submitOrder"]
        print(f"{reseller['name']}: order {order['orderId']} ({order['status']})")


def main() -> None:
    odoo_partner_id = os.environ.get("ODOO_PARTNER_ID")
    partner_ids = {"tnt_acme": odoo_partner_id} if odoo_partner_id else _seed_odoo()
    odoo_id, odoo_subsidiary_id = _seed_operator(partner_ids)
    _seed_reseller()
    if not odoo_partner_id:
        _seed_new_resellers(partner_ids, odoo_id, odoo_subsidiary_id)
    print("demo data seeded")


if __name__ == "__main__":
    main()
