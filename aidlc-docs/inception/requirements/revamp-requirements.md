# Revamp Requirements

## Intent Analysis
- **User request:** "Yes we need to revamp the whole system, remove unnecessary code and revamo it properly", then "Continue and I want complete revamp witth no patch works or work arounds, I need clean organisation of code, remove the old code if it dosnt earn its place even the agent service, choose right libraries for the business", then "We need to somohow make the whole `~/Downloads/ERP connections portal redesign - Admin console (1).html` working, Think like designing a data intensive application, Decide all best patterns and aechitect the whole system".
- **Request type:** Migration and new features (full rebuild of an existing system).
- **Scope:** System-wide (backend, UI, infrastructure, repository layout).
- **Complexity:** Complex.
- **Depth:** Comprehensive.
- **Decisions:** taken by the AI on the user's delegation. They are recorded in `revamp-requirement-verification-questions.md`. Open facts and process choices are in `revamp-follow-up-questions.md`.
- **Data:** no production data is kept (F1 = A). The new system starts with a fresh schema and one baseline migration; migrations 0001 to 0029 are deleted.
- **Architecture:** `aidlc-docs/inception/application-design/revamp-target-architecture.md`.

## Source of truth
- **UI:** the 19 screens of the HTML export. It replaces `design/screens/`. Its colour tokens become the design system (light and dark, teal and blue brand). IBM Plex is self-hosted.
- **Sample data in the HTML is fictional.** It may appear in tests as fixtures labelled as such, never as seed data presented as real.

---

## Functional Requirements

IDs are prefixed `RV-` to avoid clashing with the original FR numbering.

### Setup: ERP types
- **RV-01** An ERP type is one versioned configuration document (API style, allowed sign-in methods, connection settings, company fields, operations, field mapping in both directions, status rules, error rules, retry schedule, polling policy). The engine runs it with no ERP-specific code.
- **RV-02** Version states: draft, in review, live, retired. At most one live version and one open draft per type. Live versions are immutable.
- **RV-03** A version goes live only after approval by an ADMIN who is not its author. Approvals are audited.
- **RV-04** Saved examples (input plus expected output, per operation) run on every change. A change that breaks an example can't be submitted for approval.
- **RV-05** ERP types list shows the live version, the waiting draft and the number of connections using it.
- **RV-06** Field mapping tab, both directions ("What we put into the ERP", "What we read back"):
  - transforms: Copy, Look up, Translate, Calculate, By condition, Fixed value, Format, Rules, Not filled yet
  - a missing-value policy per field: Leave it empty, Hold the order and tell me, or use a fallback
  - a live "Test it" result against a sample order
  - a count of filled and unfilled fields from a canonical field registry
- **RV-07** Status rules tab: ordered rules, first match wins, a connection's own rules checked first. Nested all/any groups. Operators: is any of, is none of, is empty, is not empty, contains, greater than, less than. Outcomes: a canonical status or "No change". If nothing matches, the status is kept and a warning raised. "Try values" shows which rule matched.
- **RV-08** Errors and retries tab:
  - rules map an HTTP status and message text to an action (retry with backoff, stop and alert, stop and needs a decision, get a new token and retry once, check the ERP first then decide), plus the message resellers are told
  - a retry schedule and a give-up time
  - the path of the error message in the response
- **RV-09** Request tester runs each operation (look for the order, send, read status, read deliveries, read invoices).
  - It shows every part of the request labelled with where it came from (connection, ERP type, the order, secret) and a "copy as cURL" view with secrets hidden.
  - It shows what came back and what the portal understood.
  - "Preview only" sends nothing. "Send for real" is allowed for writes only on test connections, enforced by the server.
  - "Save as a test example".
- **RV-10** JSON (advanced) tab: view and edit the type document with schema validation (unknown keys rejected), checks that saved examples pass, that every connection using the type stays valid, and that no secrets are present. Merged read-only view of what a connection runs, with differences marked. Compare with the live version. Download.
- **RV-11** Assistant drafting of a new ERP type from uploaded documents (API guide PDF, sample orders). The draft lists each part as "Sure" or "Please check" with a question and a link to where it came from. It lists what each connection will need. Nothing is used until approved.

### Setup: ERP connections
- **RV-12** A connection is one ERP system or account of a type, with a name, web address, environment (test or production), sign-in method and secret, type-declared settings (for example SAP client), timeout and maximum concurrent requests.
- **RV-13** Health checks per connection: sign-in, reachable, sending orders, reading updates. The worst check decides the status. Sign-in is tested every 15 minutes even with no orders.
- **RV-14** A connection can be paused and resumed. Paused connections hold work without losing it.
- **RV-15** A connection's own changes (field mapping, status rules, extra extracts) are patches on top of the type. Unchanged fields keep following the type. Each change needs approval. Changes are revalidated when a new type version goes live.
- **RV-16** Secret handling: a secret is replaced, never shown. Show who saved it, when, the last 4 characters, and an optional expiry date with a reminder 14 days before.
- **RV-17** Polling and limits shown and configurable: open orders, batch size, interval, slower interval for old orders, closed orders not read.
- **RV-18** Connect wizard in 7 steps:
  1. Choose the ERP
  2. Name and address
  3. Sign-in, with save-and-test and an optional IT invite
  4. Subsidiaries
  5. Field mapping: follow the standard or customise
  6. Products
  7. Test and go live

  Progress is saved after each step.
- **RV-19** IT invite: a single-use link valid for 72 hours that opens only the sign-in step of one connection. Nobody else sees what is typed.

### Setup: Subsidiaries
- **RV-20** A subsidiary has a name, country, reseller language, time zone, and currency (taken from the ERP company). It uses one connection at a time, under an ERP company whose fields the ERP type defines (one ID for NetSuite and Odoo, sales org, channel and division for SAP).
- **RV-21** Where the type supports it, ERP companies are read from the ERP and shown as In use or Free. Otherwise they are typed and confirmed by a test order.
- **RV-22** Changing a subsidiary's connection needs approval and a switch-over date. Orders already in progress keep using the old connection.
- **RV-23** Subsidiary detail shows its connection and health, its ERP company, location, the resellers who buy from it with order counts, product matching status, and which status rules apply.

### Setup: Resellers
- **RV-24** A reseller has a permanent reseller ID, name and contact email. It lists the subsidiaries it buys from, with an ERP customer ID at each. Orders to a subsidiary without an ERP customer ID are held.
- **RV-25** Up to 5 webhook endpoints per reseller, each with chosen update types (Confirmed, Shipped, Invoiced, Cancelled, Needs correction). Every update is signed. A failing endpoint is retried every 10 minutes and paused after 24 hours, and the operator is told. Operators can send a test update.
- **RV-26** Quotes per reseller and subsidiary. An issued quote can be used for one order, then becomes Accepted. Order prices are checked against the quote with a 2% tolerance.
- **RV-27** How the reseller sends orders: order API with an API key shown once, and purchase order files (Excel or CSV) with a per-reseller format. "Create orders automatically" after N clean orders.

### Products
- **RV-28** Portal products are matched to ERP codes per connection, shared by every subsidiary on that connection. Matching by spreadsheet upload, by copying from another connection, or one at a time. Orders with an unmatched product are held, never guessed.

### Orders
- **RV-29** Orders list with filters (time range, has a problem, status, subsidiary, reseller), search, and pagination over the full volume.
- **RV-30** Order detail shows:
  - the reseller, subsidiary, connection and ERP order number. The ERP order number is shown to operators only, never to resellers.
  - a timeline: received, checked, sent (with "Setup used" and "See the exact request"), status reads (with the native value and the rule that matched, and repeated unchanged checks collapsed), and updates sent to each reseller endpoint with retry
  - lines with ordered, shipped and invoiced quantities and the ERP item code
  - actions: resend update, download the PO file

### Conflicts
- **RV-31** Orders the ERP refused, or that need a decision, are grouped by cause (cause, connection and specific value). New orders with the same cause join the open group.
- **RV-32** A sign-in or reachability failure on a connection is one banner ("N orders are waiting, none lost"), not per-order conflicts.
- **RV-33** Each group shows the plain explanation, what the ERP said, the related quote when relevant, an optional AI hint marked "check before acting", the orders (first 5 and a link to all), severity, due time and owner. Operators can assign a group to themselves.
- **RV-34** One decision applies to every order in the group. Each choice states its effect. Available choices include: keep waiting until a hold is lifted, retry now, retry all within the connection's limit, match the product to another item, use the ERP price, honour the quote (needs Admin approval), reject, cancel, ask the reseller to correct, and edit the address. An optional note is saved on each order's history.

### Assistant
- **RV-35** Chat over order data. Answers are built from a fixed catalog of read-only queries and show the filters used, the data time, a chart or table, and the reasons the ERP gave. Answers are marked AI-generated.
- **RV-36** Suggested fixes always need confirmation, state their effect (for example, affects 3 subsidiaries), and are audited under the operator's name.
- **RV-37** "Draft it" and "Propose change" turn a plain-language request into a JSON change on the draft only. The change shows its diff, its schema check and the results of the saved examples, and can be applied, edited or discarded.

### Reseller API and intake
- **RV-38** REST v1: create an order (idempotent), get an order, list orders changed since a time, upload an order file, list quotes. API key authentication. Responses never contain ERP names, instances or ERP record IDs (FR-19, AC-02 kept).

### ERP coverage
- **RV-39** At go-live, Odoo, NetSuite and SAP S/4HANA each run as ERP type profiles. Odoo and NetSuite profiles must match their old adapters on recorded traffic before the adapters are deleted.

### Removal
- **RV-40** Delete, as each replacement lands, all code listed in the architecture document, section 12, including `erp-agent-service`, the MCP server, the per-ERP adapters, Service Bus messaging, Keycloak and the AWS POC.

---

## Non-Functional Requirements

### Scale and performance (design target)
- **NFR-01** 100,000 orders a day (peak 20 a second), 100 connections, 10,000 resellers.
- **NFR-02** Admin console API p95 under 300 ms for list and detail views, under 1 s for searches over 12 months.
- **NFR-03** An order is handed to its ERP within 5 seconds of intake when the connection has a free slot.
- **NFR-04** Per-connection concurrency limit respected exactly. Fair scheduling across connections.

### Reliability
- **NFR-05** No order is lost on any process crash: work is leased in the database and resumed.
- **NFR-06** No duplicate ERP orders from retries: look up before resending after an ambiguous outcome.
- **NFR-07** No cross-region DR (F2 = E). Single Azure region, multi-zone (F3 = A): zone-redundant PostgreSQL HA and Container Apps across zones. Recovery from data loss by point-in-time restore.
- **NFR-08** GitHub Actions is the CI/CD pipeline (F5 = A). Direct, in-place deployment (F7 = A). No rollback mechanism for now (F6); a bad release is fixed forward. Change management exempt (F4 = C), reason pending G1. Resiliency testing and incident response follow existing practice (F8 = A, F9 = A), references pending G2 and G3.

### Security (Security Baseline enabled, all rules blocking)
- **NFR-09** Entra ID with MFA for operators. Roles ADMIN, INTEGRATION and ORDER_OPS checked on the server. Deny by default. Object-level checks on reseller API keys.
- **NFR-10** Secrets only in Key Vault. No secrets in the database, configuration documents, logs or ERP call copies.
- **NFR-11** Input validation and size limits on every GraphQL, REST and file input. GraphQL depth and cost limits. Rate limits on the reseller API and the invite endpoint.
- **NFR-12** Append-only audit log for every setup change, approval, decision and secret replacement.
- **NFR-13** Encryption at rest and TLS 1.2+ everywhere. Security headers on the SPA and API. Hashed lock files and vulnerability scanning in CI.

### Data
- **NFR-14** Redacted ERP request and response copies kept 90 days.
- **NFR-15** Audit and order history kept for the life of the order. Logs kept at least 90 days.
- **NFR-16** Every ERP call records the effective configuration hash it used.

### Observability
- **NFR-17** One trace per order across every job. Metrics per connection: job lag, error rate, latency, open incidents. Alerts on incidents, job lag over 5 minutes, repeated auth failures.

### Quality and maintainability
- **NFR-18** Quality gates on every unit: ruff format and lint, import-linter contracts, mypy (strict for engine and platform), pytest, and the UI build and tests.
- **NFR-19** Property-based tests (PBT extension, all rules) for the engine (render and interpret round-trips, overlay invariants, rule evaluation, expression safety), the job runner (state machine), and serialisation.
- **NFR-20** Python 3.12. Dependencies pinned with hashed locks.

### Accessibility and UI
- **NFR-21** Every status badge has a word and a glyph. WCAG 2.1 AA contrast in light and dark themes. Keyboard access to every action.
- **NFR-22** Reseller-facing output never shows ERP names, instances or ERP record IDs.

---

## Open items (not blocking requirements, resolved in later stages)
- Merged status wording list (Q20 = C): proposed in Functional Design for approval.
- Behaviour the HTML shows as proposed (auto-create after 10 clean orders, AI hints, quote-override approval): built as specified, with defaults confirmed in Functional Design.
- Front Door with WAF for the internet-facing reseller API: decided in Infrastructure Design.

## Extension Configuration
| Extension | Enabled | Decided At |
|---|---|---|
| Security Baseline | Yes (all rules blocking) | Requirements Analysis (revamp) |
| Resiliency Baseline | Yes (user decision points pending in follow-up questions) | Requirements Analysis (revamp) |
| Property-Based Testing | Yes (full) | Requirements Analysis (revamp) |
