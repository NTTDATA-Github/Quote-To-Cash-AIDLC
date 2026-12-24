"""Trigger real order conflicts against staging's mock NetSuite, for presentations.

Unlike a seed script that writes conflict rows directly, this submits real orders through
the real GraphQL + delivery pipeline and uses the mock's own /demo endpoints (or a real,
temporary config change) to make NetSuite genuinely reject or diverge on them - the
conflicts that result are exactly what an operator would see from a real ERP, not
fabricated reason text.

Covers all 7 categories:
  - PRODUCT_NOT_FOUND, CUSTOMER_ON_HOLD, PRICE_MISMATCH: as before.
  - ADDRESS_PROBLEM: a real, incomplete ship-to address (no postal code) - NetSuite itself
    now validates `shipAddress` on create (builtin_profiles/netsuite.json + mock_netsuite.py).
  - DUPLICATE_ORDER: two different platform orders submitted with the same PO/client
    reference for the same customer - NetSuite's own duplicate-PO check (`otherRefNum`).
  - ERP_UNREACHABLE: the erp_instance's `base_url` is pointed at an unreachable address for
    one real submit attempt, then restored - a genuine network failure, not fabricated text.
  - OTHER: arms the mock's one-shot /demo/sales-orders/next-create-fails, so the very next
    create genuinely fails with a real-shaped NetSuite error no rule recognises.

Shared-environment note: CUSTOMER_ON_HOLD and ERP_UNREACHABLE each flip real state (a
customer's hold flag, the erp_instance's base_url) for the few seconds it takes to submit
one order, then revert it in a `finally` - during that window any other order hitting the
same customer/erp_instance in the shared staging environment would be affected too, same as
the pre-existing hold-toggle trick.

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

# NetSuite's duplicate-PO check (mock_netsuite.py::find_by_other_ref) persists across runs
# of this script, so a fixed PO reference would make every *second* run of this script
# misfire PRODUCT_NOT_FOUND/PRICE_MISMATCH/ERP_UNREACHABLE as DUPLICATE_ORDER instead. A
# per-run suffix keeps each run's references unique while DUPLICATE_ORDER's own pair below
# still shares one reference with each other, which is the point of that trigger.
_RUN_SUFFIX = time.strftime("%H%M%S")


def _po(number: str) -> str:
    return f"PO-{number}-{_RUN_SUFFIX}"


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

_LIST_ERP_INSTANCES = """
{ erpInstances { erpInstanceId erpType label baseUrl credentials } }
"""

_UPDATE_ERP_INSTANCE = """
mutation($id: String!, $label: String!, $baseUrl: String!, $credentials: JSON!) {
  updateErpInstance(
    erpInstanceId: $id, label: $label, baseUrl: $baseUrl, credentials: $credentials
  ) { erpInstanceId baseUrl }
}
"""

_VALID_SHIP_TO = "4521 Keystone Ave, Springfield, IL 62701"
_END_CUSTOMER_NAME = "Fenwick & Holt Supply Co."


def _place_order(
    client_reference: str,
    product_key: str,
    quantity: float,
    unit_price: float,
    *,
    ship_to: str = _VALID_SHIP_TO,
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
            "endCustomerName": _END_CUSTOMER_NAME,
            "shipTo": ship_to,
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
    _place_order(_po("48201"), "DOES-NOT-EXIST-SKU", 1, 10.0)


def trigger_customer_on_hold() -> None:
    _netsuite_demo(f"/demo/customers/{NETSUITE_CUSTOMER_ID}/hold", {"on_hold": True})
    try:
        _place_order(_po("48202"), "ANVIL", 1, 19.99)
        time.sleep(3)  # let the delivery attempt actually reach the (now-holding) mock
    finally:
        _netsuite_demo(f"/demo/customers/{NETSUITE_CUSTOMER_ID}/hold", {"on_hold": False})


def trigger_price_mismatch() -> None:
    order_id = _place_order(_po("48203"), "ANVIL", 1, 19.99)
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
    print(f"{_po('48203')}: NetSuite edited to 24.99, reconcile applied={applied}")


def trigger_address_problem() -> None:
    _place_order(_po("48204"), "ANVIL", 1, 19.99, ship_to="Somewhere, Unknown")


def trigger_duplicate_order() -> None:
    _place_order(_po("48205"), "ANVIL", 1, 19.99)
    _place_order(_po("48205"), "SPRING", 2, 4.50)


def trigger_erp_unreachable() -> None:
    instances = _gql(_LIST_ERP_INSTANCES, {})["erpInstances"]
    netsuite = next(i for i in instances if i["erpType"] == "NETSUITE")
    original_base_url = netsuite["baseUrl"]

    def _set_base_url(base_url: str) -> None:
        _gql(
            _UPDATE_ERP_INSTANCE,
            {
                "id": netsuite["erpInstanceId"],
                "label": netsuite["label"],
                "baseUrl": base_url,
                "credentials": netsuite["credentials"],
            },
        )

    # 203.0.113.0/24 is IANA-reserved for documentation/examples (RFC 5737) - it will never
    # route anywhere, so this is a real connection failure, but it reads as a real external
    # host's address, not as a local/loopback URL an operator would find suspicious on-screen.
    _set_base_url("http://203.0.113.1:1")
    try:
        _place_order(_po("48206"), "ANVIL", 1, 19.99)
        time.sleep(3)  # let the delivery attempt actually time out against the bad url
    finally:
        _set_base_url(original_base_url)


def trigger_other() -> None:
    _netsuite_demo("/demo/sales-orders/next-create-fails")
    _place_order(_po("48207"), "ANVIL", 1, 19.99)


def main() -> None:
    trigger_product_not_found()
    trigger_customer_on_hold()
    trigger_price_mismatch()
    trigger_address_problem()
    trigger_duplicate_order()
    trigger_erp_unreachable()
    trigger_other()
    print("done - check orderConflicts in a few seconds (delivery/reconcile run async)")


if __name__ == "__main__":
    main()
