# ADR-0027: Conflict resolution — operator surface, detection catalog, and data model

| | |
|---|---|
| Status | Proposed (amended 2026-12-02 — scoped to the operator; see "Amendment" below) |
| Affects | `integration.conflicts`, `integration.webhooks_inbound`, `integration.erp` (reconcile/adapters), `sales.ordering` (detection signals), operator GraphQL + `ConflictResolutionPage` UI |

## In one sentence

The operator conflict-resolution page has a fixed three-section shape — **Conflict Queue**,
**Failed Events**, **ERP Sync Status** — fed by a detection catalog (the 33-item conflict
taxonomy); this ADR records what data each section needs, where it comes from, how we detect
it without breaking the `sales ⊥ integration` boundary, and the scope line beyond which the
taxonomy exceeds what the platform can do today.

## Why this needed a decision

An architect supplied two artefacts: a 33-item **conflict taxonomy** (what can go wrong) and a
three-section **UI page** (how an operator sees and resolves it). They are the two halves of one
system — the taxonomy is the detection backlog, the page is the surface — but the platform today
only detects a sliver (failed *outbound* delivery, plus status-after-terminal from Increment 1),
resolution changes nothing, and two of the page's sections have no backing at all. We need one
record of the target, the mapping between the halves, and an honest boundary.

| Problem | Detail |
|---|---|
| The page needs data the model doesn't hold | "Conflicting Fields (reseller 5, ERP 4)" needs a two-sided per-field diff; "Assigned To / In review" needs an assignee + a claim step; both are absent (the assignee column was even dropped in migration 0024). |
| Two whole sections are unbacked | **Failed Events** is a failed-domain-event ledger that isn't assembled anywhere; **ERP Sync Status** (last sync / pending+failed write-backs / lag) has no source — there is no write-back pipeline or per-connection sync tracker. |
| Detection lives on the wrong side of a boundary | The conditions (illegal status, over-count, value drift) are known in `sales` (the `Order` aggregate), but `sales` must not import `integration`/`conflicts` (import-linter). Signals must leave `sales` as return values/derived facts and be recorded by the integration side. |
| The taxonomy over-reaches the platform | ~7 items assume a **supplier/courier** source that doesn't exist; several assume **ERP write-back** (no adapter `update`); "meaning" items (13–16) are semantic; "documents" (29–30) have no home on the page. |

## The decision

### 1. Three sections, three intents
- **Conflict Queue** — genuine two-sided disagreements an operator resolves ("decide which side
  wins"): Values (#9/#10/#12), Meaning (#13–16), line-identity (#7), status contradictions (#20–22).
- **Failed Events** — an event that couldn't be processed, retried or reviewed: order-identity
  attribution (#1–5), illegal/backwards/post-terminal status (#17–19), concurrency (#23–26),
  timing (#27–28), over-count (#11).
- **ERP Sync Status** — platform↔ERP drift and reachability (Divergence #31–33, unavailable #4).

### 2. Data model additions (only what a section needs)
- `OrderConflict.source` (`DELIVERY` | `RECONCILE`) — so a data divergence and a delivery
  rejection coexist; open-uniqueness becomes per `(order_id, source)`. **(Step 1)**
- `OrderConflict.conflicting_fields: [{field, platform_value, erp_value}]` — the Conflict Queue's
  marquee column. **(later phase)**
- `OrderConflict.assigned_to` (re-added) + an assign/claim action that also realises "In review".
- A **`failed_events`** read model: `{event_type, reason, priority, retries, age, status}`.
- A per-connection **write-back outbox** (`pending`/`failed`/`succeeded` + timestamps) and a
  **sync tracker** (last successful inbound apply) — the ERP Sync Status backing.

### 3. Detection is boundary-safe
The `Order` aggregate (sales) exposes *derived facts* (e.g. `over_fulfilled_lines()`) or returns
outcomes (e.g. `StatusApplyResult`, Increment 1); the integration-side callers
(`InboundWebhookService`, `ReconcileSweeper`, the fulfillment consumer via a sales-defined sink)
open the conflict / failed-event. No `sales → integration` import is ever added — verified by
import-linter.

### 4. Resolution: advisory now, bounded-acting later
Resolution stays advisory through the value-diff phase. "Acting" (Phase 3) is **operator-
triggered** and goes through existing aggregate commands — **re-drive delivery** (re-emit
`OrderReadyForDelivery`) and **accept a value into the platform**. Writing a corrected value
**back to the ERP** needs a new adapter `update_order` capability and is deferred (ADR-0024's
suggest-never-mutate stance holds: nothing acts automatically).

### 5. Build order (each step ships working + tested)
1. **`source` discriminator + over-count detection (#11)** — *this increment.*
2. `conflicting_fields` + value comparator (+ an adapter read of ERP order values).
3. `assigned_to` + claim/In-review.
4. Resolve-that-acts + the Failed Events read model and its Retry action.
5. Write-back outbox + sync tracker → the ERP Sync Status section.

### 6. Scope line (what the taxonomy asks for but we will NOT build without a new capability)
- **Supplier/courier as a source** (#2/#8/#10/#12/#20/#21/#29 references) — the platform is
  reseller ↔ platform ↔ ERP only; out of scope until a supplier/courier integration exists.
- **ERP write-back** (#26/#31, and the write-back columns of ERP Sync Status) — needs adapter
  `update_order`; gated behind that capability.
- **Mapping-version "meaning"** (#13–16) — AI-assisted *suggestion* at best, not reliable detection.
- **Documents & assets** (#29–30) — no home on the three-section page; out of scope (or a future
  fourth section).

## Alternatives considered

| Option | Rejected because |
|---|---|
| Put all 33 into one "conflicts" table/queue | The taxonomy has three distinct operator intents (resolve a disagreement vs retry a failed event vs watch sync health); collapsing them loses the page's structure and the different actions each needs. |
| Detect in `sales` and call `conflicts` directly | Breaks the `sales ⊥ integration` import contract. Signals leave `sales` as values/derived facts instead. |
| Make resolution write back to the ERP now | No adapter `update` operation exists; and automatic mutation violates ADR-0024. Bounded, operator-triggered actions first. |
| Build supplier/courier + documents to cover the whole taxonomy | A much larger integration the platform has no model for; would stall the 80% that is buildable now. Explicitly scoped out. |

## Consequences

| | |
|---|---|
| ✅ | One record maps the taxonomy to the page to the build order, so "working" is defined per column. |
| ✅ | Detection stays boundary-clean (proven in Increment 1); each phase is independently shippable. |
| ✅ | The honest scope line stops the team from promising supplier/courier, write-back, or semantic "meaning" detection the platform can't yet deliver. |
| ⚠️ | The backend capability is complete after steps 1–4a; the remaining work is the UI rendering pass over data the API now exposes. |
| ⚠️ | Over-count (#11) and the other divergences surface as conflict records; "Failed Events" is a flat/event view of that same data, not a separate store. |

## Amendment — scoped to the operator (2026-12-02)

This page is for one audience: the distributor's own back-office staff, specifically the
**Order Ops** role (every conflict mutation is `require_role("ORDER_OPS")`; reads are open
to any of the three back-office roles; ERP identity is back-office-only per the design
rules — see `src/api/graphql/context.py` for the full role model). Two scope decisions
follow, superseding the original three-section framing:

- **ERP Sync Status is dropped.** Per-connection sync/write-back health is *observability*, not
  conflict resolution — a different user (platform/SRE) and largely covered already by
  `integration_health` and the dead-letters view. It does not belong on this page. (Removes the
  former step 5 and the "build a write-back pipeline to feed a dashboard" work.)
- **"Failed Events" is a *view* of the conflict data, not a new subsystem.** Its rows (ERP
  rejected, over-count, status events) are the same conflicts/divergences the Conflict Queue
  already holds, shown as a flat event-typed list with Retry (= re-drive, step 4a) / Dismiss
  (= resolve). No separate read model is built.
- **Dead-letters stays separate.** It is the infrastructure queue-DLQ view across all five
  subscriptions (resend/purge) — a different layer and population from order-level conflicts; not
  merged into this page, not removed.

## Revisit when
- A supplier/courier integration is added → the taxonomy items that assume it become in-scope.
- The adapter gains `update_order` → ERP-side write-back and "accept the reseller's value into
  the ERP" become possible.
- A dedicated integration/monitoring surface is wanted → that is where ERP Sync Status belongs,
  alongside `integration_health` and dead-letters — not the conflict page.
