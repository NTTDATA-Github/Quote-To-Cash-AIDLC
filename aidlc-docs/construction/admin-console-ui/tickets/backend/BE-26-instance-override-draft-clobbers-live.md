---
id: BE-26
title: A connection's field-mapping override draft clobbers its live override on save
category: backend
severity: High
source: BE-17's own "Known gaps left for later" section, flagged there but never given its own ticket — surfaced again during the production-readiness pass (2026-12-25)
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
