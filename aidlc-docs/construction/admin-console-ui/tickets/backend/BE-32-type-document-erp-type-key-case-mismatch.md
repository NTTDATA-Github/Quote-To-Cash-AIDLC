---
id: BE-32
title: TypeDocumentService's erp_type key is case-sensitive with no normalization anywhere - BE-17's live-delivery wiring silently does nothing for a document saved under the UI's lowercase key
category: backend
severity: High
source: found while live-verifying BE-30's seed data — the UI's Field Mapping/chat erp_type key ("netsuite"/"odoo"/"sap-s4", from ui/src/data/fixtures/erpTypes.ts's typeId) and the registered erp_instance's erp_type ("NETSUITE"/"ODOO", from registerErpInstance) are different strings, and nothing in between reconciles them
---

# A document an operator edits through the real UI/chat can never reach real delivery

**Related**: [BE-17](BE-17-mapping-document-not-wired-to-delivery.md) wired `TypeDocumentService.get_live_fields`/`get_live_status_rules`/`get_live_retry_policy` into live
delivery, status reconciliation and retry scheduling. [BE-30](BE-30-no-seed-data-for-type-documents.md) seeded real documents and proved the chat/GraphQL read/write path works —
but doing so surfaced this: the erp_type key the chat/editor UI uses and the erp_type key real delivery looks up are two different strings, with nothing that reconciles them.

## Problem

Confirmed by reading the code, not by inference:

- `ui/src/data/fixtures/erpTypes.ts` defines the catalog `typeId`s the Field Mapping/Status
  Rules/Errors pages and the mapping chat use as `erpType`: lowercase `"sap-s4"`,
  `"netsuite"`, `"odoo"`, `"dynamics-365"`. Every GraphQL call these pages make
  (`fieldMappings`, `saveTypeDocumentDraft`, `proposeFieldMappingChange`, ...) sends this
  exact lowercase string as `erpType` — confirmed directly: BE-30 seeded and queried
  documents under these exact keys.
- `scripts/seed_demo.py`'s `registerErpInstance` mutation (and the real onboarding flow)
  registers real connections under uppercase `erp_type` values — `"ODOO"`, `"NETSUITE"` —
  and `src/modules/integration/erp/infrastructure/registry.py` wires its real-delivery
  adapters under those same uppercase keys (`"ODOO": ConfigEngineAdapter(...)`,
  `"NETSUITE": ConfigEngineAdapter(...)`), each constructed with `erp_type=` set to that
  uppercase string.
- `DocumentBackedProfileRepository.get(erp_type, connection_id)` (BE-17,
  `type_document/infrastructure/document_backed_profiles.py`) is called with that
  **uppercase** adapter-bound `erp_type` at real delivery time, and passes it straight
  through, unchanged, to `self._documents.get_live_fields(erp_type, connection_id)` /
  `get_live_error_rules(erp_type)`.
- `TypeDocumentService`/`MemoryTypeDocumentRepository`/`PostgresTypeDocumentRepository`
  key everything by exact-match `erp_type` string — grepped the whole `type_document`
  module for `.lower()`/`.upper()` on `erp_type`: zero hits outside the unrelated chat
  message-matching helpers. The only place that *does* normalize case is the unrelated
  static builtin-profile loader (`config_engine/infrastructure/builtin_profiles.py`'s
  `_load()`, which does `erp_type.lower()` to find `builtin_profiles/<name>.json` — a
  different repository entirely, and the reason this went unnoticed: the builtin profile
  still loads fine either way, it's only the document *overlay* on top of it that silently
  finds nothing).

**Net effect**: a document saved under `"odoo"` or `"netsuite"` (the only keys the real
UI/chat ever sends) is **never found** by `get_live_fields("ODOO", ...)` /
`get_live_fields("NETSUITE", ...)` at real delivery time — it returns `[]`, so
`DocumentBackedProfileRepository.get()` falls straight through to `base` (the static
builtin JSON profile, untouched), with no error, no log, nothing visibly wrong. An operator
who edits a Field Mapping through the real console, gets it approved, and watches a real
order go out believes their edit is live. It silently isn't.

**Live reproduction (2026-12-26, against the running shared dev stack, memory profile)**:
not just traced in code — reproduced directly.
- `typeDocument(erpType: "odoo")` → a real version (BE-30's seeded document, version
  number advances each time that ticket's seed is re-saved). `typeDocument(erpType:
  "ODOO")` and `"Odoo"` → `version: 0` (nothing) on the exact same running process, same
  document, queried back to back.
- Registered a real sandbox `ODOO` connection (`registerErpInstance`, confirmed via
  `erpInstances` deleted again after this check, re-confirmed via a second `erpInstances`
  query showing none left) and called the real Request Tester's
  `prepareTesterRequest(connectionId, orderId: "sample", operationId: "submit")` against
  it: the prepared request body showed `"price_unit": 100.0` (not BE-30's seeded `net_price
  * 0.95` = 95) and **no `origin`, `warehouse_id`, or `company_id` keys at all** — three
  keys BE-30's real seeded document adds that exist nowhere in the static profile, so their
  total absence is unambiguous (unlike `client_order_ref`, which happens to equal
  `"SAMPLE-0001"` either way in this sample order — not usable as evidence on its own).
  This is the **unmodified** `builtin_profiles/odoo.json` default, with none of BE-30's
  seeded field overrides applied, confirming `DocumentBackedProfileRepository.get("ODOO",
  ...)` genuinely finds no document and falls straight through to `base`, exactly as traced
  above.

## Why it matters

This is the exact kind of gap BE-30 exists to catch: code that is correct in isolation
(BE-17's wiring logic, BE-30's seed/chat verification) but has never been exercised
end-to-end with both halves using the same key, so the seam between them was never
exercised either. Not caught by BE-30 itself because BE-30's acceptance criteria were
about the chat/GraphQL read-write path (which only ever uses the lowercase UI key), not
about proving a seeded document reaches a live order (out of scope per BE-30's own AC).

## Recommended fix (not attempted here — a BE-17/registry-level decision, not a BE-30 one)

Pick one canonical casing for `erp_type` as the single key every layer uses, and normalize
at the boundary that currently lets them diverge — most likely:
- Make the UI's catalog (`erpTypes.ts`) and the connection-registration flow agree on one
  casing (uppercase, matching `erp_instance.erp_type` and `registry.py`'s adapter keys,
  since that's the side real delivery can't easily change), or
- Normalize in `TypeDocumentService`/the repositories themselves (store and look up by a
  single canonicalized form, the way `builtin_profiles.py` already does for its own,
  unrelated lookup).

Either way, this also affects [BE-31](BE-31-mapping-pages-still-fixture-only.md): whichever
casing the pages move to when they stop reading fixtures should be the same one this
ticket settles on, not a third independent choice.

## Acceptance criteria

- [ ] One documented, canonical `erp_type` casing/format used consistently by: the UI
      catalog / chat `erpType` argument, `registerErpInstance`'s `erp_type`, `registry.py`'s
      adapter keys, and every `TypeDocumentRepository`/`InstanceOverrideRepository` key.
- [ ] A document saved for a real, registered connection's erp_type is proven, live, to
      patch that connection's real delivered request (not just that `fieldMappings` reads
      it back) — the actual gap BE-30 didn't close.
- [ ] A regression test: seeding a document under the UI's key and submitting a real order
      through that erp_type's adapter shows the document's field mapping actually applied.
