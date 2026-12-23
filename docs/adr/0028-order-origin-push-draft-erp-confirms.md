# ADR-0028 — An order starts here as an unconfirmed draft; the ERP's own confirmation is the real event

| | |
|---|---|
| Status | Accepted — amends [ADR-0019](0019-order-routing.md) |
| Affects | `ordering`, `quoting`, `integration/erp`, outbound webhooks |

## In one sentence

A reseller's PO is written into the ERP as an unconfirmed record (Odoo Quotation /
NetSuite Pending Approval); nothing in this product confirms it; the ERP's own
confirmation is what starts the canonical status the rest of the system already tracks.

## Why this needed a decision

| Problem | Detail |
|---|---|
| Two undocumented, contradictory models shipped | [ADR-0019](0019-order-routing.md) (Oct 9, Accepted) states this product "does not issue quotes and it does not create purchase orders or sales orders" — people sell in the ERP, we only discover and adopt. Commit `3d585d6` (Dec 4, *"Quote-to-order push flow for resellers"*) shipped the opposite: `issueQuote` + `submitOrder` creating real ERP sales orders from this app. Neither commit updated or superseded the other's ADR. Both code paths are live today. |
| The two models aren't actually incompatible, once you look at what `submit()` does | `OdooAdapter.submit()` calls `sale.order.create` and nothing else — the record it creates sits in `state: "draft"` (a Quotation, not a confirmed Sales Order). `NetSuiteAdapter`'s status mapper comment independently says the same thing in different words: *"'Pending Approval' is deliberately no-transition: the order exists but isn't confirmed yet."* Two adapters, written at different times, landed on the same shape without coordinating. |
| ADR-0019's discover/notify machinery already does the right thing for this | `fetch_status` already polls native ERP state and only reports a canonical transition once the ERP's own state moves (`_map_odoo`/`_map_netsuite` return `None` for the unconfirmed state, a real transition once confirmed). This is the exact mechanism needed to detect "the ERP confirmed it" — it just needed to be recognized as the answer, not replaced. |

## The decision

- A reseller's PO (received however BE-14 ends up receiving it — today, an operator
  relaying it) is written into the ERP via `submitOrder`, same as today, but this is now
  explicitly understood as creating an **unconfirmed** record in the ERP, not a finished
  sales order. The product makes no claim that the order is real until the ERP says so.
- Nothing in this product calls an equivalent of Odoo's `action_confirm` or approves a
  NetSuite "Pending Approval" order. Confirmation authority stays entirely with whoever
  (or whatever process) in the ERP reviews and confirms it — matching ADR-0019's original
  principle that this is a partner application, just applied to the confirmation step
  rather than to order creation.
- The existing reconcile sweep (`ReconcileSweeper`, `fetch_status`) is the correct, already
  -built mechanism for detecting that confirmation and driving the reseller notification —
  nothing new needs to be built for this part.
- **Quote origin is unaffected and is not reopened by this ADR.** [ADR-0016](0016-price-from-quote-not-catalog.md)'s
  reasoning — a reseller's price is a commercial agreement this product manages, not a
  context-free ERP attribute — still holds and is explicitly reaffirmed, not revisited.
- The "waiting on ERP confirmation" state should be made visible and distinguishable to
  an operator (tracked as a gap in [BE-07](../../aidlc-docs/construction/admin-console-ui/tickets/backend/BE-07-order-timeline-projection.md)),
  since today it is indistinguishable from any other "waiting" reason and nothing prompts
  anyone to act on it.

## Alternatives considered

| Option | Rejected because |
|---|---|
| Revert to ADR-0019's model in full: this product only discovers orders, never creates them | Contradicts the real, working, tested quote-to-order flow already shipped and relied on; would mean deleting real capability rather than naming what it actually does. |
| This product also confirms the order (call Odoo's `action_confirm` / approve NetSuite's Pending Approval automatically) | Reopens exactly what ADR-0019 was protecting against: this product deciding something that is the ERP users' operational call (inventory, credit, fulfillment capacity). The whole point of the draft/unconfirmed state is that a human or process *in* the ERP makes that call. |
| Treat the two commits as a genuine conflict needing arbitration between two "sides" | Once `submit()`'s actual behavior was read, there was no conflict to arbitrate — both adapters already independently chose "create unconfirmed, let the ERP confirm." This ADR documents a decision that was effectively already made in code, twice, without being named. |

## Consequences

| | |
|---|---|
| ✅ | Resolves a real, previously undocumented contradiction between two accepted-looking commits with no reconciling ADR. |
| ✅ | No new mechanism needed for status tracking or notification — `ReconcileSweeper`/`fetch_status` already do exactly this job. |
| ✅ | Confirmation authority stays with the ERP's own users, preserving the actual intent behind ADR-0019 (this product doesn't decide fulfillment-capability questions) while still letting resellers' POs reach the ERP at all. |
| ⚠️ | An order can sit unconfirmed indefinitely if nobody in the ERP notices it — there is no automated reminder or escalation for this today (tracked in BE-07/BE-06). |
| ⚠️ | `fetch_partner_orders`'s own comment ("Sales orders that already exist for this partner. We do not create them.") is now only half true in spirit — it's accurate about what that specific method does, but misleading about the product as a whole, since `submitOrder` on the same adapter does create them. Worth a doc-comment fix, not a behavior change. |

## Revisit when

A reseller needs true self-service with no operator relay at all (BE-10's inbound Order
API decision) — that changes who authors the draft, not whether the ERP still confirms it,
so this ADR likely still holds; or if any ERP's confirmation step turns out to need this
product to participate in it directly (e.g., supplying a piece of data the ERP's own
confirmation flow can't get elsewhere) — that would be new information this ADR didn't
have.
