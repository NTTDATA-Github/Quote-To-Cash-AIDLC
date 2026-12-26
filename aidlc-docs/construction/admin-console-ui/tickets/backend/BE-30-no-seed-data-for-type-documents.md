---
id: BE-30
title: No ERP type document (Field Mapping/Status Rules/Error Handling) has ever been seeded with real data, in any profile
category: backend
severity: Critical
source: discovered while independently re-verifying BE-29's live claim (2026-12-25) — querying the real fieldMappings/typeDocument GraphQL fields directly returned an empty list for every erp_type tried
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

- [ ] At least one ERP type has a real, seeded `TypeDocument` (live version with fields
      covering `copy`/`calculate`/`fixed` transforms at minimum) in both the memory and
      postgres profiles.
- [ ] `fieldMappings(erpType: "<that type>")` returns real data, not `[]`, confirmed by
      direct query, not just by reading the UI.
- [ ] BE-24/BE-29's live-chat claims are re-verified against this real, seeded data —
      a message naming a real seeded field produces a change whose `fieldId` genuinely
      resolves via `fields_by_id`, not just a plausible-sounding reply.
- [ ] Recorded, explicitly: whether the Field Mapping/Overview/Status rules/Errors pages'
      own field list and version/draft state should move off `mappingFixtures` onto the
      real backend, or whether that's deliberately staying fixture-only for now (and why).
