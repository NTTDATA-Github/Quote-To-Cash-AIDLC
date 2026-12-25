---
id: BE-26
title: A connection's field-mapping override draft clobbers its live override on save
category: backend
severity: High
source: BE-17's own "Known gaps left for later" section, flagged there but never given its own ticket — surfaced again during the production-readiness pass (2026-12-25)
status: Closed (commit 9a7fb4a)
---

# Saving an override draft overwrites the live override outright

**Related**: [BE-08](BE-08-field-mapping-configuration-model.md) built the document
model; [BE-17](BE-17-mapping-document-not-wired-to-delivery.md) wired it to live delivery
and explicitly flagged this as a real, separate gap it didn't fix.

## Problem

`InstanceOverrideRepository.save` is a single-row upsert keyed by `erp_instance_id` — there
is no draft/live split at the connection-override level the way type-level documents have
(those have a real draft → approve → live lifecycle). The moment someone starts editing a
connection's override, saving that draft **overwrites the previously-approved live
override in place**. Real delivery only reads an override when `status == "live"`
(confirmed safe — it never serves the unapproved draft), but since the draft write
replaced the only row that held the live version, the connection silently reverts to the
type-level mapping (no override at all) until the new draft is itself approved.

## Why it matters

This is a real data-loss-shaped bug, not just a UX rough edge: a subsidiary's live,
working, approved customization can disappear the instant an operator opens it to tweak
one field, with no warning, for however long it takes someone to notice and approve the
new draft. In a demo, this would show up as "I edited field X, and now field Y's override
(which I didn't touch) stopped applying."

## Recommended fix

- Give instance-level overrides the same draft/live split type-level documents already
  have: either two rows per connection (draft + live) or a status column plus a separate
  "live snapshot" column, mirroring whatever shape `TypeDocumentService` already uses for
  type-level drafts — reuse that shape, don't invent a second one.
- `get_live_fields`/`get_live_status_rules` already correctly check `status == "live"` —
  once storage supports both existing side by side, no change should be needed there.

## Acceptance criteria

- [ ] Starting to edit a connection's override, then saving that draft, does not change
      what real delivery uses until the draft is explicitly approved.
- [ ] The previously-approved live override keeps applying, unaffected, for the whole
      time a new draft is being edited.
- [ ] Discarding an in-progress draft leaves the live override exactly as it was.

## Resolution (2026-12-24)

Gave `InstanceOverride` the exact same append-only, versioned draft/live/retired shape
`TypeDocumentVersion` already had, mirrored one-for-one rather than inventing a second
shape:

- **Domain** (`type_document/domain/models.py`): `InstanceOverride` gained a `version: int`
  and its `status` widened from `Literal["draft", "live"]` to the shared `DocStatus`
  (`draft | live | retired`). A row is now identified by `(erp_instance_id, version)`,
  never `erp_instance_id` alone.
- **Ports/repositories** (`application/ports.py`, `infrastructure/{memory,postgres}.py`):
  `InstanceOverrideRepository` dropped `get`/`save` for the same seven-method shape
  `TypeDocumentRepository` already exposed — `get_live`/`get_draft`/`get_version`/
  `list_versions`/`max_version`/`add`/`mark_live` (the last retiring any previously-live
  version and promoting the target atomically, same as `TypeDocumentRepository.mark_live`).
  `list_for_type` stayed, now returning every version across every instance of that type.
- **Migration** `0035_erp_override_versions`: `ALTER TABLE erp_instance_overrides` adds
  `version`, backfills existing rows to `version = 1` (no status change — anything already
  live stays live with no downtime), swaps the single-column PK for `(erp_instance_id,
  version)`, and adds a partial unique index (`... WHERE status = 'live'`) — the same rule
  `erp_type_documents_one_live` already enforces. Ran upgrade and downgrade against a real
  local Postgres 16 in this session (not just reviewed): schema came out exactly as
  intended both ways, and `tests/integration/test_type_document_postgres.py` round-trips
  both repositories against it, including the exact bug scenario (approve v1 live, add v2
  draft, confirm `get_live` still returns v1 unaffected, then approve v2 and confirm v1 is
  `retired` not deleted) — self-skips like the existing Postgres integration tests when no
  database is reachable.
- **Service** (`application/service.py`): `save_instance_override_draft` and
  `apply_instance_field_override` now always `add` a fresh version (`max_version + 1`),
  never `save` over an existing row. `approve_instance_override` takes an explicit
  `version` (mirrors `approve_version` for type documents) and calls `mark_live`.
  `get_merged_fields`/`get_merged_status_rules`/`_merge`/`get_instance_override` read
  through a new `_effective_override` helper (`get_draft() or get_live()`) — the same
  draft-or-live precedence `_effective_for_edit` already used for type documents, so the
  editor/preview/"own changes" projection keep showing the in-progress draft. The
  `connections` check's per-instance lookup got the same treatment
  (`_effective_overrides_for_type`), grouping every instance's versions and picking its
  own draft-or-live row.
  **`_live_override`/`get_live_fields`/`get_live_status_rules` needed no logic change** —
  they already called through `get_live`-equivalent semantics; now that `get_live` only
  ever returns the one row actually marked live, the previously-approved version simply
  keeps being that row, completely unaffected by a new draft landing on its own row.
- **GraphQL** (`src/api/graphql/operator/schema.py`): `saveConnectionOverrideDraft` and
  `applyConnectionFieldOverride` both now open a PENDING `connection_override` approval
  request for the version they just wrote (see BE-21's resolution below for why that
  replaced the old direct `approveConnectionOverride` mutation).

All three acceptance criteria are met and covered by tests: BE-26's own bug reproduced and
fixed at the service layer
(`test_editing_a_new_draft_does_not_clobber_the_live_override`,
`test_discarding_an_in_progress_draft_leaves_the_live_override_exactly_as_it_was` in
`type_document/tests/test_live_delivery.py`) and against real Postgres
(`test_saving_a_new_draft_does_not_clobber_the_live_version_in_postgres`).

**Frontend**: deliberately left unchanged. No UI component calls
`saveConnectionOverrideDraft` or (the now-removed) `approveConnectionOverride` directly —
the only real-backend write path through the Connections UI is
`OwnChanges.tsx`'s chat-accept flow (`applyConnectionFieldOverride`), and its existing
warning copy ("saving edits a new draft only; it won't reach real orders until that draft
is approved again") was already describing this fix's intended behavior, not the bug — it
was simply false before this change and is true now, with no code change needed on that
side.
