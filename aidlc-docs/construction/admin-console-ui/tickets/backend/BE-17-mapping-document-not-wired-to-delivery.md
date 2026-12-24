---
id: BE-17
title: Field-mapping and status-rule documents (BE-08) don't drive live delivery yet
category: backend
severity: High
source: BE-08 session's own closing report — flagged, not attempted
status: Closed (commit a5892ba) — see "Resolution order (as built)" below
---

# Field-mapping and status-rule documents don't drive live delivery yet

**Related**: [BE-08](BE-08-field-mapping-configuration-model.md) — this is the direct
follow-on BE-08's own closing report flagged as a real, separate gap, not attempted in
that session.

## Problem

BE-08 built real, Postgres-persisted, versioned `erp_type_documents` (Field Mapping +
Status Rules + error settings), exposed through `typeDocument`/`fieldMappings`/
`statusRuleSet`/`runFieldMappingTest`/`runStatusTrial` and their save/approve mutations.
`condition` transforms and the `leave_empty|hold|use_connection_setting` missing-value
policy are real, working code in `config_engine/domain/mapping.py`.

But nothing in the actual delivery or status-reconciliation path reads any of it.
Request-building still reads the static `config_engine/infrastructure/builtin_profiles/
{netsuite,odoo,sap}.json` files, exactly as it did before BE-08. Status reconciliation
runs through the separate `STATUS_MAPPERS` dict in `status_mapping.py`
(`_map_odoo`/`_map_netsuite`), which has no connection to `Profile.status_rules`/
`status.evaluate()` at all — that evaluator exists and is tested, but has no live call
site anywhere.

So an operator can author a Field Mapping or Status Rules document, run it through
`runFieldMappingTest`/`runStatusTrial`, approve it — and nothing about a real order's
delivery or status tracking changes. The UI and the backing document model are both real;
the thing that was supposed to be configured by them isn't configured by them yet.

## Why it matters

This is the gap between "the mapping chat / field-mapping screen looks functional" and
"editing a mapping changes what actually happens to an order." Until this is closed, every
Field Mapping / Status Rules screen BE-01/BE-03/BE-08 are building toward is a simulator,
not a control — a materially different (and weaker) product claim than it currently
appears to make.

## Recommended fix

- Decide the resolution path per connection: does an approved `erp_type_document` version
  become the live `Profile` for that ERP type, replacing the matching static
  `builtin_profiles/*.json`? Or does it layer on top (document overrides, static profile
  fills gaps)? BE-08's own finding that document-vs-codegen is "disjoint" doesn't settle
  this — that was about `submitMapping`'s codegen path, not the builtin JSON profiles.
- Wire `ConfigEngineAdapter`'s profile lookup to resolve the live, approved document first,
  falling back to (or validating against) the static JSON only where no document exists
  yet — don't require every ERP type to have a document before this ships.
- Wire status reconciliation to call `status.evaluate()` against the approved Status Rules
  document, replacing or reconciling with `STATUS_MAPPERS`'s hardcoded `_map_odoo`/
  `_map_netsuite` functions — decide whether `STATUS_MAPPERS` becomes the seed/default
  document content or is deleted once every live ERP type has a real document.
- Prove it the same way the config-engine migration itself was proven: differential
  testing (old static-profile behavior vs. new document-driven behavior, same inputs) plus
  one end-to-end test through the real `DeliveryHandler` + a mock ERP server, not unit
  tests on the evaluator alone.

## Acceptance criteria

- [x] Approving a Field Mapping document change for a connection changes what
      `ConfigEngineAdapter.submit()` actually sends for that connection — verified by a
      real request sent to a mock server, not just `runFieldMappingTest`'s preview.
- [x] Approving a Status Rules document change for a connection changes what canonical
      status a given native ERP response maps to — verified against the real
      `ReconcileSweeper` path, not just `runStatusTrial`.
- [x] The resolution order (document vs. static builtin profile, per connection) is
      documented, not implicit. (See "Resolution order (as built)" below.)
- [x] Existing differential/end-to-end tests from the adapter-retirement work still pass
      once a document is live for a connection, proving no regression for connections with
      no document yet.

## Resolution order (as built)

**Field mappings.** `ConfigEngineAdapter.submit()` resolves its `Profile` through
`type_document.infrastructure.document_backed_profiles.DocumentBackedProfileRepository`
(wrapping the static `BuiltinProfileRepository`), keyed by `erp_type` and the connection's
`ErpTarget.erp_instance_id`. For each live, `direction: "send"` `FieldMapping` row from
`TypeDocumentService.get_live_fields(erp_type, connection_id)`, its `rule` patches one
position in the static profile's first step of the matching operation — `technical_name`
names the position as `"<operation>.body.<path>"` (REST/OData, e.g. NetSuite) or
`"<operation>.args.<path>"` (JSON_RPC, e.g. Odoo), `<path>` dotted through dict keys and
0-based list indices. **No live document for an `erp_type` (or one with no `send` fields) —
the overlay is a no-op; the static profile is returned byte-for-byte unchanged.** A
connection's own live `InstanceOverride` is applied on top of the type-level document
first (existing `field_overrides` semantics); a field it removes becomes an explicit
`{"unset": true}` rule rather than silently falling back to the pre-document static value.
A document never regenerates a profile's steps, auth, line resolutions or extracts — only
the declared positions are patched, so the static profile still supplies everything a
document doesn't describe.

**Status rules.** `TypeDocumentService.resolve_canonical_status(erp_type, connection_id,
native_fields)` is the live resolver, injected into both `ReconcileSweeper` and
`InboundWebhookService` as the same bound method (so a webhook and a reconcile sweep can
never disagree). **Decision: the hardcoded `status_mapping.STATUS_MAPPERS` registry is a
permanent fallback, not a seed.** If the live, connection-merged Status Rules document
(`get_live_status_rules`) has at least one rule, `config_engine.domain.status.evaluate()`
runs against it and is authoritative, with no fall-through to `STATUS_MAPPERS` — this
matches `runStatusTrial`'s own semantics, `NO_CHANGE` included. If it has none — nothing
has been authored for that `erp_type` yet — `STATUS_MAPPERS` runs exactly as it always has.
This means a Field-Mapping-only document (no status rules of its own) leaves status
resolution untouched, by design.

**Draft safety (both halves).** Real delivery reads only `get_live_fields`/
`get_live_status_rules`, never the draft-aware `get_merged_fields`/`get_merged_status_rules`
the editor and `runFieldMappingTest`/`runStatusTrial` use. A pending type-level draft, and a
connection override whose own `status != "live"`, are both invisible to delivery.

## Known gaps left for later (flagged, not built here)

- **Instance-override drafts clobber the live override.** `InstanceOverrideRepository.save`
  is a single-row upsert keyed by `erp_instance_id` — there is no draft/live split at that
  level the way type-level documents have. Saving a new override draft overwrites the
  previously-approved live override outright, so that connection silently reverts to the
  type-level mapping until the new draft is itself approved. This implementation is safe
  (it never serves the unapproved draft to delivery — `get_live_fields`/
  `get_live_status_rules` check `override.status == "live"` and treat anything else as "no
  override"), but the UX gap (a connection's live customization disappears the moment
  someone starts editing it) needs a schema change (separate draft/live columns or rows) to
  fix properly.
- **Error settings are not wired.** `TypeDocumentService.get_error_settings` has no live
  delivery-side caller — BE-08 already scoped error rules as type-level only, and BE-17's
  acceptance criteria only cover field mapping and status rules. If error-settings wiring is
  wanted, it's a new, separate gap.
- **`read`-direction fields are not wired.** Only `direction: "send"` rows reach
  `DocumentBackedProfileRepository`; a `read` row (mapping an ERP response field back to a
  canonical one) has no live call site either. Also out of scope for this ticket.
