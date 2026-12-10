# UI design brief: onboarding a new ERP and a new ERP instance by configuration

**Audience:** an external design or UI-generation tool with no knowledge of this product.
Everything it needs is in this file.

**Status:** proposed. The configuration-driven approach described here is not built yet and
its behavior is not yet a confirmed requirement. Items marked *(proposed)* need product sign-off.

**What to produce:** clickable HTML/CSS (or React) mock screens for the operator admin app,
light and dark theme, using only the design tokens in section 9. Use fictional sample data.

---

## 1. Product context

The product is an **order portal**. Resellers (companies that resell products) place sales
orders in the portal. The portal sends each order into the supplier's **ERP** (the business
system that holds sales orders, deliveries and invoices, e.g. Odoo, NetSuite, SAP). The
portal then keeps reading the ERP to learn the order's status, its deliveries (shipments)
and its invoices, and shows those to the reseller.

The portal speaks one internal, ERP-neutral language called the **canonical order** (fields
listed in section 6). Every ERP names things differently. A **mapping** translates between
the canonical order and one ERP's fields and status values.

Today, adding a new ERP needs a developer to write 500 to 600 lines of code. The goal of
these screens is that an **operator** can add a new ERP, and connect new instances of it,
**through configuration in the UI, without code**, in most cases.

There are two separate apps:

- **Reseller portal:** used by resellers. Out of scope for this brief.
- **Operator admin:** used by the platform's own staff. **All screens in this brief belong
  here.**

**Hard rule:** the reseller portal must never show an ERP name, ERP instance or ERP record
ID. The operator admin may show them. Nothing designed here may leak into reseller screens.

## 2. Users and roles

| Role | Who | What they can do on these screens |
|---|---|---|
| Integration operator | Platform staff who connect ERPs | Create and edit ERP types, ERP instances and mappings as drafts; run tests |
| Integration approver *(proposed)* | Senior integration staff | Everything above, plus publish (activate) a mapping version and roll back |
| Order operations | Staff who handle stuck orders | Read-only view of mappings; see which mapping version an order used |

Show a read-only state for users without edit or publish rights (disabled buttons with a
short reason, e.g. "Only an integration approver can publish").

## 3. Glossary (use these exact terms in the UI)

| Term | Meaning |
|---|---|
| **ERP type** | A kind of ERP product, e.g. "Odoo" or "Acme ERP". Defined once. Holds the **ERP profile**. |
| **ERP profile** | The configuration for an ERP type: how to call its API, how to authenticate, the field mapping, the status mapping and error handling. Versioned. |
| **ERP instance** | One real installation of an ERP type that we connect to, e.g. "Customer A's Odoo, production". Has its own address and credentials. Many instances can share one ERP type. |
| **Instance override** | Optional per-instance changes on top of the ERP profile, e.g. a custom field or an extra status value used only by that instance. |
| **Effective mapping** | ERP profile plus instance override. This is what an order actually uses. |
| **Canonical field** | A field in the portal's own ERP-neutral order (section 6). |
| **ERP field** | A field in the ERP's API request or response. The operator **picks it from a tree built from a sample response** and never types a path. On screen it is shown as a readable path, e.g. `data[].lines[].qty` (`[]` means "each item of a list"). Underneath, the product stores the exact JSONPath (`$.data[*].lines[*].qty`) for JSON APIs or XPath (`//Order/Lines/Line/Qty`) for SOAP/XML. Show the stored form only in an "Advanced" toggle. |
| **List path** | For a response that holds many records, where the records start, e.g. `data` in `{"data": [...], "next": "..."}`. Picked from the same tree. Needed because most APIs wrap their lists in an object. |
| **Operation** | One thing the portal asks an ERP to do (section 5). |
| **Built-in login method** | A way of logging in to an ERP that ships with the product, e.g. Basic, OAuth 2 browser login or request signing (full list in section 5a). The operator picks one from a list and fills in its settings. Some ERPs need calculations or multi-step exchanges to log in, and those cannot be written as configuration, so the product provides them ready-made. |
| **Built-in API style** | The message format the ERP speaks: REST/JSON, JSON-RPC or SOAP/XML. Ships with the product. The operator picks one. |
| **Dry run** | Running a mapping against sample data without touching any real order. |
| **Version** | Each publish of a profile or override creates a numbered, immutable version (v1, v2, ...). |

## 4. The two journeys

### Journey A: a new ERP type comes in

Trigger: a customer uses an ERP the portal has never connected to.

1. **Triage.** The operator answers a short questionnaire about the ERP (section 7.2,
   step 1). The screen then tells them which case applies:
   - **Configuration only (the normal case):** the ERP uses a built-in API style and a
     built-in login method. No developer is involved at any point.
   - **Needs a new login method (rare):** the ERP logs in in a way none of the built-in
     methods covers. The flow can still be saved as a draft. The screen names what is
     missing and says that the product team adds it once, after which every ERP using that
     method is configuration only.
2. **Define the connection form:** which fields an operator must fill in when adding an
   instance of this ERP (address, database name, API key, etc.).
3. **Configure operations:** for each operation, the HTTP method, the path, the request body
   and where to find values in the response.
4. **Map fields:** canonical fields to ERP fields (outbound) and ERP fields to canonical
   fields (inbound).
5. **Map statuses:** ERP status values to canonical statuses.
6. **Configure errors and retries:** which errors are temporary (retry) and which are
   permanent (reject the order).
7. **Test:** upload recorded sample responses, or point at a sandbox instance, and dry-run
   every operation. See the request that would be sent and the mapped result.
8. **Review and publish** version v1. The ERP type becomes **Active** and can be chosen
   when adding an instance.

### Journey B: a new instance of an existing ERP type comes in

Trigger: a new customer, or a new environment, uses an ERP type that is already Active.

1. **Pick the ERP type** from Active ERP types. If it is not listed, link to Journey A.
2. **Fill in the connection form**, which is generated from the ERP type's field
   definitions (step A2). Secrets are entered once and never shown again.
3. **Test connection.** Show success or a plain error with what to do.
4. **Optional: add instance overrides** for anything this instance does differently:
   custom fields, extra or renamed status values, default values (company, warehouse,
   price list), product or customer lookup keys.
5. **Dry-run** the effective mapping against this instance's live sample data. Block
   activation if the instance returns a status value the mapping does not cover.
6. **Activate.** The instance goes from **Onboarding** to **Active** and can receive orders.

Later, an operator can edit an instance's overrides (draft, test, publish, roll back)
without affecting other instances or orders already sent.

## 5. Operations an ERP profile configures

Each operation can be **Supported** or **Not supported** (e.g. an ERP with no invoice API).
Submit and Read status are always required.

| Operation | Direction | What it does | Request needs | Response must provide |
|---|---|---|---|---|
| Submit order | Out, then in | Create a sales order in the ERP | Canonical order mapped to ERP body | ERP order ID |
| Find existing order *(duplicate check)* | Out, then in | Search the ERP by our order reference before creating, so a retried order is not created twice | Our `order_id` | ERP order ID if found, else nothing |
| Read status | Out, then in | Read the order's current status | ERP order ID | One or more status fields |
| List deliveries | Out, then in | Read done deliveries (shipments) for the order | ERP order ID | Per delivery: ERP delivery ID, lines (product, quantity), carrier, tracking number, proof of delivery |
| List invoices | Out, then in | Read posted invoices for the order | ERP order ID | Per invoice: ERP invoice ID, invoice number, lines (product, quantity) |
| Cancel order | Out, then in | Cancel the order in the ERP | ERP order ID | Success or failure |
| Discover existing orders | Out, then in | Import orders that were created directly in the ERP for a customer | ERP customer ID | Per order: ERP order ID, customer reference, lines (product, quantity, unit price, currency), ERP company ID |

Per operation the operator configures:

- **Method** (GET, POST, PUT, PATCH, DELETE) and **path template**, e.g.
  `/api/v2/sales-orders/{{erp_order_id}}`.
- **Query parameters** and **headers** (name and value template).
- **Request body template** (JSON), built from the field mapping. Show both the template and
  a live preview filled with sample data.
- **Response extraction:** for each required value, pick the ERP field from the
  sample-response tree (e.g. ERP order ID = `id`). Show the tree beside the form, built from
  a pasted, uploaded or fetched sample response. For list operations, also pick the list path.
  Accept a sample that is either a list or an object that wraps a list.
- **List handling** for list responses: path to the list, and pagination style (none, page
  number, offset, cursor or next link) with its parameters.
- **Timeout** in seconds.

## 5a. Built-in login methods and API styles

Shown to the operator as a plain list to choose from. Each method has its own settings form.
Settings marked *secret* are stored encrypted and never shown again.

| Login method | Typical ERPs | Settings on the ERP type | Settings on each instance |
|---|---|---|---|
| None | Internal test systems | none | none |
| API key in header | Many REST ERPs | Header name (default `X-API-Key`) | API key *(secret)* |
| Basic | Odoo, ERPNext | none | User name; password *(secret)* |
| Bearer token | Many REST ERPs | none | Token *(secret)* |
| OAuth 2 client credentials | SAP, Dynamics 365 | Token URL; scope | Client ID; client secret *(secret)* |
| OAuth 2 browser login | QuickBooks, Xero | Authorize URL; token URL; scopes | Client ID; client secret *(secret)*; then a **Sign in to the ERP** button (see 7.4) |
| Request signing (OAuth 1.0a) | NetSuite | Signature method (HMAC-SHA256); realm source | Account ID; consumer key; consumer secret *(secret)*; token ID; token secret *(secret)* |
| Session login | Older ERPs | Login path; where the user name and password go in the body; where to read the session token or cookie; logout path (optional) | User name; password *(secret)* |
| Client certificate (mutual TLS) | On-premise SAP, some government or banking systems | none | Certificate and private key *(secret)*; optional password *(secret)* |

**Login per instance.** An ERP type does not fix one login method. It lists the methods its
instances may use (**Allowed login methods**, multi-select, with one marked as default). Each
instance then picks one of those in its connection form (7.4). Example: SAP S/4HANA allows
Basic, OAuth 2 client credentials and Client certificate. The US system uses Basic, the EU
system uses OAuth 2.

| API style | What the operator configures |
|---|---|
| REST/JSON | Method, path, query, headers, JSON body template, JSONPath extraction (section 5) |
| JSON-RPC | Endpoint path, method name, params template, JSONPath extraction from `result` |
| SOAP/XML | Endpoint, SOAP action, XML envelope template, XPath extraction |
| SAP OData V2 | Same as REST/JSON. The style also handles SAP's CSRF token, the `{"d": ...}` response wrapper and SAP dates (`/Date(...)/`), so the operator never configures them. |

The UI shows the settings fields only for the chosen method. The ERP type and the instance
each see only their own column.

The API style is fixed per ERP type. An installation that talks a different way (for example
SAP ECC through BAPI/RFC instead of SAP S/4HANA through OData) is a separate ERP type. Offer
**Copy from an existing ERP type** on the Add ERP type screen so it does not start empty.

## 5b. What an instance can change

| Tier | What can differ per instance | Where | Who approves | First release |
|---|---|---|---|---|
| 1. Instance settings | Login method (from the allowed list), the ERP's own settings (e.g. SAP client), path prefix, timeout, extra headers, proxy | Connection form (7.4) | Operator; Test connection must pass | Yes |
| 2. Mapping differences | Field mappings, status rules, defaults, lookups, query parameters, extracted values | Overrides editor (7.9) | Approver, after a dry run | Yes |
| 2a. Advanced differences | A different path for one operation (e.g. a customer's own service), extra error rules and messages | Overrides editor, Advanced section | Approver, after a dry run | Open question (section 12) |
| 3. A different way of talking | A different API style | A separate ERP type | Approver | Yes, as a new ERP type |

The ERP type decides which instance settings exist (**Instance settings** list on the ERP
type, with label, default and limits).

## 6. Canonical fields (the left side of every mapping)

Show these grouped, with type and a one-line meaning on hover or in a side panel. Fields
marked *operator-only* must be visibly tagged.

### 6.1 Order (outbound, sent on Submit order)

| Field | Type | Meaning |
|---|---|---|
| `order_id` | text | Portal's order ID. Also the duplicate-check key. |
| `client_reference` | text | Reseller's own reference (PO number). Not unique. |
| `erp_customer_id` | text | The customer's ID in this ERP. *Operator-only.* |
| `ship_to` | text | Delivery address key |
| `parties.end_customer_name` | text | End customer's name |
| `parties.subsidiary_id` | text | Selling subsidiary or company |
| `parties.quote_id` | text | Quote the order came from |
| `subtotal` | money (amount, currency) | Order subtotal |

### 6.2 Order line (outbound, repeated per line)

| Field | Type | Meaning |
|---|---|---|
| `lines[].line_id` | text | Line ID within the order |
| `lines[].product_key` | text | Portal's product ID. Usually needs a lookup to the ERP's product ID. |
| `lines[].quantity` | decimal | Ordered quantity |
| `lines[].unit_of_measure` | text | Unit of the quantity |
| `lines[].kind` | PHYSICAL or LICENSE | Line type |
| `lines[].unit_price` | money | Unit price |
| `lines[].line_discount` | money | Discount on the line |
| `lines[].tax_rates[]` | list of (code, rate, inclusive) | Taxes on the line |
| `lines[].scheduled_date` | date | Promised date |

### 6.3 Inbound values (read back from the ERP)

| Field | From operation | Meaning |
|---|---|---|
| `erp_order_id` | Submit, Find existing | ERP's own order ID. *Operator-only.* |
| status fields | Read status | One or more ERP fields that together decide the status (section 7.6) |
| `delivery.erp_delivery_id` | List deliveries | ERP's delivery ID, stable across reads |
| `delivery.lines[].product_key`, `.quantity` | List deliveries | What was delivered |
| `delivery.carrier`, `.tracking_number`, `.proof_of_delivery` | List deliveries | Optional |
| `invoice.erp_invoice_id`, `.number` | List invoices | ERP invoice ID and printed number |
| `invoice.lines[].product_key`, `.quantity` | List invoices | What was invoiced |
| `order.client_reference`, `.lines[].unit_price`, `.currency`, `.erp_company_id` | Discover existing orders | For importing orders made in the ERP |

Deliveries and invoices are not separate objects in the portal. They add to per-line
"shipped", "delivered" and "invoiced" quantities on the order. The mapping must therefore
always resolve each delivered or invoiced line back to a `product_key`.

## 7. Screens to design

Place these in the operator admin under the sidebar group **Integration**, next to the
existing items "ERP instances", "Subsidiaries" and "Resellers". Add a new item **ERP types**.

### 7.1 ERP types list (`/admin/erp-types`)

- Page header "ERP types", primary button "Add ERP type".
- Summary tiles that also act as filters: Active, Draft, Needs new login method (expected to
  be zero or near zero most of the time).
- Table (32px rows). Columns: Name, Code (mono), API style, Login method, Published version
  (mono, e.g. `v3`), Instances (number,
  right-aligned), Status badge, Last changed (mono timestamp).
- Row click opens the ERP type detail (7.3).
- Empty state: "No ERP types yet. Add one to connect a new kind of ERP."

### 7.2 Add or edit ERP type (wizard, `/admin/erp-types/new`, `/admin/erp-types/:code/edit`)

A left-side stepper with these steps. Each step shows done, current, or has errors. The draft
saves automatically. "Save draft" and "Back" are always available. Publishing is only
possible from the last step.

1. **Basics and triage**
   - Name (what operators see), Code (upper case, unique, mono).
   - API style: pick from the built-in list (section 5a), plus "Something else".
   - Allowed login methods: multi-select from the built-in list (section 5a), one marked as
     the default, plus "Something else". Each selected method reveals its ERP-type settings
     from section 5a.
   - Yes/No questions: Can it search orders by our reference? Does it reject unknown
     products? Can it send webhooks? Does it expose deliveries? Does it expose invoices?
   - **Result callout** under the form, worded plainly. The normal case: "This ERP can be set
     up with configuration only." The rare case, only when "Something else" is chosen: "This
     ERP needs a login method the product does not have yet. Describe it below and save a
     draft. The product team adds the method once, and then you can finish this setup."
     Include a short free-text field "How does this ERP log in?" in that case.
2. **Connection form fields.** Define the fields an operator fills in when adding an instance.
   An editable list, each row with: Key (mono), Label, Hint, Where it goes (Instance name /
   Web address / Setting / Secret), Required. Secret rows are flagged. A second list,
   **Instance settings**, defines connection details each instance may change (section 5b,
   tier 1): Label, Default, Limits (e.g. timeout 5 to 120 seconds), and for SAP, the
   `sap-client` query parameter. A live preview on the right shows the instance form exactly
   as Journey B will render it, including the login method select.
3. **Operations.** One tab or accordion per operation (section 5) with a Supported toggle.
   Inside: method, path template, query and headers, body template editor, response
   extraction, list and pagination, timeout. Show a "Request preview" panel (mono) filled
   from sample data.
4. **Field mapping.** The core screen, see 7.5.
5. **Status mapping.** See 7.6.
6. **Errors and retries.** See 7.7.
7. **Test.** See 7.8.
8. **Review and publish.** A summary of every step with warnings, the diff against the
   previous version (for edits), a required "What changed" note, and the "Publish v{n}"
   button. Publishing changes nothing for orders already sent.

### 7.3 ERP type detail (`/admin/erp-types/:code`)

- Header: name, code, status badge, integration kind, buttons "Edit" (opens a new draft
  version) and "Add instance".
- Tabs:
  - **Overview:** operations supported, API style, login method and its settings.
  - **Mapping:** read-only view of the published field and status mapping.
  - **Instances:** table of instances using this type, with the profile version each is on
    and whether it has overrides (e.g. "3 overrides").
  - **Versions:** list of versions (v1, v2 ...) with status (Draft, Active, Retired), author,
    date and note. Actions: View, Compare with..., Roll back to this version (approver only,
    with a confirm dialog).

### 7.4 Add ERP instance (Journey B, `/admin/instances/new`)

- Step 1 **Choose ERP type:** cards for Active ERP types, plus "My ERP is not listed", which
  links to Add ERP type.
- Step 2 **Connection details:** the form generated from the type's field definitions.
  Secret fields have a hint: "Stored encrypted. Not shown again."
  - **Login method:** a select limited to the ERP type's allowed methods, pre-set to its
    default. Changing it swaps the login fields below it (section 5a, "Settings on each
    instance" column).
  - **Instance settings:** the fields the ERP type defines (e.g. SAP client, path prefix,
    timeout), each showing its default. Put the less common ones (extra headers, proxy) in
    a collapsed "More settings" group.
  If the ERP type uses **OAuth 2 browser login**, this step ends with a **Sign in to the ERP**
  button. It opens the ERP's own sign-in page in a new window. The operator signs in there
  and approves access, then returns here, and the step shows a "Connected" success badge
  with the date the access expires. Design the states: not connected, waiting for sign-in,
  connected, sign-in cancelled or refused (danger callout with what to do). On the instance
  detail page, show "Sign-in expired" (warning) with a **Sign in again** button when the
  access lapses.
- Step 3 **Test connection:** button and result (success badge, or a danger callout that says
  what happened and what to do, e.g. "The ERP refused the login. Check the user name and
  password and try again.").
- Step 4 **Differences for this instance (optional):** opens the override editor (7.9)
  inline. A clear "Skip, use the standard mapping" choice.
- Step 5 **Dry run:** runs the effective mapping against live samples from this instance (see
  7.8). Lists coverage problems, e.g. "This instance returns status `awaiting_approval`,
  which is not mapped."
- Step 6 **Activate:** the instance status goes from Onboarding to Active.

### 7.5 Field mapping editor (used in 7.2 step 4 and in overrides, 7.9)

Layout: two directions as tabs, **Outbound (portal to ERP)** and **Inbound (ERP to
portal)**, each filtered by operation.

A mapping table, one row per target field:

| Column | Content |
|---|---|
| Target | The field being filled. Outbound: an ERP field path. Inbound: a canonical field. Required targets marked. |
| Source | Outbound: a canonical field picker (grouped as in section 6). Inbound: an ERP field picked from the sample-response tree, shown as a readable path (see glossary, "ERP field"). |
| Transform | One of the transforms below, with its settings in a side panel |
| Sample result | The value this row produces from the current sample (mono), or an error |
| Origin | Only in overrides: "Standard" or "Overridden", with a "Reset to standard" action |

Transforms (keep the list short and plain):

- **Copy as is**
- **Fixed value:** always send this value.
- **Value map:** a table from one value to another, e.g. `PHYSICAL` to `product`, `LICENSE`
  to `service`.
- **Default if empty**
- **Format date** (pattern)
- **Format number** (decimal places, decimal separator)
- **Join** (several fields with a separator) and **Split**
- **Calculated value:** a value computed from other fields, e.g. a net line amount. Usually
  created through the AI assistant. Specified in `erp-ai-assistant-ui-brief.md`, section 6.
- **Look up in ERP:** find the ERP's ID for a value, e.g. product key to ERP product ID, by
  calling a configured search. Settings: which operation-like request to use, which field to
  match, and what to do if nothing is found (**Reject the order**, the default and
  recommended, or **Use a default value**). Never "create it automatically".

Also include:

- **Repeated sections:** map `lines[]` to the ERP's line list once. Rows inside apply to
  every line.
- **Unmapped panel:** required targets still unmapped (blocking) and ERP fields in samples
  that nothing uses (informational).
- **Validation messages** next to the row, in plain words, e.g. "Required. The ERP rejects
  orders without a customer."
- **Suggested mappings:** rows can show a suggested source with a confidence level (High,
  Medium, Low) and Accept or Reject. Suggestions are never applied without an operator's
  click.

### 7.6 Status mapping

The portal has only three canonical statuses an ERP can move an order to:

| Canonical status | Shown to operators as | Meaning |
|---|---|---|
| CONFIRMED | Confirmed | The ERP accepted the order and is working on it |
| CLOSED | Closed | Fully invoiced or finished in the ERP |
| CANCELLED | Cancelled | Cancelled in the ERP |
| *(no change)* | No change | The ERP status does not move the order, e.g. "draft" or "awaiting approval" |

Deliveries are not a status here. Delivered quantities come from List deliveries.

The screen:

- Choose which ERP status fields are read (one or more, e.g. `state` and `invoice_status`).
- A rule table, evaluated top to bottom, first match wins. Each rule has one condition per
  status field (equals / is one of / any), and a result (Confirmed, Closed, Cancelled, No
  change). Rows can be dragged to reorder.
- Matching ignores letter case and leading or trailing spaces. Say so in a hint.
- **Coverage panel:** every status value seen in samples, and which rule it hits. Values
  that hit no rule are listed as warnings. On instance activation they block.
- Example rules (fictional ERP):
  1. `state` is `cancel` → Cancelled
  2. `invoice_status` is `invoiced` → Closed
  3. `state` is one of `sale`, `done` → Confirmed
  4. any → No change

### 7.7 Errors and retries

The portal retries temporary failures automatically. It rejects the order on permanent
failures and shows the reseller a safe message. The operator defines which is which.

- Default rules, editable:
  - Timeouts and connection errors: Temporary.
  - HTTP 429, 500, 502, 503, 504: Temporary.
  - HTTP 400, 404, 409, 422: Permanent.
  - HTTP 401, 403: Permanent, with the reason "Login failed", which alerts operators.
- Extra rules by response content: "If the response body at `$.error.code` equals
  `PRODUCT_NOT_FOUND`, then Permanent, with the reseller message 'An item on this order is
  not available. Replace it and resubmit.'"
- The reseller message field shows a warning if it mentions an ERP name or an ID.
- Retry settings shown read-only, or editable *(proposed)*: number of attempts and wait
  time.

### 7.8 Test and dry run

- **Sample source:** upload recorded responses (JSON files, one per operation), or fetch live
  from a chosen sandbox ERP instance.
- **Sample order:** pick a fictional built-in test order, or paste one.
- Per operation, a result card with: request preview (method, URL, headers with secrets
  masked as `••••`, body), the response used, the mapped result (canonical values), and a
  pass, warning or fail badge.
- **Checks list:** required fields filled, status coverage, duplicate check works (a
  resubmit finds the existing order), unknown product is rejected, temporary and permanent
  errors classified as expected.
- Dry runs never create or change real orders. Say this on the screen.

### 7.9 Instance overrides editor (`/admin/instances/:id/mapping`)

- Header: instance name, ERP type and the profile version it is on (e.g. "Acme ERP, v3").
  Status of the overrides: Draft or Active, with the version (e.g. "Overrides v2").
- The same field mapping (7.5) and status mapping (7.6) editors, but:
  - Every row shows **Standard** (inherited, greyed) or **Overridden** (highlighted with a
    badge, not colour only).
  - Mapping differences (section 5b, tier 2) can be overridden: field mappings, status
    rules, fixed or default values, lookup keys, query parameters, extracted values.
  - The login method and instance settings are not here. Show them read-only with the note
    "Set in this instance's connection details." and a link there.
  - The API style is locked with the note "Set on the ERP type. An installation that talks a
    different way needs its own ERP type."
  - Paths and error rules (tier 2a) are locked in the first release with the note "Set on
    the ERP type." Design an **Advanced** section for them anyway, shown as disabled, so it
    can be switched on if tier 2a is approved.
  - Filter "Show overridden only".
- A **diff panel** against the standard mapping, and a count, e.g. "4 differences from the
  standard mapping".
- Actions: Save draft, Run dry run, Publish overrides (approver), Roll back (approver),
  Discard draft.
- When the ERP type gets a new version, show a callout on affected instances: "Acme ERP v4 is
  available. This instance is on v3. Review the changes and move to v4." A move to the new
  version needs a dry run first. *(proposed)*

### 7.10 Version history and compare (shared component)

- A list of versions with status, author, date and note.
- Compare any two versions side by side: added, removed and changed rows, marked with words
  and symbols (Added, Removed, Changed), not colour alone.

### 7.11 Small addition to the existing operator order detail screen

Show "Mapping used: Acme ERP v3, overrides v2" on each order sent to an ERP, so operators can
explain old orders after a mapping changes. Operator app only.

## 8. Behavior rules the screens must reflect

1. **Draft, then publish.** Edits never take effect until published. Published versions are
   read-only. Editing creates a new draft.
2. **Orders keep their version.** An order uses the effective mapping that was active when it
   was submitted. Publishing a new version never changes orders already sent.
3. **One draft at a time** per ERP type and per instance. Show who is editing it.
4. **Publishing needs a passing dry run** and no blocking checks. Warnings need an explicit
   "Publish anyway" confirmation *(proposed)*.
5. **Rollback** reactivates an older version as a new version number (history is never
   deleted).
6. **Secrets** are typed once, stored encrypted and never shown again. "Leave blank to keep
   the current one" when editing.
7. **Instance status:** Onboarding (being set up), Active, Paused (stops sending, keeps
   settings), Failed (test or login failing).
8. **ERP type status:** Draft (never published), Active, Needs new login method (rare: the
   ERP needs a login method the product does not have yet, which blocks publishing),
   Retired.
9. **Audit:** every publish, rollback, pause and secret change is recorded with who and when.
   Link to the existing audit screen.

## 9. Visual design system (must follow exactly)

Dense, data-first operator UI. Neutral surfaces, one teal brand colour, colour used almost
only for status. No new colours or fonts beyond these.

### 9.1 Tokens

Light theme (`[data-theme="light"]`):

```css
--surface: #f7f9fc; --surface-raised: #ffffff; --surface-sunken: #eef1f6;
--line: #e1e4ea; --line-strong: #c3c9d3;
--ink: #141821; --ink-muted: #5c6270;
--brand: #0d6e63; --brand-hover: #0a5a51; --brand-soft: #e3f3f0; --on-brand: #ffffff;
--accent: #4f46e5; --accent-soft: #ebeafe;
--status-neutral-fg: #4c5261;  --status-neutral-bg: #eef0f4;
--status-progress-fg: #1d5fc4; --status-progress-bg: #e4edfc;
--status-success-fg: #157a4a;  --status-success-bg: #e1f5e9;
--status-warning-fg: #8a5a00;  --status-warning-bg: #fdf0d2;
--status-danger-fg: #c0291c;   --status-danger-bg: #fde3df;
--shadow-overlay: 0 12px 32px rgba(16, 24, 40, 0.16);
```

Dark theme (`[data-theme="dark"]`):

```css
--surface: #0d1017; --surface-raised: #1f2530; --surface-sunken: #161b25;
--line: #262d3a; --line-strong: #39414f;
--ink: #eef1f6; --ink-muted: #9aa3b2;
--brand: #2fd4c4; --brand-hover: #58e0d3; --brand-soft: #113a37; --on-brand: #06201e;
--accent: #a5a0fb; --accent-soft: #241f52;
--status-neutral-fg: #c3cad6;  --status-neutral-bg: #262d3a;
--status-progress-fg: #8fb7ff; --status-progress-bg: #16294a;
--status-success-fg: #74d99f;  --status-success-bg: #0f2f20;
--status-warning-fg: #f0c164;  --status-warning-bg: #352709;
--status-danger-fg: #f09a90;   --status-danger-bg: #38100c;
--shadow-overlay: 0 12px 32px rgba(0, 0, 0, 0.5);
```

Both themes:

```css
--space-1: 4px; --space-2: 8px; --space-3: 12px; --space-4: 16px;
--space-5: 20px; --space-6: 24px; --space-8: 32px;
--radius-sm: 4px; --radius-md: 8px; --radius-lg: 12px; --radius-xl: 18px;
--ring: 0 0 0 2px var(--surface-raised), 0 0 0 4px var(--brand);
--font-sans: "IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
--font-mono: "IBM Plex Mono", ui-monospace, "Cascadia Mono", Consolas, monospace;
```

### 9.2 Usage rules

- Page ground `surface`. Panels `surface-raised` with a 1px `line` border and `radius-lg`.
  Separate with borders, not shadows. Shadow only on menus and dialogs.
- Text `ink`, secondary text `ink-muted`.
- `brand` only for primary button fill (text `on-brand`), links, focus ring and completed
  stepper steps. Never decorative.
- Controls bordered with `line-strong`. Dividers use `line`.
- Focus: solid 2px `brand` outline with 2px offset on every interactive element.
- Density: table rows 32px, buttons 32px (small 24px). Cell padding `space-3`, panel padding
  `space-4`, gap between panels `space-6`.
- Radii: `radius-sm` badges, `radius-md` buttons, inputs and tables, `radius-lg` panels.
- Type: IBM Plex Sans. IBM Plex Mono for IDs, codes, versions, field paths, JSONPath,
  request and response bodies, and timestamps. Column headers are small uppercase labels.
  Number columns are right-aligned with tabular numerals.
- Icons: one line-icon set (Lucide), 16px, 1.5px stroke, `currentColor`, always next to a
  text label.
- Motion: none, except a 120ms fade for menus and dialogs.
- Buttons: Primary (brand fill), Secondary (bordered), Ghost (text only), Danger (for
  rollback, discard and pause). One primary button per view.

### 9.3 Status badges

Every badge has a word and a glyph, never colour only. Glyphs: ring (neutral), half-disc
(progress), check (success), triangle (warning), cross (danger).

| Role | Words used on these screens |
|---|---|
| neutral | Draft, Paused, Retired, No change, Standard |
| progress | Onboarding, Testing |
| success | Active, Passed, Verified |
| warning | Needs new login method, Sign-in expired, To verify, Warning, Overridden, Update available |
| danger | Failed, Unreachable, Login failed, Blocking |

### 9.4 Copy and accessibility

- Plain, active, sentence case. No emoji, no exclamation marks, no marketing tone.
- Errors say what happened and what to do.
- Text contrast at least 4.5:1, control borders at least 3:1, in both themes.
- Real `<label>`, `<button>`, `<a>`, `<input>` elements. Keyboard reachable. Tables have
  header cells.
- Design empty, loading and error states for every list and every wizard step.

## 10. Sample data

Use clearly fictional data: ERP types such as "Acme ERP" (code `ACME_ERP`) and "Northwind
Books" (code `NORTHWIND`), instances such as "Acme ERP, Contoso production" and "Acme ERP,
Contoso sandbox", example URLs under `example.com`, and made-up IDs. Do not use real company
names, real credentials or real ERP data.

## 11. Out of scope

- Reseller portal screens.
- Adding a new built-in login method or API style (product team work, done once per method).
- Webhook setup for an ERP (a separate, existing flow).
- Customer links and item ownership screens (existing).

## 12. Open questions for product sign-off

1. Is there a separate approver role for publishing, or can any integration operator publish?
2. Can operators edit retry counts and wait times, or are they fixed?
3. Can a publish go ahead with warnings, after confirmation?
4. When an ERP type gets a new version, do instances move to it automatically, or only after
   an operator reviews it (the brief assumes review)?
5. Should "Suggested mappings" (AI-proposed, with confidence) be included in the first
   release?
6. Should an instance be allowed a different path for one operation and its own error rules
   (tier 2a in section 5b)? Proposed: not in the first release. Add it when a real customer
   needs it, limited to those two things, approver only, with a dry run.
