---
id: BE-29
title: Mapping chat never sends field_id/connection_id — relies entirely on a text prefix and the model's own memory
category: backend
severity: Medium
source: BE-24's final live verification (2026-12-25) — split out as its own ticket rather than left as an unchecked box on a closed ticket
---

# Mapping chat relies on a text prefix instead of real scoping

**Related**: [BE-24](BE-24-mapping-assistant-falls-back-to-clarification.md) — found while
live-verifying the real (non-stub) proposer now that it's reachable.

## Problem

`proposeFieldMappingChange`'s resolver accepts `field_id`, threaded through as
`open_field_id` to the proposer (`chat_proposer.py`'s `propose(..., open_field_id)`) —
real scoping support exists. But `ui/src/data/mapping/api.ts`'s `chat()` never sends it:

```ts
const data = await request<{ proposeFieldMappingChange: ChatProposalReply }>(
  PROPOSE_FIELD_MAPPING_CHANGE_MUTATION,
  {
    erpType: typeId,
    message: fieldLabel ? `Regarding "${fieldLabel}": ${message}` : message,
    history: history.map((m) => ({ role: m.role, text: m.text })),
  },
);
```

The panel is scoped to a field in the UI ("Talking about: Unit price"), but the backend
only ever learns this from a `Regarding "Unit price": ` text prefix baked into the
message string, and from the model's own inference across the conversation's `history` —
never from a real, structured parameter.

## Why it matters

Live-verified directly (see BE-24's closed section, turn 5): across a 5-turn
conversation scoped to one field the whole time, the real model correctly referenced that
field by name for 4 turns, then on the 5th turn returned a `field_id` that didn't match
it at all, producing an honest-but-wrong "I can't tell which field you mean" response —
on a field the UI had never stopped showing as the active scope. Relying on an LLM to
re-infer scope every turn from a text convention, when a real identifier is already known
and already accepted by the resolver, is a reliability gap with no reason to exist.

## Recommended fix

- Pass the currently-open field's real id as `fieldId` (GraphQL variable) on every chat
  turn, not just a text-prefixed message — the resolver and domain proposer already
  accept and use it (`open_field_id`).
- Decide whether the `Regarding "<fieldLabel>": ` text-prefix convention stays (redundant
  but harmless context for the model) or is dropped now that real scoping exists.

## Acceptance criteria

- [ ] Every chat turn sent while a field is open passes that field's real id to
      `proposeFieldMappingChange`, not just a text-prefixed message.
- [ ] A multi-turn conversation scoped to one field keeps resolving to that field
      correctly across turns, not dependent on the model re-inferring it each time.
