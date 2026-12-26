---
id: BE-31
title: Field Mapping/Overview/Status Rules/Errors pages — and the raw JSON/diff editor — still read mappingFixtures, not the real BE-08 backend
category: backend
severity: Medium
source: BE-30's acceptance criterion #4 ("record, explicitly, whether these pages should move off fixtures") — recorded here as its own ticket rather than silently left open
status: Open (new)
---

# The chat writes to a real document; every page that displays one still shows a fixture

**Related**: [BE-30](BE-30-no-seed-data-for-type-documents.md) seeded real `TypeDocument`
content and re-verified the mapping chat's `applyFieldMappingChatChange` path against it —
a chat-accepted change now genuinely changes the stored document (live-verified: a real
GraphQL `fieldMappings` query showed `sap-unit-price`'s `rule` actually change after
accepting a proposal in the browser). This ticket is the explicit, recorded answer to the
question BE-30 raised but deliberately did not resolve: should the *display* side of these
pages read that same real document?

## Problem

Confirmed directly by reading the code and driving the real UI, not by inference:

- `ui/src/data/mapping/api.ts` exports `mappingApi = fixtureMappingApi` — the Field
  Mapping page's field list, "made from" panel, saved examples, and version/draft/live
  state are **100% `ui/src/data/fixtures/erpTypes.ts` / `ui/src/data/mapping/fixtures.ts`**.
  The file's own header comment already says this: the chat "writes into BE-08's real,
  versioned [document], kept entirely apart from this page's fixture `FieldMapping` rows."
  The only real-GraphQL calls anywhere in that file are `chat()`/`applyChatChange()`.
- `ui/src/data/typeDocument/api.ts` exports `typeDocumentApi = fixtureTypeDocumentApi` —
  the "JSON (advanced)" raw-document/diff editor is **100% fixture, with no real-GraphQL
  exception at all** (unlike `mapping/api.ts`'s chat carve-out). Neither `sap-s4`'s nor
  `netsuite`'s own "Setup JSON" view (`/setup/erp-types/<type>/json`) shows a price field
  at all — re-checked live, directly, after an earlier draft of this ticket cited the wrong
  page for this. The actual formula is on the **SAP mapping page's own read-direction
  field list** (`/setup/erp-types/sap-s4/mapping`, "What we read back from SAP"): a "Unit
  price" field (`lines[].unit_price`), `Calculate` transform,
  `round(NetAmount / RequestedQuantity, 2)` — a **receive**-direction field, confirmed live
  with its own "MADE FROM"/sample-order panel and two passing saved examples. BE-30's own
  real seeded "Unit price" field is **send**-direction, a completely different field
  (`{"from": "net_price", "multiply": 0.95, "format": "number"}`) — the two aren't even
  comparable versions of the same field, just two unrelated fields with the same display
  name on two different directions of the same page, underscoring how disconnected the
  fixture and the real document are.
- **Field/id mismatch, beyond the formula above**: BE-30 renamed three `sap-s4` *send*-
  direction seed field ids to match this fixture's own real ids
  (`sap-s-po`/`sap-s-type`/`sap-s-sold`, for `PurchaseOrderByCustomer`/`SalesOrderType`/
  `SoldToParty`) specifically so a live chat test could resolve through the real UI. The
  fourth seeded `sap-s4` field (`sap-unit-price`, send-direction) has **no real
  send-direction counterpart on this fixture at all** — the fixture only has the
  unrelated read-direction "Unit price" described above — so it remains an arbitrary id.
  All of `netsuite`'s and `odoo`'s seeded field ids remain arbitrary too (the fixture has no
  NetSuite/Odoo field list to match against, since `erpTypeDetails` only has real content
  for `sap-s4`). This id mismatch is the same underlying gap as the first bullet above
  (the pages are fixture-backed, so they simply have no id namespace to agree with).
- The Overview, Status Rules and Errors pages read the same `erpTypeDetails` fixture
  object, so the same gap almost certainly applies to all three (not individually
  re-verified field-by-field in this pass — the Field Mapping and JSON pages were).
- The ERP types **catalog itself** (`erpTypes: ErpTypeSummary[]` in
  `ui/src/data/fixtures/erpTypes.ts` — the list `/setup/erp-types` renders, and the source
  of the `sap-s4`/`netsuite`/`odoo`/`dynamics-365` `typeId` strings the chat's `erpType`
  argument is built from) **has no backend-side equivalent at all.**
  `TypeDocumentService` treats `erp_type` as a free-text key, on demand, with no concept of
  a registered catalog of ERP type templates — there is nothing server-side to list.

The chat's `erpType` is literally the fixture's `typeId` string, passed straight through to
the real backend as a free-text key — confirmed again this session: the real backend holds
`sap-s4`/`netsuite`/`odoo` documents today (BE-30), reachable with those exact
lowercase keys, entirely decoupled from the display side, which never asks for them.

## Why this matters

Every real backend document BE-30 seeds (and any an operator saves for real, going
forward) is invisible on the pages whose entire job is to show it — an operator editing
"the SAP Field Mapping page" is reading `mappingFixtures`, not the document their own
`saveTypeDocumentDraft`/chat changes land in. The Field Mapping page's chat panel can
genuinely change a real field (BE-30 proved this), and then show the *old*, unrelated
fixture value sitting right next to it, unchanged — a seam that reads as a bug to any
real operator, not an intentional two-track design.

## Recommended fix (not attempted here — this is the recorded decision, scoped as its own ticket)

This is bigger than a quick fix, for three independent reasons, each enough on its own to
warrant its own scoping pass rather than a silent expansion of BE-30:

1. **Type mismatch.** The UI's fixture-era display types (`MappingFixture`,
   `ErpTypeDetail`, with `sources`/`formula`/`sampleResult`/`code`/per-connection `health`/
   `ownChanges` fields) are richer and shaped differently than the backend's GraphQL types
   (`FieldMappingType`/`StatusRuleType`/`ErrorRuleType`/`DocumentViewType`). Wiring real
   data means either slimming the UI's display model to what the backend actually returns,
   or growing the backend's GraphQL surface to carry the extra display metadata (health,
   per-connection usage counts, etc.) — a real design decision, not a mechanical swap.
2. **No backend catalog concept.** The `/setup/erp-types` list page (and its `typeId`
   routing) has nothing server-side backing it — introducing one (or deciding the catalog
   stays a client-side constant, with only its *content* becoming real) is its own decision.
3. **Draft/version state reconciliation.** The backend's real draft/live/retired +
   generic BE-01 approval workflow would need to replace the fixture's own invented
   version/`in_review` state machine on these pages — doable (the chat panel's own "pick
   the draft to change it" / "draft v2 waiting for approval" UI already assumes something
   like this shape) but not a drop-in, and worth confirming against BE-21's approval-hole
   fix and BE-26's draft/live override-clobber fix so this doesn't reopen either.

## Acceptance criteria

- [ ] Product/engineering decision recorded: do the Field Mapping/Overview/Status
      Rules/Errors pages and the JSON/diff editor move onto the real
      `typeDocument`/`fieldMappings`/`statusRuleSet`/`errorSettings` queries (and
      `saveTypeDocumentDraft`/`approveRequest` for writes), or does `ui/src/data/fixtures/
      erpTypes.ts` stay the source of truth for now, with a stated reason and a revisit
      trigger (e.g. "before the first real customer onboarding")?
- [ ] If moving to real data: a scoped plan for the three gaps above (display-type
      reconciliation, catalog-list source of truth, draft/version state), not a single
      sprawling PR.
- [ ] If staying fixture-only for now: the `mapping/api.ts` and `typeDocument/api.ts`
      header comments updated to say so explicitly (point at this ticket), so the next
      person reading "kept entirely apart from this page's fixture rows" knows it's a
      recorded decision, not an oversight.
