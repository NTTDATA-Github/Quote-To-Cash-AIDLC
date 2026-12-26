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

- [x] One documented, canonical `erp_type` casing/format used consistently by: the UI
      catalog / chat `erpType` argument, `registerErpInstance`'s `erp_type`, `registry.py`'s
      adapter keys, and every `TypeDocumentRepository`/`InstanceOverrideRepository` key.
- [x] A document saved for a real, registered connection's erp_type is proven, live, to
      patch that connection's real delivered request (not just that `fieldMappings` reads
      it back) — the actual gap BE-30 didn't close.
- [x] A regression test: seeding a document under the UI's key and submitting a real order
      through that erp_type's adapter shows the document's field mapping actually applied.

## Resolution

**Canonical casing (AC1):** normalized inside `TypeDocumentService` itself, at the single
chokepoint every caller already passes through — reused the pre-existing, already-
established `normalize_erp_type` (`value.strip().upper()`, ADR-0021), not a second,
competing normalization scheme. Added `erp_type = normalize_erp_type(erp_type)` as the
first real use of the parameter in every public method (`get_document_view`,
`get_merged_fields`, `get_merged_status_rules`, `get_live_fields`,
`get_live_status_rules`/`resolve_canonical_status`, `get_error_settings`,
`get_live_error_rules`, `get_live_retry_policy`, `save_draft`, `apply_field_change`,
`approve_version`, `save_instance_override_draft`, `current_version`,
`apply_instance_field_override`) in
`src/modules/integration/erp/type_document/application/service.py`. Both the UI/chat's
lowercase key and a real adapter's uppercase key now converge on the same canonical form
before touching any repository — neither side had to change its own casing.

**Wire-level regression test (AC3):** added
`tests/integration/test_be32_document_patches_real_odoo_submit.py`, which saves and
approves a document under lowercase `"odoo"` (the exact field BE-30 already seeds for real
— `odoo-po-ref`, `submit.args.0.0.origin` ← `client_reference`), wires it through
`DocumentBackedProfileRepository` exactly the way `registry.py`'s real `build_adapter_registry`
does, builds a real `ConfigEngineAdapter("ODOO", ...)`, and submits a fake order through it
with a faked Odoo JSON-RPC transport (same depth as `test_odoo_engine_against_fake_rpc.py`'s
own fakes) — asserting the actual captured `create` call's `origin` field equals the
submitted order's `client_reference`. This is deliberately a separate file from
`type_document/tests/test_document_backed_profiles.py` (whose own docstring already says it
proves the overlay "in isolation from any real HTTP transport," pointing at
`test_odoo_engine_against_fake_rpc.py` "for the wire-level proof" — this ticket's AC3 is
exactly that wire-level proof, so it belongs beside that file, not inside the isolated-unit
one). The existing, shallower unit test in `test_document_backed_profiles.py`
(`test_document_saved_under_the_uis_lowercase_key_patches_a_real_uppercase_adapter_call`)
is left in place too — it still correctly proves the overlay mechanism itself in isolation.

**Live proof (AC2), against the real running dev stack (2026-12-26), after restarting the
API to pick up this fix:**
1. Saved and approved a real `TypeDocument` under lowercase `"odoo"` via
   `saveTypeDocumentDraft`/`approveRequest` directly against the real GraphQL API (the exact
   same `odoo-po-ref` field as the regression test above) — the Field Mapping page's own
   chat UI refused to accept input here ("v1 of Odoo is live and read-only," a client-side
   gate on the fixture's own version state, BE-31's own known gap — called the mutations
   directly instead, same as BE-30's own live verification did for a different field).
2. Registered a brand-new, real Odoo connection (`inst_20729c8eaa79`, "BE-32 live verify")
   through the actual Connect wizard end to end — real sign-in against the live local Odoo,
   a real subsidiary, "Follow the Odoo standard mapping" (i.e., this connection has no
   override of its own — whatever it receives comes from the type-level document above) —
   and went live.
3. Step 6's own dry-run preview ("What your Odoo will receive") showed
   `[0][0].origin: SAMPLE-0001` — the type document's rule, genuinely applied, on a real
   registered connection, through the real resolution path (product/uom/tax ids looked up
   live against the real Odoo).
4. Re-confirmed the same result independently through the Request Tester (BE-18) in "Send
   for real" mode for this exact connection's "Submit the order" operation: the fields-sent
   preview again showed `[0][0].origin: SAMPLE-0001`, resolved from this connection's own
   real credentials and a live product/uom/tax lookup, not a canned sample. (The actual send
   itself is blocked for a "production"-environment connection — a separate, existing safety
   guard; the point of this check was the resolved request body, which is built the same way
   whether or not the send itself proceeds.)

This closes the live gap this ticket's own earlier "Live reproduction" section demonstrated
(step 6's dry-run / the Request Tester showing the *unmodified* static profile, with no
`origin`/`warehouse_id`/`company_id` at all) — the same two live surfaces now show the real
document's field genuinely applied.

The verification connection/document are left in place in this memory-profile dev stack;
both disappear on the next API restart (nothing here is migrated or persisted beyond this
process's lifetime).

**Scope note — a Postgres migration for already-persisted lowercase rows is not attempted
here, deliberately:** `erp_type_documents`/`erp_instance_overrides` have a real
`PostgresTypeDocumentRepository`, so a production/staging Postgres deployment carrying
lowercase rows saved before this fix would need one. This ticket's own AC names none, and
nothing found in this engagement indicates such an environment exists yet (this repo's only
running instance in this engagement is the local memory-profile dev stack, which has no
persistence across a restart to strand). Flagging it here rather than silently skipping it:
whoever first points this fix at a real Postgres environment with pre-existing documents
should check for stranded lowercase `erp_type` rows (and the `(erp_type, version)` collision
case a migration would need to handle) before relying on them being found post-fix.
