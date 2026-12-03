# Test Checklist — ERP & Supply Chain Order Portal

A plain-language checklist of every important flow to confirm the application is working
end to end: order lifecycle, ERP connections, conflict resolution, webhooks, notifications,
dead letters, the MCP servers, the operator UI, and the cross-cutting non-functional rules.

**How to use this.** Tick each box only when the *expected result* is actually observed.
Each item says what to do and what should happen. A box left unticked is a gap to fix, not a
box to skip. Where a check is already covered by an automated test, the suite name is noted —
run it (`APP_PROFILE=memory python -m pytest src tests -q`) and confirm it passes, then still
do the manual UI/staging checks that a unit test can't see.

**Legend:** 🟢 automated test exists · 🖥️ manual UI check · ☁️ staging/integration check ·
🔒 security/NFR.

**Prerequisites**
- [ ] Operator console is reachable (staging: the Front Door URL) and loads without errors.
- [ ] API GraphQL endpoint is reachable (`/graphql/operator`) and returns `401` without a token.
- [ ] A test operator account exists in Keycloak (realm `o2c`, client `o2c-portal`).
- [ ] The ERP mocks (NetSuite, SAP) and Odoo are running and reachable from the worker.
- [ ] At least one reseller tenant and one ERP connection are registered.

---

## 1. Authentication & access

- [ ] 🔒🖥️ Visiting the console while signed out redirects to (or prompts) sign-in; no operator
  data is shown first.
- [ ] 🖥️ Signing in with a valid operator account lands on the console with the nav visible.
- [ ] 🔒 An API call with **no** `Authorization` header returns `401` (not an empty `200`).
- [ ] 🔒 An API call with an **expired/invalid** token returns `401`.
- [ ] 🔒 A token **without** the `OPERATOR` role is refused on operator-only queries/mutations.
- [ ] 🖥️ Signing out clears the session; the back button does not expose operator data.
- [ ] 🔒 A reseller-scoped user cannot read another tenant's orders or conflicts.

## 2. Order lifecycle (reseller order → ERP)

States to observe: `SUBMITTED → VALIDATED → ACCEPTED → SENT_TO_ERP → CONFIRMED → CLOSED`,
plus `REJECTED`, `RETRYING`, `CANCELLED`.

- [ ] 🟢 A valid order submitted by a reseller is accepted and routed to a connection
  (`ACCEPTED`), then delivered to the ERP (`SENT_TO_ERP`) with an ERP order id recorded.
- [ ] 🟢 An order that fails validation does **not** advance to `ACCEPTED`.
- [ ] 🟢 Once `SENT_TO_ERP`, the order can be `CONFIRMED` and then `CLOSED`; out-of-order
  transitions (e.g. close before confirm) are refused.
- [ ] 🟢 An order already `SENT_TO_ERP` cannot be "sent" again (no double-send).
- [ ] 🟢 Cancelling a non-terminal order moves it to `CANCELLED`; cancelling a terminal order
  (closed/cancelled/rejected) is refused.
- [ ] 🖥️ The order detail page shows the current status, the full event timeline, and the
  ERP order id once sent.
- [ ] 🖥️☁️ Submitting a real demo order and watching it reach `SENT_TO_ERP` in the UI confirms
  the delivery path works (not just unit tests).

## 3. ERP connections & delivery (NetSuite, Odoo, SAP)

- [ ] 🖥️ The Connections screen lists each registered connection with its ERP type and status.
- [ ] 🟢☁️ A connection resolves in the delivery handler (not `connection_unavailable`): an order
  routed to it is actually submitted to that ERP.
- [ ] 🟢 **NetSuite** (write + read): an order submits successfully via the NetSuite adapter
  (OAuth 1.0a signed), and a read-back returns the expected record.
- [ ] 🟢 **SAP** (read-only OData, Basic auth): a read returns data; a write is correctly
  reported as unsupported, not silently dropped.
- [ ] 🟢☁️ **Odoo**: an order submits successfully via the Odoo path.
- [ ] 🟢 When the target connection cannot be resolved, delivery fails with
  `connection_unavailable` and a conflict is opened (it does **not** end up `SENT_TO_ERP`).
- [ ] 🟢 A transient ERP error marks the order `RETRYING` and the message is re-driven.
- [ ] 🟢 A terminal ERP rejection marks the order `REJECTED` and records an `erp_rejected`
  conflict with a reason.
- [ ] ☁️ Each adapter's declared capabilities (e.g. tax, discounts) are logged/visible so a
  capability gap is explicit, not silent.

## 4. Conflict resolution (the operator Conflict Queue)

- [ ] 🖥️ The Conflict Resolution page loads and shows a single **Conflict Queue** of all
  conflicts (never an empty table when conflicts exist).
- [ ] 🖥️ Each row shows: order id, problem/cause, conflicting fields (or "—"), severity badge,
  status, SLA remaining, assigned-to, and the right action.
- [ ] 🖥️ Rows are ordered by urgency: open first, overdue first, then by severity, then soonest
  SLA.
- [ ] 🖥️ The header summary shows "N open · X overdue · Y unassigned" and matches the rows.
- [ ] 🖥️ The **Type** filter (All / Needs a decision / Delivery failures) narrows the list
  correctly; "Delivery failures" shows only transport failures
  (`erp_unavailable`/`connection_unavailable`/`order_not_found`).
- [ ] 🖥️ The **Status** filter (Open & in review / All / Resolved / Dismissed) works; the
  default hides resolved/dismissed.
- [ ] 🖥️ Search matches by order id, reseller, reason, and cause.
- [ ] 🟢 Conflicts are **classified** by rule from the reason code + message into the right
  cause (customer on hold, price mismatch, product not found, address, duplicate, ERP
  unreachable, other).
- [ ] 🟢 When no rule matches, the AI classifier suggests a cause and the row/drawer marks it
  "AI" so the operator knows to double-check.
- [ ] 🟢 Severity is set from the configurable severity rules (different urgency for a rejection
  vs an order still retrying).
- [ ] 🖥️ Clicking a row opens the detail drawer with ERP message, reason code, severity,
  status, assignee, attempts, opened/deadline times, and the conflicting-fields table.
- [ ] 🖥️ The AI summary in the drawer renders when available and shows a clear "unavailable"
  message (never a crash) when it isn't.

### 4a. Assign / claim

- [ ] 🟢🖥️ Claiming an unassigned conflict sets the assignee to the current operator and moves
  it to `IN_REVIEW`.
- [ ] 🟢 Claiming an already-claimed conflict is refused (the button shows "Claimed by …").

### 4b. Resolve / dismiss

- [ ] 🟢🖥️ Resolving with "Accept the ERP's rejection" or "Accept the reseller's order was right"
  closes the conflict (`RESOLVED`), records the decision, note, and resolver.
- [ ] 🟢🖥️ Dismissing closes the conflict (`DISMISSED`) with a note.
- [ ] 🖥️ Resolve/Dismiss require a note (button disabled until a note is entered).
- [ ] 🖥️ A resolved/dismissed conflict leaves the active list and appears under the matching
  status filter.

### 4c. Conflicting fields (value disagreements)

- [ ] 🟢 A value divergence (e.g. unit price, quantity, delivery date) opens a conflict carrying
  the per-field platform-vs-ERP values.
- [ ] 🖥️ The conflicting-fields table shows Field / Platform / ERP correctly; a single field is
  summarised inline in the queue ("Quantity (reseller 5, ERP 4)").

## 5. Failed deliveries & retry

- [ ] 🟢🖥️ A delivery-failure conflict in `REJECTED`/`RETRYING` can be **retried**: it re-drives
  delivery and, on success, the conflict closes on its own.
- [ ] 🟢🖥️ Retrying an order that is already `SENT_TO_ERP` is refused, and the UI shows a readable
  message ("already sent … resolve or dismiss instead"), **not** a raw error.
- [ ] 🖥️ The per-row **Retry** action and the drawer **Retry delivery** button behave the same.
- [ ] 🟢 A self-retrying transport failure (`erp_unavailable`/`connection_unavailable`) shows
  status **Retrying** in the queue.
- [ ] 🟢 Attempts counter increments on each retry.

## 6. Reconciliation loop (platform vs ERP drift)

- [ ] 🟢 The periodic reconcile detects a **value divergence** between the platform order and the
  ERP and opens/updates a conflict with the conflicting fields.
- [ ] 🟢 The reconcile detects **over-fulfilment** (shipped qty exceeds ordered) and opens a
  conflict.
- [ ] 🟢 The reconcile detects an **illegal status transition** reported by the ERP and opens a
  conflict.
- [ ] 🟢 A divergence that later matches again does not leave a stale open conflict.

## 7. Webhooks — inbound (ERP → platform)

- [ ] 🟢 A valid signed inbound webhook (status update / shipment / cancellation) is accepted and
  applied to the order.
- [ ] 🔒🟢 A webhook with a bad or missing signature is rejected.
- [ ] 🟢 An inbound event that conflicts with platform state (e.g. cancel after send, shipment
  exceeding the order) raises the matching conflict rather than corrupting the order.
- [ ] 🟢 A duplicate/replayed inbound webhook is idempotent (no double application).
- [ ] ☁️ The inbound webhook URL configured on the ERP mock points at the live API and is
  reachable.

## 8. Webhooks — outbound / Notifications (platform → reseller)

- [ ] 🖥️ The Notifications screen lists outbound webhook deliveries across all resellers with
  event type, status, attempts, and last response.
- [ ] 🟢 An order event the reseller subscribed to produces an outbound delivery attempt.
- [ ] 🟢 A failed outbound delivery retries with backoff and, after the max attempts, lands in the
  dead-letter queue.
- [ ] 🖥️ Adding a webhook endpoint for a reseller returns the signing secret exactly once.
- [ ] 🔒 Notifications never leak another reseller's data to the wrong endpoint.

## 9. Dead letters (failed-message DLQ)

- [ ] 🖥️ The Dead Letters screen lists failed messages with their reason and payload.
- [ ] 🟢🖥️ A dead letter can be **resent** and the action is recorded in history.
- [ ] 🟢🖥️ A dead letter can be **purged** and the action is recorded in history.
- [ ] 🖥️ Dead-letter **clustering** groups similar failures; the AI cluster explanation renders
  (or shows a clean "no signal"/unavailable state).
- [ ] 🖥️ The integration-health signal renders, and shows "no signal" rather than an error when
  the data source isn't available.
- [ ] 🖥️ Dead letters remain a separate view from the Conflict Queue (no duplication/confusion).

## 10. MCP servers (agent-callable ERP front doors)

- [ ] ☁️ The **NetSuite MCP** server is deployed and reachable over its URL.
- [ ] ☁️ The **SAP MCP** server is deployed and reachable over its URL.
- [ ] 🟢 The generic MCP server starts for a given `--erp-type` and exposes the expected tools.
- [ ] 🟢☁️ A tool call via the NetSuite MCP performs a real operation against the NetSuite mock
  (create/read an order) and returns the result.
- [ ] 🟢☁️ A tool call via the SAP MCP performs a read against the SAP mock (read-only) and returns
  the result; a write is reported as unsupported.
- [ ] 🔒☁️ When an auth token is configured, MCP calls without it are refused; with it, they
  succeed.
- [ ] 🟢 The MCP server reuses the platform's real ERP adapters (no duplicate ERP logic) and runs
  without the full app dependencies.

## 11. ERP field mapping (operator-assisted onboarding, if enabled)

- [ ] 🖥️ Uploading an ERP's sample export produces a draft field mapping proposal.
- [ ] 🖥️ The operator can review, edit, and approve the mapping.
- [ ] 🟢 An approved mapping is handed off to the adapter-codegen step and reflected on the
  connection's mapping status.

## 12. Operator UI — cross-cutting

- [ ] 🖥️ Every nav destination loads: Orders, Conflict Resolution, Notifications, Dead Letters,
  Connections, Resellers, Subsidiaries, (Mapping if enabled).
- [ ] 🖥️ Tables sort by their sortable columns and paginate correctly.
- [ ] 🖥️ Empty states are friendly ("No conflicts. Every order is flowing to its ERP."), not
  blank or broken-looking.
- [ ] 🖥️ Error states show a readable message and a retry affordance, never a raw stack/trace.
- [ ] 🖥️ Loading states show a spinner/placeholder, not a flash of "empty".
- [ ] 🖥️ Toasts appear for every mutation (success and failure).
- [ ] 🖥️ Drawers open/close, trap focus, and close on Escape.
- [ ] 🔒 The reseller-facing UI never shows an ERP name, instance, or ERP record id; only the
  operator UI does.

## 13. Non-functional

- [ ] 🔒 Security headers present on every response (CSP, HSTS, X-Content-Type-Options,
  X-Frame-Options, Referrer-Policy).
- [ ] 🔒 CORS allows only the configured UI origin(s); credentials mode is off (Bearer, not
  cookies).
- [ ] 🔒 Secrets (DB password, ERP credentials, signing secrets) are never returned by the API or
  shown in the UI or logs.
- [ ] 🔒♿ Keyboard-only navigation works across tables, filters, drawers, and forms.
- [ ] ♿ Color is not the only signal (badges have text, not just color); contrast meets the
  design tokens.
- [ ] 🎨 Theming uses the design tokens only (no stray hex/fonts); self-hosted fonts load.
- [ ] ⏱️ Key screens load within an acceptable time with a realistic conflict/order volume.

## 14. Data integrity & consistency

- [ ] 🟢 Event-sourced order state rebuilds consistently from its event stream (projection matches
  the aggregate).
- [ ] ☁️ No order is left in an impossible state (e.g. `SENT_TO_ERP` with an open
  `connection_unavailable` conflict) — this indicates out-of-band/seed data, not the real flow.
- [ ] 🟢 Architecture contracts hold (`lint-imports` → 0 broken): `sales` does not import
  `integration`; the domain stays framework-free.
- [ ] ☁️ DB migrations are at head in the target environment (`alembic current` == `alembic
  heads`).

---

## Quality gates (run before claiming any of the above "green")

- [ ] `python -m ruff format --check src tests migrations scripts` — clean.
- [ ] `python -m ruff check src tests migrations scripts` — "All checks passed!".
- [ ] `lint-imports` — "Contracts: N kept, 0 broken".
- [ ] `APP_PROFILE=memory python -m pytest src tests -q` — no failures.
- [ ] `npm --prefix ui run build` — clean (tsc + vite), when `ui/` changed.

## Known gaps to close before a full pass (as of this writing)

- [ ] SAP mock + both MCP container apps are deployed to staging (currently only `mock-netsuite`
  and `odoo` exist).
- [ ] Staging ERP connections are registered and resolvable (the current demo conflicts are all
  `connection_unavailable`).
- [ ] Staging demo data regenerated via the real flow so conflicts are consistent and retriable.
- [ ] Per-ERP end-to-end delivery confirmed in staging (Odoo, NetSuite, SAP), not just in unit
  tests.
