# How configuration works, step by step, with SAP as the example

**Status:** proposed design, not built.

**About the names in this document:**

- **CDW** is a real IT reseller, used only so the example is easy to picture. CDW is not a
  customer, and every value shown for CDW (PO numbers, product codes, prices, files) is
  invented.
- **Northwind Devices** is a made-up supplier that runs **SAP S/4HANA**.
- The SAP field names, services and status codes are real SAP names from the standard
  S/4HANA sales order, delivery and billing APIs. The values in them are invented.

**Related:** `design/briefs/erp-onboarding-ui-brief.md`, `design/briefs/erp-ai-assistant-ui-brief.md`,
`design/briefs/po-intake-ui-brief.md`.

---

## Contents

1. The story in one paragraph
2. The words used in this document
3. Our internal order fields (canonical fields)
4. Flow A: Connecting SAP for the first time
5. Flow B: Connecting a second SAP system
6. Flow C: An order goes into SAP
7. Flow D: Reading the order's status back from SAP
8. Flow E: Reading deliveries and invoices from SAP
9. Flow F: Changing the mapping by asking the AI
10. Flow G: Setting up CDW to send purchase orders
11. Flow H: CDW sends a purchase order
12. Where everything is stored
13. What is code and what is configuration

---

## 1. The story in one paragraph

CDW buys laptops and docking stations from Northwind Devices. CDW sends a purchase order to
our portal. The portal turns it into a sales order in Northwind's SAP system, then keeps
reading SAP to tell CDW when the order is confirmed, shipped and invoiced. Nobody writes
SAP-specific code: an operator sets up the SAP connection and the CDW purchase order format
once, in screens, and the portal's engine does the rest.

```mermaid
flowchart LR
    CDW[CDW sends a purchase order] --> PORTAL[Order portal]
    PORTAL -->|sales order| SAP[Northwind Devices SAP]
    SAP -->|status, deliveries, invoices| PORTAL
    PORTAL -->|updates| CDW
```

Text version: CDW sends a purchase order to the portal, the portal creates a sales order in
Northwind's SAP, and SAP's status, deliveries and invoices flow back through the portal to
CDW.

## 2. The words used in this document

| Word | Meaning |
|---|---|
| Canonical field | A field in our own internal order, the same for every ERP (section 3) |
| SAP field | A field in SAP's API, for example `PurchaseOrderByCustomer` |
| ERP profile | The configuration for one kind of ERP, here "SAP S/4HANA" |
| ERP instance | One real SAP system, for example "Northwind SAP, US production" |
| Instance difference | A setting that differs for one instance only (stored as an override) |
| Sender profile | The configuration for reading one reseller's purchase orders |
| Engine | The one piece of code that reads configuration and does the work |
| Draft, Published | A change is a draft until an approver publishes it |

## 3. Our internal order fields (canonical fields)

These come from the portal's existing code and are the same for every ERP.

### 3.1 Order header

| Canonical field | Meaning | Example |
|---|---|---|
| `order_id` | Our order ID | `ord_91c2` |
| `client_reference` | The reseller's PO number | `CDW-PO-10422` |
| `erp_customer_id` | The reseller's customer number in that ERP | `17100001` |
| `ship_to` | Delivery address key | `CHI-DC-02` |
| `parties.end_customer_name` | Who the goods are for | `Lakeside Medical Group` |
| `parties.subsidiary_id` | Which selling company | `sub_us` |

### 3.2 Order line

| Canonical field | Meaning | Example |
|---|---|---|
| `lines[].line_id` | Line number in our order | `1` |
| `lines[].product_key` | Our product code | `NW-LAP-14` |
| `lines[].quantity` | Quantity | `25` |
| `lines[].unit_of_measure` | Unit | `Unit` |
| `lines[].unit_price` | Price and currency | `{ "amount": "1180.00", "currency": "USD" }` |

### 3.3 What we read back

| Canonical field | Meaning |
|---|---|
| `erp_order_id` | The ERP's order number |
| Canonical status | `CONFIRMED`, `CLOSED`, `CANCELLED`, or no change |
| `shipment.erp_shipment_id`, `shipment.lines[]` | A delivery and what it contained |
| `invoice.erp_invoice_id`, `invoice.number`, `invoice.lines[]` | An invoice and what it billed |

---

## 4. Flow A: Connecting SAP for the first time

This happens once for SAP S/4HANA. After it, every SAP system is just a new instance
(Flow B).

### 4.1 What the operator chooses

| Question on screen | Operator's answer |
|---|---|
| Name | SAP S/4HANA |
| Code | `SAP_S4` |
| API style | SAP OData V2 (built in) |
| Login method | Basic, with an SAP communication user (built in). OAuth 2 client credentials is also available. |
| Can it search orders by our reference? | Yes, by `PurchaseOrderByCustomer` and `SoldToParty` |
| Does it reject unknown products? | Yes |
| Deliveries? Invoices? | Yes, through the delivery and billing APIs |

"SAP OData V2" is a built-in API style. It handles the parts every SAP system has in common,
so the operator never configures them:

- **CSRF token:** before any create or change, SAP requires a token. The engine first sends
  a request with `x-csrf-token: Fetch`, then repeats the token and session cookie on the
  create.
- **Response wrapper:** SAP wraps every response in `{"d": ...}` and lists in
  `{"d": {"results": [...]}}`.
- **Dates:** SAP OData V2 sends dates as `/Date(1741046400000)/` (milliseconds since 1970).

### 4.2 What the operator fills in for each SAP system (connection form)

| Field on screen | Where it goes | Example |
|---|---|---|
| Name | Instance label | Northwind SAP, US production |
| Web address | Base URL | `https://my300123-api.s4hana.example.com` |
| Sales organization | Setting | `1710` |
| Distribution channel | Setting | `10` |
| Division | Setting | `00` |
| Order type | Setting | `OR` (standard order) |
| Communication user | Setting | `PORTAL_COMM_USER` |
| Password | Secret | `••••••••` |

### 4.3 What the operator maps: our fields to SAP fields (sending an order)

SAP service: `API_SALES_ORDER_SRV`, entity `A_SalesOrder`, lines in `to_Item`.

| Our canonical field | SAP field | How | Example result |
|---|---|---|---|
| *(setting)* Order type | `SalesOrderType` | Copy setting | `OR` |
| *(setting)* Sales organization | `SalesOrganization` | Copy setting | `1710` |
| *(setting)* Distribution channel | `DistributionChannel` | Copy setting | `10` |
| *(setting)* Division | `OrganizationDivision` | Copy setting | `00` |
| `erp_customer_id` | `SoldToParty` | Copy | `17100001` |
| `client_reference` | `PurchaseOrderByCustomer` | Copy, max 35 characters | `CDW-PO-10422` |
| *(today's date)* | `CustomerPurchaseOrderDate` | Format as SAP date | `/Date(1741046400000)/` |
| `lines[].line_id` | `to_Item[].SalesOrderItem` | Line number times 10 | `10` |
| `lines[].product_key` | `to_Item[].Material` | Look up the SAP material number | `TG11-LAP14` |
| `lines[].quantity` | `to_Item[].RequestedQuantity` | Copy as text | `25` |
| `lines[].unit_of_measure` | `to_Item[].RequestedQuantityUnit` | Value map: `Unit` to `PC`, `Box` to `BOX` | `PC` |

### 4.4 What the operator maps: SAP fields to our fields (reading back)

| SAP field | Our canonical field | Example |
|---|---|---|
| `d.SalesOrder` | `erp_order_id` | `1000123` |
| `d.OverallSDProcessStatus` | Status input | `A` |
| `d.OverallOrdReltdBillgStatus` | Status input | `C` |
| `d.OverallSDDocumentRejectionSts` | Status input | `C` |
| `d.TotalCreditCheckStatus` | Status input | `B` |

### 4.5 What the operator maps: SAP status codes to our status

SAP status codes are single letters. Their standard meanings:

| SAP field | `A` | `B` | `C` |
|---|---|---|---|
| `OverallSDProcessStatus` (order processing) | Not yet processed | Partly processed | Completely processed |
| `OverallOrdReltdBillgStatus` (billing) | Not billed | Partly billed | Fully billed |
| `OverallSDDocumentRejectionSts` (rejection) | Nothing rejected | Partly rejected | Fully rejected |

`TotalCreditCheckStatus`: `A` approved, `B` not approved (credit hold), empty if not checked.

The rules, checked top to bottom, first match wins:

| # | When SAP says | Our status | Why |
|---|---|---|---|
| 1 | `OverallSDDocumentRejectionSts` = `C` | Cancelled | Every line was rejected, which is how SAP cancels an order |
| 2 | `OverallOrdReltdBillgStatus` = `C` | Closed | Fully invoiced |
| 3 | `TotalCreditCheckStatus` = `B` | No change | On credit hold, not confirmed yet |
| 4 | `OverallSDProcessStatus` = `A`, `B` or `C` | Confirmed | SAP accepted the order |
| 5 | anything else | No change | |

### 4.6 What the operator sets for errors

| SAP answer | Meaning | Treated as |
|---|---|---|
| HTTP 403 with `x-csrf-token: Required` | Token expired | Fetch a new token and retry once (built into the API style) |
| HTTP 401 | Wrong user or password | Permanent, alert operators: "Login failed" |
| HTTP 400, message contains "does not exist" | Unknown material or customer | Permanent. Reseller sees: "An item on this order is not available. Replace it and resubmit." |
| HTTP 400, other | Invalid data | Permanent |
| HTTP 429, 500, 502, 503, 504, timeout | SAP busy or down | Temporary, retry later |

SAP OData error bodies have this shape. The engine reads only `error.message.value`; the
`code` (SAP message class and number) differs by system and release, so the one below is
only an example:

```json
{
  "error": {
    "code": "V1/382",
    "message": { "lang": "en", "value": "Material TG99-XXX does not exist" }
  }
}
```

### 4.7 What is stored when the operator publishes

One row in `erp_profile_versions` for `SAP_S4`, version 1, status Published. Its JSON:

```json
{
  "erp_type": "SAP_S4",
  "api_style": "SAP_ODATA_V2",
  "auth": {
    "allowed_methods": ["BASIC", "OAUTH2_CLIENT_CREDENTIALS", "CLIENT_CERTIFICATE"],
    "default": "BASIC",
    "username_from": "settings.comm_user"
  },
  "instance_settings": {
    "sap_client":      { "label": "SAP client", "query_param": "sap-client", "required": false },
    "path_prefix":     { "label": "Path prefix", "default": "/sap/opu/odata/sap" },
    "timeout_seconds": { "label": "Timeout (seconds)", "default": 30, "min": 5, "max": 120 },
    "extra_headers":   { "label": "Extra headers", "default": {} },
    "proxy":           { "label": "Proxy or Cloud Connector", "required": false }
  },
  "connection_fields": [
    { "key": "label",          "label": "Name",                 "target": "LABEL" },
    { "key": "base_url",       "label": "Web address",          "target": "BASE_URL" },
    { "key": "sales_org",      "label": "Sales organization",   "target": "SETTING" },
    { "key": "dist_channel",   "label": "Distribution channel", "target": "SETTING" },
    { "key": "division",       "label": "Division",             "target": "SETTING" },
    { "key": "order_type",     "label": "Order type",           "target": "SETTING" },
    { "key": "comm_user",      "label": "Communication user",   "target": "SETTING" },
    { "key": "password",       "label": "Password",             "target": "SECRET" }
  ],
  "operations": {
    "find_existing": {
      "method": "GET",
      "path": "/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder",
      "query": {
        "$filter": "PurchaseOrderByCustomer eq '{client_reference}' and SoldToParty eq '{erp_customer_id}'",
        "$select": "SalesOrder"
      },
      "list_path": "$.d.results",
      "extract": { "erp_order_id": "$.SalesOrder" }
    },
    "submit": {
      "method": "POST",
      "path": "/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder",
      "body": {
        "SalesOrderType":            { "from": "settings.order_type" },
        "SalesOrganization":         { "from": "settings.sales_org" },
        "DistributionChannel":       { "from": "settings.dist_channel" },
        "OrganizationDivision":      { "from": "settings.division" },
        "SoldToParty":               { "from": "erp_customer_id" },
        "PurchaseOrderByCustomer":   { "from": "client_reference", "max_length": 35 },
        "CustomerPurchaseOrderDate": { "from": "today", "format": "SAP_DATE" },
        "to_Item": {
          "each": "lines",
          "map": {
            "SalesOrderItem":        { "calc": "line_id * 10", "format": "text" },
            "Material":              { "from": "product_key", "lookup": "material_xref" },
            "RequestedQuantity":     { "from": "quantity", "format": "text" },
            "RequestedQuantityUnit": { "from": "unit_of_measure", "value_map": { "Unit": "PC", "Box": "BOX" } }
          }
        }
      },
      "extract": { "erp_order_id": "$.d.SalesOrder" },
      "timeout_seconds": 30
    },
    "fetch_status": {
      "method": "GET",
      "path": "/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder('{erp_order_id}')",
      "query": { "$select": "SalesOrder,OverallSDProcessStatus,OverallOrdReltdBillgStatus,OverallSDDocumentRejectionSts,TotalCreditCheckStatus" },
      "extract": {
        "process":   "$.d.OverallSDProcessStatus",
        "billing":   "$.d.OverallOrdReltdBillgStatus",
        "rejection": "$.d.OverallSDDocumentRejectionSts",
        "credit":    "$.d.TotalCreditCheckStatus"
      }
    }
  },
  "status_rules": [
    { "when": { "rejection": ["c"] },          "then": "CANCELLED" },
    { "when": { "billing":   ["c"] },          "then": "CLOSED" },
    { "when": { "credit":    ["b"] },          "then": "NO_CHANGE" },
    { "when": { "process":   ["a", "b", "c"] }, "then": "CONFIRMED" }
  ],
  "errors": {
    "transient": [429, 500, 502, 503, 504, "TIMEOUT", "CONNECTION"],
    "terminal":  [400, 401, 404],
    "body_rules": [
      { "path": "$.error.message.value", "contains": "does not exist", "then": "terminal",
        "reseller_message": "An item on this order is not available. Replace it and resubmit." }
    ]
  }
}
```

Status values are compared in lower case, which is why the rules say `c` for SAP's `C`.

---

## 5. Flow B: Connecting a second SAP system

Northwind also runs a European SAP system. It uses the same SAP profile, logs in
differently, and has two mapping differences.

### 5.0 What an SAP instance can change, and what it cannot

| Tier | What can differ | Where it is set | Who approves | In the first release? |
|---|---|---|---|---|
| 1. Instance settings | Login method (from the methods the profile allows), SAP client (`sap-client`), path prefix, timeout, extra headers, proxy or Cloud Connector | The instance's connection form | Operator; "Test connection" must pass | Yes |
| 2. Mapping differences | Fields, status rules, defaults, lookups, query parameters, extracted values | The instance override | Approver, after a dry run | Yes |
| 2a. Advanced differences | A different path for one operation (for example a customer's own `Z` service), extra error rules and messages | The instance override, marked "Advanced" | Approver, after a dry run | **Open question**: add when a real customer needs it |
| 3. A different way of talking | A different API style (for example SAP ECC through BAPI/RFC instead of OData) | A separate ERP type, started with "Copy from SAP S/4HANA" | Approver, same as a new ERP | Yes, as a new ERP type |

The rule: if the instance talks the same way and only details differ, it is tier 1 or 2.
If it talks a different way, it is a separate ERP type. Otherwise "SAP S/4HANA" would mean
several unrelated integrations, and nobody could tell what a change to the standard profile
would break.

### 5.1 What the operator types

| Field | US production (first instance) | EU production (new instance) |
|---|---|---|
| Name | Northwind SAP, US production | Northwind SAP, EU production |
| Web address | `https://my300123-api.s4hana.example.com` | `https://my300456-api.s4hana.example.com` |
| Sales organization | `1710` | `1010` |
| Distribution channel | `10` | `20` |
| Division | `00` | `00` |
| Order type | `OR` | `OR` |
| Login method | Basic | OAuth 2 client credentials |
| Communication user | `PORTAL_COMM_USER` | *(not used)* |
| Password | `••••••••` | *(not used)* |
| Token URL | *(not used)* | `https://eu-auth.example.com/oauth/token` |
| Client ID | *(not used)* | `portal-eu-client` |
| Client secret | *(not used)* | `••••••••` |
| SAP client | *(default)* | `100` |
| Timeout | 30 seconds | 45 seconds |

The login method and SAP client are tier 1 settings: they are typed in the connection form
and need no approver.

Differences for EU production only:

1. Send the end customer in the custom field `YY1_EndCustomer_SDH`. (In SAP S/4HANA, custom
   fields created by key users start with `YY1_`, and `_SDH` means "sales document header".)
2. Delivery block reason `01` means the order is on hold: no status change.

### 5.2 What is stored

Row in `erp_instances` (existing table):

| Column | Value |
|---|---|
| `erp_instance_id` | `inst_eu01` |
| `erp_type` | `SAP_S4` |
| `label` | Northwind SAP, EU production |
| `base_url` | `https://my300456-api.s4hana.example.com` |
| `credentials` | `{"sales_org": "1010", "dist_channel": "20", "division": "00", "order_type": "OR", "token_url": "https://eu-auth.example.com/oauth/token", "client_id": "portal-eu-client"}` |
| `auth_type` | `OAUTH2_CLIENT_CREDENTIALS` (existing column, must be one of the profile's `allowed_methods`) |
| `instance_settings` *(new column)* | `{"sap_client": "100", "timeout_seconds": 45}` |
| `secret_ref` | `secret://erp/inst_eu01` (the client secret itself is in the secret store) |
| `status` | `ACTIVE` |
| `profile_version` *(new column)* | `1` |
| `override_version` *(new column)* | `1` |

Row in `erp_instance_overrides`, version 1. It holds only the two differences:

```json
{
  "operations": {
    "submit": {
      "body": {
        "YY1_EndCustomer_SDH": { "from": "parties.end_customer_name", "max_length": 40 }
      }
    },
    "fetch_status": {
      "query": { "$select": "SalesOrder,OverallSDProcessStatus,OverallOrdReltdBillgStatus,OverallSDDocumentRejectionSts,TotalCreditCheckStatus,DeliveryBlockReason" },
      "extract": { "delivery_block": "$.d.DeliveryBlockReason" }
    }
  },
  "status_rules_extra": [
    { "when": { "delivery_block": ["01"] }, "then": "NO_CHANGE" }
  ]
}
```

### 5.3 How the two are combined

- The override is laid over the standard profile key by key. A key in the override replaces
  the same key in the profile. A `null` removes a key.
- `status_rules_extra` is checked **before** the standard status rules.
- An override may change request bodies, query parameters, extracted values, status rules,
  defaults and lookups (tier 2). Paths and error rules are tier 2a, an open question, and are
  rejected on save until that is decided. The login method and connection details are not in
  the override at all: they are instance settings (tier 1).
- Every request from this instance gets `sap-client=100` added and uses a 45-second timeout,
  taken from the instance settings, e.g.
  `GET /sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder('1000123')?sap-client=100`.

---

## 6. Flow C: An order goes into SAP

### 6.1 What comes in: our internal order

CDW's order for 25 laptops and 25 docks, for its customer Lakeside Medical Group, routed to
Northwind's EU SAP:

```json
{
  "order_id": "ord_91c2",
  "client_reference": "CDW-PO-10422",
  "erp_customer_id": "10100007",
  "ship_to": "AMS-DC-01",
  "parties": { "end_customer_name": "Lakeside Medical Group", "subsidiary_id": "sub_eu" },
  "lines": [
    { "line_id": "1", "product_key": "NW-LAP-14", "quantity": "25", "unit_of_measure": "Unit",
      "unit_price": { "amount": "1180.00", "currency": "EUR" } },
    { "line_id": "2", "product_key": "NW-DOCK-U4", "quantity": "25", "unit_of_measure": "Unit",
      "unit_price": { "amount": "189.00", "currency": "EUR" } }
  ]
}
```

Product lookup (`material_xref`), our product to SAP material:

| Our `product_key` | SAP `Material` |
|---|---|
| `NW-LAP-14` | `TG11-LAP14` |
| `NW-DOCK-U4` | `TG12-DOCKU4` |

### 6.2 What the engine does, step by step

| Step | What happens | Result |
|---|---|---|
| 1 | Load instance `inst_eu01` | SAP profile v1, override v1, login OAuth 2, SAP client `100` |
| 2 | Combine profile and override | `YY1_EndCustomer_SDH` added |
| 3 | Get an OAuth access token from the token URL (reused until it expires) | Token received |
| 4 | Duplicate check: search SAP by `PurchaseOrderByCustomer` and `SoldToParty` | No match, so continue |
| 5 | Build the SAP body from the mapping | See 6.3 |
| 6 | Fetch a CSRF token from SAP | Token received |
| 7 | Send the create request | HTTP 201 |
| 8 | Read `d.SalesOrder` from the answer | `erp_order_id = 1000123` |
| 9 | Store the event | See 6.5 |

### 6.3 What the engine sends to SAP

OAuth token request (the client secret comes from the secret store):

```http
POST /oauth/token HTTP/1.1
Host: eu-auth.example.com
Content-Type: application/x-www-form-urlencoded

grant_type=client_credentials&client_id=portal-eu-client&client_secret=••••
```

CSRF token request:

```http
GET /sap/opu/odata/sap/API_SALES_ORDER_SRV/?sap-client=100 HTTP/1.1
Host: my300456-api.s4hana.example.com
Authorization: Bearer ••••
x-csrf-token: Fetch
```

Create request:

```http
POST /sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder?sap-client=100 HTTP/1.1
Host: my300456-api.s4hana.example.com
Authorization: Bearer ••••
x-csrf-token: ••••
Content-Type: application/json
Accept: application/json

{
  "SalesOrderType": "OR",
  "SalesOrganization": "1010",
  "DistributionChannel": "20",
  "OrganizationDivision": "00",
  "SoldToParty": "10100007",
  "PurchaseOrderByCustomer": "CDW-PO-10422",
  "CustomerPurchaseOrderDate": "/Date(1741046400000)/",
  "YY1_EndCustomer_SDH": "Lakeside Medical Group",
  "to_Item": [
    { "SalesOrderItem": "10", "Material": "TG11-LAP14",  "RequestedQuantity": "25", "RequestedQuantityUnit": "PC" },
    { "SalesOrderItem": "20", "Material": "TG12-DOCKU4", "RequestedQuantity": "25", "RequestedQuantityUnit": "PC" }
  ]
}
```

Prices are not sent: SAP prices the order from its own conditions. If Northwind wants our
price sent, the operator maps `unit_price` to a price condition in `to_PricingElement`.

### 6.4 What SAP answers

```json
{
  "d": {
    "SalesOrder": "1000123",
    "SalesOrderType": "OR",
    "SoldToParty": "10100007",
    "PurchaseOrderByCustomer": "CDW-PO-10422",
    "OverallSDProcessStatus": "A",
    "TotalCreditCheckStatus": "A"
  }
}
```

### 6.5 What we store

An event in the existing `events` table. The `mapping` part is new: it records exactly which
configuration was used, so a retry or an audit uses or explains the same rules.

```json
{
  "type": "SentToErp",
  "order_id": "ord_91c2",
  "erp_instance_id": "inst_eu01",
  "erp_order_id": "1000123",
  "mapping": { "profile": "SAP_S4", "profile_version": 1, "override_version": 1 },
  "occurred_at": "2025-03-04T09:02:11Z"
}
```

CDW's portal screen shows "Sent to ERP" and then "Confirmed". It never shows "SAP", the
instance or `1000123`.

---

## 7. Flow D: Reading the order's status back from SAP

The portal asks SAP for order `1000123` every few minutes.

### 7.1 What the engine asks

```http
GET /sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder('1000123')?$select=SalesOrder,OverallSDProcessStatus,OverallOrdReltdBillgStatus,OverallSDDocumentRejectionSts,TotalCreditCheckStatus,DeliveryBlockReason&sap-client=100 HTTP/1.1
```

### 7.2 What SAP answers, and what we do, over several days

| Day | SAP answer | Rule that matches | Our status | Shown to CDW |
|---|---|---|---|---|
| 1 | `DeliveryBlockReason: "01"`, `OverallSDProcessStatus: "A"` | EU rule: delivery block `01` | No change | Sent to ERP |
| 2 | `DeliveryBlockReason: ""`, `OverallSDProcessStatus: "A"` | Rule 4 | Confirmed | Confirmed |
| 6 | `OverallSDProcessStatus: "C"`, `OverallOrdReltdBillgStatus: "A"` | Rule 4 | No change (already Confirmed) | Confirmed |
| 9 | `OverallOrdReltdBillgStatus: "C"` | Rule 2 | Closed | Closed |

If SAP returns a combination no rule covers, nothing changes and operators get a warning:
"Northwind SAP, EU production returned a status the mapping does not cover."

---

## 8. Flow E: Reading deliveries and invoices from SAP

Deliveries and invoices are separate documents in SAP. The portal adds them to the order's
delivered and invoiced quantities.

### 8.1 Deliveries

SAP service `API_OUTBOUND_DELIVERY_SRV`, entity `A_OutbDeliveryItem`.

| SAP field | Our canonical field |
|---|---|
| `DeliveryDocument` | `shipment.erp_shipment_id` |
| `Material` | `shipment.lines[].product_key` (reverse lookup: `TG11-LAP14` to `NW-LAP-14`) |
| `ActualDeliveryQuantity` | `shipment.lines[].quantity` |

Request: `GET .../A_OutbDeliveryItem?$filter=ReferenceSDDocument eq '1000123'&sap-client=100`

SAP answer:

```json
{
  "d": {
    "results": [
      { "DeliveryDocument": "80000456", "Material": "TG11-LAP14",  "ActualDeliveryQuantity": "25", "DeliveryQuantityUnit": "PC" },
      { "DeliveryDocument": "80000456", "Material": "TG12-DOCKU4", "ActualDeliveryQuantity": "20", "DeliveryQuantityUnit": "PC" }
    ]
  }
}
```

Result: one shipment `80000456` with 25 laptops and 20 docks. CDW sees 5 docks still to come.

### 8.2 Invoices

SAP service `API_BILLING_DOCUMENT_SRV`, entity `A_BillingDocumentItem`.

| SAP field | Our canonical field |
|---|---|
| `BillingDocument` | `invoice.erp_invoice_id` and `invoice.number` |
| `Material` | `invoice.lines[].product_key` (reverse lookup) |
| `BillingQuantity` | `invoice.lines[].quantity` |

Request: `GET .../A_BillingDocumentItem?$filter=SalesDocument eq '1000123'&sap-client=100`

---

## 9. Flow F: Changing the mapping by asking the AI

### 9.1 What the operator types

On the EU production differences screen:

> SAP rejects our PO numbers when they are longer than 20 characters in EU. Cut them to 20,
> and keep the end of the number, not the start.

The AI checks its understanding before proposing anything:

> **AI:** I'll keep the last 20 characters. Two examples:
>
> - `CDW-PO-10422` (12 characters) stays `CDW-PO-10422`.
> - `CDW-PO-2025-EUROPE-0001234567` (29 characters) becomes `25-EUROPE-0001234567`.
>
> Is that right?
>
> **Operator:** Yes.

### 9.2 What is stored

Row in `ai_change_proposals`:

| Column | Value |
|---|---|
| `proposal_id` | `aip_204` |
| `scope` | Override for `inst_eu01`, draft version 2 |
| `request_text` | The operator's message, word for word |
| `status` | `APPLIED` |
| `decided_by` | `a.rao` |

The change it applies to the draft:

```json
{
  "operations": {
    "submit": {
      "body": {
        "PurchaseOrderByCustomer": {
          "from": "client_reference",
          "calc": "$substring(client_reference, -20)",
          "description": "Keep the last 20 characters of the reseller's PO number"
        }
      }
    }
  }
}
```

The saved test examples, run again on every later change:

| Input `client_reference` | Expected `PurchaseOrderByCustomer` |
|---|---|
| `CDW-PO-10422` | `CDW-PO-10422` |
| `CDW-PO-2025-EUROPE-0001234567` | `25-EUROPE-0001234567` |

### 9.3 How it is used

- The change sits in draft version 2 until an approver publishes it.
- New orders to EU production then record `override_version: 2`.
- Order `ord_91c2`, sent earlier, keeps version 1.

---

## 10. Flow G: Setting up CDW to send purchase orders

### 10.1 What CDW sends as a sample

CDW agrees to send an Excel file from its purchasing system. Sheet `PurchaseOrder`:

| Row | A | B | C | D | E |
|---|---|---|---|---|---|
| 1 | CDW Purchase Order | | | | |
| 2 | PO Number | CDW-PO-10422 | PO Date | 2025-03-04 | |
| 3 | Ship To | Lakeside Medical Group, 200 Harbor Way, Amsterdam | Ship-To Code | AMS-DC-01 | |
| 4 | **CDW Part #** | **Mfr Part #** | **Description** | **Qty** | **Unit Cost (EUR)** |
| 5 | 7723410 | NW-LAP-14 | Northwind 14in laptop | 25 | 1180.00 |
| 6 | 7723418 | NW-DOCK-U4 | Northwind USB4 dock | 25 | 189.00 |

### 10.2 What the AI proposes and the operator confirms

| CDW field (cell or column) | Our canonical field | How |
|---|---|---|
| `B2` PO Number | `client_reference` | Copy |
| `D2` PO Date | *(kept on the intake)* | Read as date |
| `D3` Ship-To Code | `ship_to` | Copy |
| `B3` Ship To (text before the first comma) | `parties.end_customer_name` | Split on comma, keep first part |
| Column **Mfr Part #** | `lines[].product_key` | Look up in CDW's product list |
| Column **Qty** | `lines[].quantity` | Copy |
| Column **Unit Cost (EUR)** | `lines[].unit_price` | Copy, currency EUR |
| Column **CDW Part #** | *(not used)* | Kept for reference only |
| Column **Description** | *(not used)* | Shown in review only |

Not taken from the file: `erp_customer_id` and which SAP system. Those come from CDW's
verified setup, so a file can never put an order on another reseller's account.

### 10.3 What is stored

Row in `po_senders`:

| Column | Value |
|---|---|
| `sender_id` | `snd_cdw_xlsx` |
| `reseller` | CDW |
| `name` | CDW, Excel from purchasing system |
| `channel` | Intake API |
| `format` | Excel |
| `status` | Active |
| `auto_create` | Off |
| `clean_run` | 0 of 10 |

Sender profile, version 1:

```json
{
  "format": "XLSX",
  "parse": {
    "sheet": "PurchaseOrder",
    "header_fields": {
      "po_number":    { "cell": "B2" },
      "po_date":      { "cell": "D2", "type": "DATE" },
      "ship_to_text": { "cell": "B3" },
      "ship_to_code": { "cell": "D3" }
    },
    "lines": {
      "header_row": 4,
      "stop_at": "first_empty_row",
      "columns": {
        "mfr_part":  "Mfr Part #",
        "quantity":  "Qty",
        "unit_cost": "Unit Cost (EUR)"
      }
    }
  },
  "map": {
    "client_reference":          { "from": "po_number" },
    "ship_to":                   { "from": "ship_to_code" },
    "parties.end_customer_name": { "from": "ship_to_text", "split": ",", "take": 0 },
    "lines": {
      "each": "lines",
      "map": {
        "product_key": { "from": "mfr_part", "lookup": "product_xref" },
        "quantity":    { "from": "quantity" },
        "unit_price":  { "from": "unit_cost", "currency": "EUR" }
      }
    }
  },
  "checks": {
    "duplicate_key": "client_reference",
    "price_tolerance_percent": 2,
    "max_quantity_per_line": 500,
    "unknown_product": "REVIEW"
  }
}
```

Rows in `product_xref` for CDW:

| Reseller | CDW code | Our `product_key` | Confirmed by |
|---|---|---|---|
| CDW | `NW-LAP-14` | `NW-LAP-14` | a.rao |
| CDW | `NW-DOCK-U4` | `NW-DOCK-U4` | a.rao |

If CDW later sends JSON instead, only the `parse` part changes, for example
`"po_number": { "path": "$.poNumber" }` and `"lines": { "list_path": "$.items" }`. The `map`
and `checks` parts stay the same.

---

## 11. Flow H: CDW sends a purchase order

### 11.1 What arrives

```http
POST /intake/v1/purchase-orders HTTP/1.1
Authorization: Bearer ••••
Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet

<the Excel file>
```

Our immediate answer:

```json
{ "intake_id": "int_5520", "status": "RECEIVED" }
```

### 11.2 What the engine does, step by step

| Step | What happens | Result |
|---|---|---|
| 1 | Check who is sending | CDW's API client, sender `snd_cdw_xlsx` |
| 2 | File checks: real file type, size, malware scan, macros never run | Passed |
| 3 | Save the file and create the intake record | `int_5520`, Received |
| 4 | Read the file with sender profile v1, no AI | PO `CDW-PO-10422`, 2 lines |
| 5 | Map to our internal order and look up products | `NW-LAP-14`, `NW-DOCK-U4` |
| 6 | Add customer number and SAP system from CDW's setup | `10100007`, EU production |
| 7 | Run checks: duplicate, products, quantities, prices within 2% | All pass |
| 8 | Auto-create is off | Goes to review: "Auto-create is off for this sender" |
| 9 | Operator clicks Create order | Order `ord_91c2` created, then Flow C sends it to SAP |

### 11.3 What is stored

Row in `po_intakes`:

| Column | Value |
|---|---|
| `intake_id` | `int_5520` |
| `sender_id` | `snd_cdw_xlsx` |
| `file_ref` | `files/po/int_5520.xlsx` |
| `profile_version` | `1` |
| `status` | Order created |
| `order_id` | `ord_91c2` |

What was read, and from where, which the review screen uses to highlight cells:

```json
{
  "client_reference":          { "value": "CDW-PO-10422",           "source": "PurchaseOrder!B2" },
  "ship_to":                   { "value": "AMS-DC-01",              "source": "PurchaseOrder!D3" },
  "parties.end_customer_name": { "value": "Lakeside Medical Group", "source": "PurchaseOrder!B3" },
  "lines": [
    { "product_key": { "value": "NW-LAP-14",  "source": "PurchaseOrder!B5" },
      "quantity":    { "value": "25",         "source": "PurchaseOrder!D5" },
      "unit_price":  { "value": "1180.00",    "source": "PurchaseOrder!E5" } },
    { "product_key": { "value": "NW-DOCK-U4", "source": "PurchaseOrder!B6" },
      "quantity":    { "value": "25",         "source": "PurchaseOrder!D6" },
      "unit_price":  { "value": "189.00",     "source": "PurchaseOrder!E6" } }
  ]
}
```

### 11.4 When a purchase order does not pass

A later CDW order has a part we do not know and a price that is too high:

| Issue | Message the operator sees |
|---|---|
| Unknown product | Line 3: product `NW-MON-27` is not in CDW's product list. Match it to one of our products. |
| Price out of range | Line 1: unit cost 1250.00 EUR is 5.9% above the quote price 1180.00 EUR. The limit is 2%. |

When the operator matches `NW-MON-27`, a new `product_xref` row is saved, so the next order
with that part passes on its own. After 10 clean orders in a row, an approver can turn
auto-create on for CDW.

---

## 12. Where everything is stored

| Table | Holds | New or existing |
|---|---|---|
| `erp_instances` | Each SAP system: address, login method, settings, `secret_ref`, status, versions in use | Existing, 3 new columns (`instance_settings`, `profile_version`, `override_version`) |
| Secret store | Passwords and tokens | Existing |
| `events` | Each order's history, including which mapping versions were used | Existing, new `mapping` part |
| `erp_profiles` | One row per kind of ERP, e.g. `SAP_S4` | New |
| `erp_profile_versions` | Each version of the ERP profile JSON | New |
| `erp_instance_overrides` | Each version of an instance's differences | New |
| `material_xref` | Our product to the ERP's product number | New |
| `ai_change_proposals` | Each AI request, its change and the decision | New |
| `po_senders` | Each reseller sender, e.g. CDW Excel | New |
| `po_sender_profile_versions` | Each version of a sender profile | New |
| `product_xref` | A reseller's product code to ours | New |
| `po_intakes` | Each received purchase order, what was read, issues, result | New |
| File store | The original purchase order files | New |

Rules for every versioned table: one draft at a time, published versions never change, and
rolling back copies an old version into a new version number.

## 13. What is code and what is configuration

| Written once as code | Set up per ERP, instance or reseller as configuration |
|---|---|
| The engine: combine, build request, send, sort errors, read answer | SAP paths, field mappings, value maps |
| Built-in API styles, including SAP OData V2 (CSRF token, `d` wrapper, SAP dates) | Which API style |
| Built-in login methods, including client certificate | Which methods a profile allows, and which one each instance uses |
| File readers for JSON, XML, CSV and Excel | Sheet, header row, columns, cells, paths |
| Calculator for calculated values | Calculations and their test examples |
| Business checks | Price tolerance, limits, defaults |
| Profile validation | Status rules and error rules |
