---
id: FE-01
title: Field Mapping has no way to choose a source field
category: Frontend
severity: High
source: UX Audit §4
status: Closed (commit 42f7e94)
---

# Field Mapping has no way to choose a source field

**Page/component**: Setup → ERP types → Field mapping, "Made from" — `ui/src/features/setup/erp-types/mapping/FieldDetail.tsx:71-85`

## Problem
Selecting an unmapped field (e.g. "Tracking number") and choosing a method like "Copy" changes the method label, but "Made from" still reads "No SAP field chosen yet" — no control anywhere (dropdown, search, clickable chip) lets the user actually pick which SAP field to map from. `field.sources` renders only as a read-only `<ul>`; there is no picker, select, or source-choosing control anywhere in the mapping feature folder.

## Why it matters
"Map this ERP field to our field" is the core verb of this screen. For any field that doesn't already come with a source from the fixture data, it currently cannot be done at all through this part of the UI.

## Recommended fix
Add a real source picker — a searchable list of the SAP fields available to map from — shown when "Copy," "Look up," or "Translate" is selected with no source chosen yet. The field sources list already exists in the data layer (`field.sources`); this is a UI-only addition against existing data, no new endpoint needed.

## Acceptance criteria
- [ ] Selecting "Copy," "Look up," or "Translate" with no source chosen shows a searchable field picker
- [ ] Picking a field updates "Made from" and the sample-result preview
- [ ] Saving persists the chosen source to the draft (existing save path)

## Resolution (2026-12-24)
Built a real source picker, no backend change needed (the mapping document's own fields were
already real data via BE-08/BE-13/BE-17 — the gap was purely in this UI-only editor flow,
explained below):

- New `SourcePicker.tsx`: a search box plus a filtered, clickable button list, following the
  same plain-button-group pattern `FieldDetail.tsx` already uses for the "How" recipe
  buttons (no custom ARIA listbox machinery needed).
- `mappingWording.ts` gained `availableSources(fields, direction)` — the pool a picker
  offers: every distinct source field name used *anywhere* in that direction's mapping set,
  deduped, each keeping the sample value first seen for it. A field being mapped for the
  first time (like "Tracking number") has no sources of its own, so the pool has to be built
  from the rest of the document, not the field itself — this is "the field.sources list" the
  ticket pointed to, read across the whole set rather than one row.
- `FieldDetail.tsx`: the picker opens automatically when Copy/Look up/Translate is chosen
  with nothing picked yet, and offers "Change" on an already-chosen source instead of
  forcing a one-shot pick. Picking a field updates "Made from" immediately and the
  sample-result preview (shown as the picked field's own sample — exact for Copy, an
  honest approximation for Look up/Translate until the real engine runs it after saving).
  Transforms that don't map from a single field (Calculate, Rules, Fixed, …) are untouched —
  scoped exactly to the three recipes named in the ticket.
- "Saving persists the chosen source to the draft" needed one real gap closed, found while
  implementing rather than guessed at upfront: `FieldMappingChange` (in
  `data/mapping/api.ts`) only ever carried `{fieldId, transform, missing}` — the manual
  field-editor's save path (distinct from the chat-based one, which is already wired to the
  real BE-13 GraphQL mutation) never had a way to carry a source at all, chosen or not. That
  save path is itself still a frontend-only fixture store today (see this file's header
  comment — only `chat`/`applyChatChange` call the real API; `saveFieldMapping` doesn't yet,
  independent of this ticket), so adding a `source?: string | null` field to
  `FieldMappingChange` and applying it in `applyChange` is a same-layer, UI-side fixture
  change, not a new backend endpoint or a Python change.
- **Flagging, as instructed**: once `saveFieldMapping` is wired to a real backend mutation
  (tracked separately, e.g. FE-19), that mutation's input will need the equivalent of this
  `source` field, or picking a source in this UI won't actually persist past the fixture
  layer. No Python/backend files were touched for this ticket.

Added `src/features/setup/erp-types/mapping/FieldDetail.test.tsx` (5 tests): no picker before
a method is chosen; the picker appears and search narrows it for Copy and for Look
up/Translate, and a chosen source updates both "Made from" and the live preview (checked as
two separate elements, not a flaky single match — the chip and the preview legitimately show
the same value); "Change"/"Cancel" round-trips a pick; "Discard changes" reverts an
in-progress pick; and saving actually persists the source through `saveFieldMapping`.

Verified: `npm run check` passes (typecheck, eslint --max-warnings 0, stylelint, prettier --check, vitest run), 107/107 tests.
