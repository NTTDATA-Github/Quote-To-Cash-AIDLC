---
id: BE-30
title: No ERP type document (Field Mapping/Status Rules/Error Handling) has ever been seeded with real data, in any profile
category: backend
severity: Critical
source: discovered while independently re-verifying BE-29's live claim (2026-12-25) — querying the real fieldMappings/typeDocument GraphQL fields directly returned an empty list for every erp_type tried
status: Closed (uncommitted as of 2026-12-26 — coordinator to add the commit hash once committed) — real seed path added for sap-s4/netsuite/odoo, live-verified in both profiles and against the real mapping chat; see Resolution below
---

# The real document-model backend (BE-08) has no seed data anywhere

**Related**: [BE-08](BE-08-field-mapping-configuration-model.md) built this document model;
[BE-13](BE-13-mapping-chat-real-extraction.md), [BE-17](BE-17-mapping-document-not-wired-to-delivery.md),
[BE-24](BE-24-mapping-assistant-falls-back-to-clarification.md), [BE-26](BE-26-instance-override-draft-clobbers-live.md),
[BE-27](BE-27-error-retry-settings-not-enforced.md), [BE-29](BE-29-mapping-chat-no-field-id-scoping.md) all
build on it. Every one of them has been "live-verified" against the **UI's fixture data**,
never against this real backend holding any actual content.

## Problem

Confirmed directly: queried the real GraphQL API (`fieldMappings(erpType: ...)`,
`fieldMappings(erpType: "NETSUITE")`, every casing variant for SAP) against a freshly
started `APP_PROFILE=memory` backend — **every single one returns `[]`.**
`TypeDocumentService.get_merged_fields` reads `TypeDocumentRepository.get_live`/
`get_draft` (`_effective_for_edit`), which in the memory profile is
`MemoryTypeDocumentRepository()` — a plain in-process dict, empty on every process start,
with **no seed step anywhere**: `grep`-ing `scripts/*.py` for any TypeDocument-seeding
logic finds nothing at all. `scripts/seed_demo.py` seeds `erp_instance`s, orders, quotes,
resellers — never a single ERP type document.

Meanwhile, the UI's Field Mapping/Overview/Status rules/Errors pages all show rich,
plausible content — "v1 live," "Draft v2 waiting for approval," a "Unit price" field with
a real-looking `Calculate` transform, test examples that pass — **none of it real.**
`ui/src/data/mapping/api.ts`'s own header comment already says this plainly: "the document
[the chat] writes into is BE-08's real, versioned one, kept entirely apart from this
page's fixture `FieldMapping` rows" — the field *list/versions/drafts* shown have always
been `mappingFixtures`, a local in-memory JS store, never a real GraphQL query.

## Why it matters

Every "live verification" of the chat assistant across BE-24/BE-29 (including by this
engagement's own coordinator) was testing a **real code path with an empty fields list**:
the LLM reasoned fluently from the message text alone and produced plausible-sounding
replies, but `fields_by_id` was empty every time, so **no field ever genuinely resolved**
— not because of a logic bug (BE-29's fallback logic is correct, confirmed by unit test and
by code read), but because there was nothing to resolve against. The "4 of 5 turns were
correct" claim from BE-24's closure is true only in the sense that the model's *prose* was
context-appropriate; the real resolve-to-a-known-field mechanism this whole document model
exists for has never actually been exercised with real data, in this environment, at all.

This also means the Field Mapping/Status Rules/Errors **pages themselves are not wired to
the real backend for anything but the chat call** — a genuinely bigger gap than any single
ticket above scoped, hiding in plain sight because the fixture content looks complete and
plausible.

## Recommended fix

- Add a real seed path for ERP type documents — either extend `scripts/seed_demo.py` or
  add a sibling script that calls `saveTypeDocumentDraft`/`approveTypeDocumentVersion` (or
  writes directly to the repository) for at least SAP S/4HANA and NetSuite, with a field
  set rich enough to actually exercise transforms (`copy`, `calculate`, `condition`,
  `fixed`), status rules, and error rules — not a trivial one-field stub.
- Once seeded, re-verify BE-24/BE-29's live claims against this *real* data — the field
  genuinely resolving by id, a chat-proposed change actually changing the stored document,
  the Request Tester/dry run reading the real document's actual content — not just that
  the LLM call succeeds.
- Separately, decide whether the Field Mapping/Overview/Status rules/Errors **pages'**
  field list, version history, and draft state should also be read from the real backend
  (`fieldMappings`/`typeDocument` queries already exist) instead of `mappingFixtures` — this
  may already be out of scope for a quick fix, but it should be a recorded decision, not an
  accident nobody noticed.

## Acceptance criteria

- [x] At least one ERP type has a real, seeded `TypeDocument` (live version with fields
      covering `copy`/`calculate`/`fixed` transforms at minimum) in both the memory and
      postgres profiles.
- [x] `fieldMappings(erpType: "<that type>")` returns real data, not `[]`, confirmed by
      direct query, not just by reading the UI.
- [x] BE-24/BE-29's live-chat claims are re-verified against this real, seeded data —
      a message naming a real seeded field produces a change whose `fieldId` genuinely
      resolves via `fields_by_id`, not just a plausible-sounding reply.
- [x] Recorded, explicitly: whether the Field Mapping/Overview/Status rules/Errors pages'
      own field list and version/draft state should move off `mappingFixtures` onto the
      real backend, or whether that's deliberately staying fixture-only for now (and why).

## Resolution (2026-12-26)

**Seed path**: `scripts/seed_demo.py` gained a `TYPE_DOCUMENTS` dict (one rich
`TypeDocumentContent` per erp_type: `sap-s4`, `netsuite`, `odoo` — the exact lowercase
`typeId` strings `ui/src/data/fixtures/erpTypes.ts` uses, which is what the UI actually
sends as `erpType` to the chat mutations; this is a different, free-text key namespace
from the uppercase `ODOO`/`NETSUITE` `erp_instance.erp_type` this same script already
registers — see BE-32 below, this divergence has a real, live-reproduced consequence, not
just a naming oddity) and a `_seed_type_documents()` step, called from `main()`. Each
document covers `copy`/`calculate`/`condition`/`fixed` transforms, 3 status rules, 3 error
rules (including an `otherwise` catch-all) and a retry schedule — not a one-field stub.
Goes through the real GraphQL mutations (`saveTypeDocumentDraft` → `approveRequest`), the
same path a real operator uses: an `INTEGRATION`-role user (`integration1`) saves the
draft, an `ADMIN`-role user (`operator1`) approves it, matching BE-01's self-approval rule
(the same user can't do both). All three documents' `examples`/`schema`/`syntax`/
`connections`/`secrets` checks pass for real (verified via the real `DocumentCheck`
computation, not asserted). `_seed_type_documents()` checks each erp_type's current version
first and skips it if one already exists (same "run once per API start, don't blow up on a
second run" pattern `_seed_odoo`'s existing-order check already uses elsewhere in this
script) — verified by running the unmodified function twice against a fresh, disposable
memory-profile API process on a spare port: the first run seeds all three, the second skips
all three, cleanly.

**Every field's `technical_name` and `rule.from` is checked against the real profiles/order
model, not just plausible-sounding** (a gap a review pass caught after the first draft of
this seed data): `builtin_profiles/{netsuite,odoo}.json` have no `createSalesOrder`/
`create_sale_order` operation at all — the real operation is `submit`, and the real
per-line price/PO-ref paths are nested inside an `each`/`map` (NetSuite) or an Odoo
`(0, 0, {vals})` one2many create tuple (Odoo), not flat siblings. Similarly, `"list_price"`
and `"po_reference"` are test-fixture names from `type_document/tests/test_chat_proposal.py`
that don't exist anywhere in `OrderReaderAdapter.read_payload`'s real scope — the real keys
are `net_price` (post-discount, from `config_engine/application/order_lines.py`'s line
normalization) and `client_reference`. Fixed every `technical_name`/`rule.from` to the real
paths and keys (`scripts/seed_demo.py`'s inline comments cite the exact source each one was
checked against), and proved the fix — not just asserted it — by constructing
`DocumentBackedProfileRepository(BuiltinProfileRepository(), svc)` in-process with the
corrected netsuite/odoo documents saved under their real uppercase keys: the patched
`submit` operation's `body`/`args` show every seeded rule landing exactly where the real
request reads it (NetSuite's `item.items.map.rate` and Odoo's `order_line.map[2].price_unit`
both correctly replace the real `net_price` rule; NetSuite's `otherRefNum` correctly
replaces the real customer-PO path; the new top-level `customFieldList`/`warehouse_id`/
`company_id` keys add in cleanly with no crash, confirmed via `RestHttpSender`/the JSON-RPC
sender serializing whatever the resolved body/args dict holds, no fixed schema in the way;
`warehouse_id`/`company_id` were also given `"format": "integer"`, matching the real
`partner_id` field's own convention, since Odoo's JSON-RPC `create()` expects true
integers for relational ids, not numeric strings). This in-process proof is now a
permanent test (`tests/test_seed_demo_type_documents.py`'s
`test_netsuite_submit_body_keeps_idempotency_and_customer_id_untouched` and
`test_odoo_submit_args_keeps_idempotency_and_customer_id_untouched`), not a one-off script —
it builds the real resolved request against a realistic payload where `order_id` and
`client_reference` deliberately differ (unlike the GraphQL layer's own `_SAMPLE_DRY_RUN_ORDER`,
where they're coincidentally identical, which would hide a field pointed at the wrong one),
and asserts the idempotency fields (NetSuite's `externalId`, Odoo's `client_order_ref`)
still equal `order_id`, the customer id fields still equal `erp_customer_id`, the two
`otherwise`-only condition fields actually resolve to `otherwise` against this realistic
payload, and Odoo's `warehouse_id`/`company_id` are real Python `int`s. The original
`ns-customer-id` "fixed" field targeted `entity.id` — the real per-order customer ID,
populated `from: erp_customer_id` — with a hardcoded constant, which would have sent every
NetSuite order under the same customer; replaced it with a new `customFieldList.channel`
field instead (untested against a real NetSuite REST API schema — this repo's own profile
JSON is the only thing confirming it doesn't collide with anything). Two `condition`
fields (`sap-s-type`/`ns-order-priority`'s `priority`, `odoo-warehouse`'s
`ship_to_country`) reference order attributes `OrderReaderAdapter.read_payload` doesn't
actually carry (no rush/priority or ship-to-country concept exists anywhere in the Order
aggregate) — left as `ponytail:` inline-commented, deliberate limitations (they exercise
the `condition` transform mechanically and pass their own examples, but would always hit
`otherwise` against a genuine order, now also directly asserted by the two tests above)
rather than inventing new Order-aggregate fields, which is out of scope for a seed-data
ticket. One further disclosed, intentional quirk of this demo data: `net_price` is already
post-line-discount (`order_lines.py`'s normalization), and the seeded `calculate` field
multiplies it by a further `0.95` — a second, stacked discount, not a bug, kept because it
exercises the `multiply` option against a realistic non-trivial value.

Status rules had a two-stage bug, both now fixed and proved against the real mapper, not
just traced: (1) all three erp_types' `when` clauses used an invented `native_status` key
that `resolve_canonical_status`'s real `native_fields` dict never has — the real keys are
`status` (NetSuite, from `fetch_status`'s `extract`), `state` (Odoo), and `status_text`
(SAP, no live adapter registered so unverified against a real connection). (2) Fixing only
the key wasn't enough — the *values* were also invented (e.g. camelCase
`"pendingFulfillment"`), and an initial check that fed that same invented value back into
`resolve_canonical_status` and got `CONFIRMED` back was circular, not proof: it never
checked against what a real NetSuite/Odoo connection actually sends.
`domain/status_mapping.py`'s `_map_netsuite`/`_map_odoo` are the real, authoritative
hardcoded mappers (used whenever no live rule exists for that erp_type — once even one
live rule exists, this fallback is disabled entirely, so wrong values don't just no-op,
they silently disable every status transition). Read their real lowercase, spaced literal
values directly and matched the seed to them: NetSuite CONFIRMED on `"pending
fulfillment"`/`"partially fulfilled"`, CLOSED on `"billed"`/`"fully billed"`/`"closed"`,
CANCELLED on `"cancelled"`/`"canceled"`; Odoo CONFIRMED on `state`
`"sale"`/`"done"` (both — `"done"` is **not** CLOSED, a wrong assumption the first pass
made), CLOSED on a **different field entirely**, `invoice_status == "invoiced"` (renamed
that rule to "Order fully invoiced" to match), CANCELLED on `state == "cancel"` (already
correct). `tests/test_seed_demo_type_documents.py`'s
`test_netsuite_and_odoo_status_rules_resolve_real_mapper_values` now asserts all of these
against literal values copied from `_map_netsuite`/`_map_odoo` themselves, not the seed's
own values reflected back — the earlier circular check is gone.

**Live-verified, this session, against the already-running shared dev stack** (memory
profile, `APP_PROFILE` unset — not restarted, since seeding is pure data via existing
mutations, not a code change the running process needed to pick up):
- `fieldMappings(erpType: "sap-s4"|"netsuite"|"odoo")` returns real, non-empty data (4
  fields each) — confirmed by direct authenticated GraphQL query, not by reading the UI.
- **The mapping chat's field resolution, live in the browser**, signed in as `integration1`
  at `/setup/erp-types/sap-s4/mapping` (the one ERP type whose UI fixture ships an open
  draft version, so the chat textbox isn't gated "live and read-only"):
  - A message naming an unseeded field (`gross_price`) correctly came back: *"The source
    field 'gross_price' mentioned in your request is not in the known list of source
    fields (...)"* listing exactly this session's own seed's `rule.from` values, proving the
    known-sources list is read from the real seeded document, not the fixture (whose own
    "Unit price" field is an unrelated `round(NetAmount / RequestedQuantity, 2)` formula,
    visibly different in the same screenshot).
  - A resolvable message produced a real GraphQL `proposeFieldMappingChange` response with
    `fieldId: "sap-unit-price"` — the real seeded field's id — `oldRule` matching exactly
    what this session seeded. This directly re-verifies BE-24's "a message naming a field +
    change -> structured proposal" claim against real data for the first time.
  - Clicking "Add to the draft" and re-querying `fieldMappings` directly confirmed the
    stored document actually changed — the chat-proposed change genuinely persisted, not
    just a plausible-sounding reply. Approved it afterward so the demo settles on a clean
    live version (nothing left pending).
  - Renamed this session's `sap-sold-to`/`sap-po-number`/`sap-order-type` seed field ids
    to `sap-s-sold`/`sap-s-po`/`sap-s-type`, matching `ui/src/data/mapping/fixtures.ts`'s
    own real send-field ids for those exact fields (`SoldToParty`/
    `PurchaseOrderByCustomer`/`SalesOrderType`), so a real id in this namespace exists to
    test scoping against.
- **BE-29's `open_field_id` scoping — re-verified directly against the GraphQL mutation,
  bypassing the UI entirely, with an honest limit on what it proves**: an earlier attempt
  drove this through the browser's chat panel, with a field "open" in the Field Mapping
  page. That attempt is **withdrawn** — `ui/src/data/mapping/api.ts`'s `chat()` prefixes
  the message with `Regarding "<fieldLabel>": ` whenever a field is open
  (`FieldMappingPage.tsx` passes `fieldLabel={selected?.target ?? null}`), so the actual
  request sent in that test was `Regarding "Sold-to party": Set it to a fixed value of
  10` — the field's name **was** present in the message text after all, so that test
  couldn't distinguish real `fieldId`-based scoping from ordinary message-text field
  resolution (already proven by BE-24). Redone instead as a direct `proposeFieldMappingChange`
  GraphQL call (bypassing the UI, so no `fieldLabel` prefix), with a message naming no
  field at all (`"Set it to a fixed value of 10"`), called twice: once with no `fieldId`,
  once with `fieldId: "sap-s-sold"`. Without `fieldId`, the real response was an honest
  clarification request (`"The request does not specify which field to update..."`). With
  `fieldId: "sap-s-sold"` — same message, nothing about the field in the text — the real
  response resolved `fieldId: "sap-s-sold"`, `target: "Sold-to party"`,
  `newRule: {"const": 10}`. This proves the `fieldId` scoping genuinely changes the
  resolution end to end against real seeded data, with the message-text confound removed.
  It still does **not** prove which branch of `chat_proposal.py`'s `parse_response` fired —
  the model's own prompt receives `field_currently_open: <id>` (`build_prompt`), so the
  model may simply echo that id as its own `field_id`, rather than the code's `field is
  None and open_field_id is not None` fallback (line 162) actually substituting it. Both
  produce the identical observable GraphQL response, so this test alone can't distinguish
  them — that specific branch is what `chat_proposal.py`'s own unit tests exercise
  directly.
- **The Request Tester, correctly identified this time**: `runFieldMappingTest` (first
  checked) is the Field Mapping page's own single-field live test, not the Request Tester —
  an earlier draft of this section conflated the two. The real Request Tester is
  `prepareTesterRequest`/`runTesterRequest` (`schema.py`, BE-18 AC2); `prepareTesterRequest`
  is read-only (never sends), so it's the one exercised here. Registered a temporary
  sandbox `ODOO` connection (`registerErpInstance`, deleted again immediately after this
  check — no connection left behind) and called `prepareTesterRequest(connectionId,
  orderId: "sample", operationId: "submit")` against it directly: this surfaced BE-32 in
  concrete, reproduced form rather than only traced in code — see BE-32's own "Live
  reproduction" section for the exact result (the unmodified builtin profile, not this
  session's seeded overrides, since the registered connection's uppercase `"ODOO"` key
  finds no document under this session's lowercase `"odoo"` key).

**Live-verified, this session, in the postgres profile too**: started the project's own
`postgres` compose service (it wasn't running at session start), ran `alembic upgrade
head` — hit a real, pre-existing bug unrelated to this ticket: `0035_client_reference_is_
erp_native`'s revision id is longer than `alembic_version.version_num`'s `VARCHAR(32)`,
so upgrading **any** fresh database through that revision fails with
`StringDataRightTruncation`. Widened the column to `VARCHAR(128)` via raw SQL as a
local-only workaround to get past it (not a committed migration — a real fix belongs in a
migration of its own, filed as a note here since it's a core migrations bug, not an
admin-console-ui ticket). After that, exercised
`TypeDocumentService(PostgresTypeDocumentRepository(...), PostgresInstanceOverrideRepository(...))`
directly (bypassing GraphQL/Keycloak/the full `Container`, which asserts
`AZURE_KEY_VAULT_URI` even for a local check — correct for the real container, not
something to fake for a seed check): `save_draft` → all checks pass → `approve_version` →
`get_merged_fields` returned the real 4-field NetSuite document, round-tripped through the
real `TEXT`-column Postgres storage. **Cleaned up afterward**: restarted the container,
deleted the test row (`DELETE FROM erp_type_documents WHERE erp_type = 'netsuite'` —
confirmed 0 rows remain), then stopped it again. The widened `alembic_version` column
itself was **not** reverted (doing so would just reproduce the truncation failure against
the row alembic itself needs there) — this local `pgdata` volume's schema now differs from
a truly fresh one in that one respect; disclosing this plainly rather than claiming a full
revert.

**Verification**: `.venv/Scripts/python.exe -m pytest src tests -q` → 826 passed, 5 skipped
(up from 820 — the 6 added by `tests/test_seed_demo_type_documents.py`, described below;
this ticket only touched `scripts/seed_demo.py`, that test file, and docs — no other
`src/` behavior changed). `ruff check`/`lint-imports` clean. `ui/`'s `npx tsc --noEmit -p .`
and `npx eslint .` clean; `npx vitest run` clean on a second full run (33 files/161 tests)
after a first run showed 4 failed files/5 failed tests under concurrent session load — not
individually isolated file-by-file, but a second complete run passing clean across the
whole suite is consistent with the same transient resource-contention flakiness this
engagement has seen before, not a regression (no `ui/` files changed this ticket); not
re-run again this round since nothing in `ui/` changed.

`tests/test_seed_demo_type_documents.py` now has six tests, not three. The original three
validate every `TYPE_DOCUMENTS` entry against the real `TypeDocumentContent` pydantic model
(so a typo fails fast, not only at seed time against a live server), assert every saved
example actually passes via the real `run_example` evaluator, and assert all four
transform kinds (`copy`/`calculate`/`condition`/`fixed`) appear at least once per erp_type —
but only against each field's own synthetic example inputs, never against real
profile/order data, so a field pointed at the wrong real key (as several originally were)
would still pass all three. Three more were added this round, precisely to close that gap:
`test_netsuite_submit_body_keeps_idempotency_and_customer_id_untouched` and
`test_odoo_submit_args_keeps_idempotency_and_customer_id_untouched` build the real,
fully-resolved `submit` request body/args through the real
`DocumentBackedProfileRepository` + `config_engine.domain.mapping.build()`, against a
realistic payload where `order_id` and `client_reference` deliberately differ, and assert
on genuinely resolved values (idempotency fields unchanged, customer id unchanged,
`otherwise`-only condition fields actually fall to `otherwise`, Odoo's `warehouse_id`/
`company_id` are real `int`s); `test_netsuite_and_odoo_status_rules_resolve_real_mapper_values`
asserts the seeded status rules resolve correctly against literal values copied from
`status_mapping.py`'s real `_map_netsuite`/`_map_odoo`, not the seed's own values reflected
back. These three are what makes this seed data's correctness a property of the test
suite, not just something checked once by hand during this session and then trusted.

**Item 3 (fixture pages vs. real backend) — recorded, not attempted**: filed as
[BE-31](BE-31-mapping-pages-still-fixture-only.md). Confirmed directly (not guessed) that
`ui/src/data/mapping/api.ts`'s field list/version/draft display and
`ui/src/data/typeDocument/api.ts`'s raw JSON/diff editor are both still 100% fixture-backed
(the chat mutations are the only real-GraphQL exception), and that the `/setup/erp-types`
catalog itself has no backend equivalent at all — genuinely bigger than this ticket's
scope, for three independent reasons spelled out in BE-31, not a quick follow-on fix.

**A second, more serious gap found while live-verifying this ticket — recorded, not
attempted**: filed as [BE-32](BE-32-type-document-erp-type-key-case-mismatch.md). Grepped
the whole `type_document` module for erp_type case normalization — none exists outside the
unrelated builtin-profile loader (`config_engine/infrastructure/builtin_profiles.py`, a
different repository). `DocumentBackedProfileRepository.get()` (BE-17) is called at real
delivery time with the registered connection's **uppercase** `erp_type` (`"ODOO"`/
`"NETSUITE"`, from `registry.py`'s adapter keys) and passes it straight through to
`get_live_fields`/`get_live_error_rules` unchanged — so a document saved under the UI's
**lowercase** key (the only key the real console/chat ever uses) is never found at
delivery time, silently falling back to the untouched static builtin profile. This means
BE-17's live wiring, while correctly built, has never actually been exercised end-to-end
with a document reachable from a real registered connection — a gap neither BE-17 nor
BE-30 individually could have caught, since each only ever exercised one side of the key
mismatch. Reproduced live, not just traced (see BE-32's own "Live reproduction" section and
the Request Tester check above). Not fixed here: deciding the canonical casing/
reconciliation point is a BE-17/registry-level design decision, out of scope for a
seed-data ticket.

**Uncommitted, this session's own work, left for the coordinator's review**:
`scripts/seed_demo.py`, `tests/test_seed_demo_type_documents.py` (new), this file,
`BE-31-mapping-pages-still-fixture-only.md` (new),
`BE-32-type-document-erp-type-key-case-mismatch.md` (new), `README.md`. The already-running
shared dev backend (memory profile, port 8000) now holds live `sap-s4`/`netsuite`/`odoo`
TypeDocuments as a side effect of live verification — not reverted, since it's pure
additive demo data (no existing erp_instance/order/reseller data touched) and is exactly
the seed data this ticket exists to add. The postgres-profile container was stopped again
after its test row was deleted (see above for the one schema difference left behind).
