---
id: BE-17
title: Field-mapping and status-rule documents (BE-08) don't drive live delivery yet
category: backend
severity: High
source: BE-08 session's own closing report — flagged, not attempted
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

- [ ] Approving a Field Mapping document change for a connection changes what
      `ConfigEngineAdapter.submit()` actually sends for that connection — verified by a
      real request sent to a mock server, not just `runFieldMappingTest`'s preview.
- [ ] Approving a Status Rules document change for a connection changes what canonical
      status a given native ERP response maps to — verified against the real
      `ReconcileSweeper` path, not just `runStatusTrial`.
- [ ] The resolution order (document vs. static builtin profile, per connection) is
      documented, not implicit.
- [ ] Existing differential/end-to-end tests from the adapter-retirement work still pass
      once a document is live for a connection, proving no regression for connections with
      no document yet.
