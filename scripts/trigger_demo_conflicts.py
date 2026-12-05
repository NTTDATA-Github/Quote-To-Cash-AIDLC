"""Trigger real order conflicts against staging's mock NetSuite, for presentations.

Unlike a seed script that writes conflict rows directly, this submits real orders through
the real GraphQL + delivery pipeline and uses the mock's own /demo endpoints to make NetSuite
genuinely reject or diverge on them - the conflicts that result are exactly what an operator
would see from a real ERP, not fabricated reason text.

Covers 3 of the 6 categories; the others (duplicate-order, address-rejected) aren't
reproducible honestly with this ERP integration (see commit history / conversation for why).

Usage:
    python -m scripts.trigger_demo_conflicts
"""

from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from typing import Any

API_URL = os.environ.get(
    "API_URL", "https://o2c-staging-api.calmgrass-bdb2a764.eastus.azurecontainerapps.io"
)
KEYCLOAK_REALM_URL = os.environ.get(
    "KEYCLOAK_REALM_URL",
    "https://o2c-staging-keycloak.calmgrass-bdb2a764.eastus.azurecontainerapps.io/realms/o2c",
)
NETSUITE_URL = os.environ.get(
    "NETSUITE_URL",
    "https://o2c-staging-mock-netsuite.calmgrass-bdb2a764.eastus.azurecontainerapps.io",
)
KEYCLOAK_CLIENT_ID = "o2c-portal"
SEED_USER = os.environ.get("SEED_USER", "operator1")
SEED_PASSWORD = os.environ.get("SEED_PASSWORD", "operator1")

TENANT_ID = "tnt_demo"
SUBSIDIARY_ID = "oc_6a9b2fd63c02"  # "NetSuite Distribution", routes to NetSuite
NETSUITE_CUSTOMER_ID = "101"


def _access_token() -> str:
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


def _gql(query: str, variables: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    request = urllib.request.Request(
        f"{API_URL}/graphql/operator",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {_access_token()}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        parsed = json.loads(response.read())
    if parsed.get("errors"):
        raise RuntimeError(f"GraphQL error: {parsed['errors'][0]['message']}")
    return parsed["data"]


def _netsuite_demo(path: str, body: dict[str, Any] | None = None) -> None:
    data = json.dumps(body or {}).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    request = urllib.request.Request(
        f"{NETSUITE_URL}{path}", data=data, headers=headers, method="POST"
    )
    with urllib.request.urlopen(request, timeout=30):
        pass


_ISSUE_QUOTE = f"""
mutation($endCustomerName: String!, $shipTo: String!, $lines: [QuoteLineInput!]!) {{
  issueQuote(tenantId: "{TENANT_ID}", subsidiaryId: "{SUBSIDIARY_ID}",
    endCustomerName: $endCustomerName, shipTo: $shipTo, currency: "USD",
    validFrom: "2026-01-01", validUntil: "2026-12-31", lines: $lines) {{ quoteId }}
}}
"""

_SUBMIT_ORDER = """
mutation($quoteId: String!, $clientReference: String!, $lines: [OrderLineRequestInput!]!) {
  submitOrder(quoteId: $quoteId, clientReference: $clientReference, lines: $lines) {
    orderId status
  }
}
"""


def _place_order(
    client_reference: str, product_key: str, quantity: float, unit_price: float
) -> str:
    line = {
        "productKey": product_key,
        "name": product_key,
        "unitPrice": unit_price,
        "unitOfMeasure": "each",
    }
    quote = _gql(
        _ISSUE_QUOTE,
        {
            "endCustomerName": "Demo Presentation Co.",
            "shipTo": "1 Demo Way, Springfield, IL 62701",
            "lines": [line],
        },
    )["issueQuote"]
    order = _gql(
        _SUBMIT_ORDER,
        {
            "quoteId": quote["quoteId"],
            "clientReference": client_reference,
            "lines": [{"productKey": product_key, "quantity": quantity}],
        },
    )["submitOrder"]
    print(f"{client_reference}: order {order['orderId']} ({order['status']})")
    return str(order["orderId"])


def trigger_product_not_found() -> None:
    _place_order("PO-demo-unknown-sku", "DOES-NOT-EXIST-SKU", 1, 10.0)


def trigger_customer_on_hold() -> None:
    _netsuite_demo(f"/demo/customers/{NETSUITE_CUSTOMER_ID}/hold", {"on_hold": True})
    try:
        _place_order("PO-demo-credit-hold", "ANVIL", 1, 19.99)
        time.sleep(3)  # let the delivery attempt actually reach the (now-holding) mock
    finally:
        _netsuite_demo(f"/demo/customers/{NETSUITE_CUSTOMER_ID}/hold", {"on_hold": False})


def trigger_price_mismatch() -> None:
    order_id = _place_order("PO-demo-price-edit", "ANVIL", 1, 19.99)
    time.sleep(5)  # wait for delivery to actually create the sales order in NetSuite
    request = urllib.request.Request(f"{NETSUITE_URL}/demo/sales-orders", method="GET")
    with urllib.request.urlopen(request, timeout=30) as response:
        orders = json.loads(response.read())["orders"]
    netsuite_id = next(o["id"] for o in orders if o["externalId"] == order_id)
    _netsuite_demo(f"/demo/sales-orders/{netsuite_id}/edit-line", {"item_id": "201", "rate": 24.99})
    order_query = f'{{ order(orderId: "{order_id}") {{ owningErpInstanceId }} }}'
    erp_instance_id = _gql(order_query, {})["order"]["owningErpInstanceId"]
    applied = _gql(
        "mutation($id: String!) { discoverOrders(erpInstanceId: $id) }", {"id": erp_instance_id}
    )["discoverOrders"]
    print(f"PO-demo-price-edit: NetSuite edited to 24.99, reconcile applied={applied}")


def main() -> None:
    trigger_product_not_found()
    trigger_customer_on_hold()
    trigger_price_mismatch()
    print("done - check orderConflicts in a few seconds (delivery/reconcile run async)")


if __name__ == "__main__":
    main()
