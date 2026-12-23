---
id: BE-13
title: Field Mapping's chat panel has no understanding at all — it echoes, it doesn't extract
category: backend
severity: High
source: conversation follow-up on BE-08 (MappingChatPanel.tsx / ui/src/data/mapping/api.ts)
---

# Field Mapping's chat panel has no understanding at all

**Related**: [BE-02](BE-02-assistant-real-nlu.md) — the connection-level assistant's
keyword matcher, which at least attempts extraction; this panel does less than that.
[BE-08](BE-08-field-mapping-configuration-model.md) — the data model this chat panel
would actually need to write into; this ticket is pointless without it.
[FE-14](../frontend/FE-14-assistant-boxes-standardize.md) — standardizes this panel's
*interaction pattern* (inline review vs. JSON redirect) but does not touch what happens
when a message is actually sent; that's this ticket.

## Problem

`MappingChatPanel.tsx`'s "Ask about this mapping" box invites a user to "describe a change
in your own words, e.g. 'Use the price before discount instead.'" Its backend,
`mappingApi.chat()` (`ui/src/data/mapping/api.ts`), is not a mock extraction step like
BE-02's keyword matcher — it is no extraction at all:

```ts
chat: async ({ message, fieldLabel }) =>
  respond({
    role: "assistant",
    text: `Drafted from: "${fieldLabel ? `${fieldLabel}: ${message}` : message}". Review the change on the JSON (advanced) tab before it goes into the draft.`,
  }),
```

It echoes the user's own sentence back inside a fixed template and never calls
`saveFieldMapping` or touches any `FieldMapping`/`Transform`. Nothing drafted is ever
applied. It then directs the user to "the JSON (advanced) tab," which is itself an
unbuilt stub (FE-03) — so today, sending a message to this panel does nothing, and its own
follow-up instruction leads nowhere.

## Why it matters

This is the one feature on the Field Mapping page marketed as "AI-assisted" — a reasonable
user will try it before learning to use the manual field-by-field editor, find it does
nothing, and conclude the whole page is unreliable. It's also the most severe case of a
pattern across all three "assistant" boxes (see BE-02, FE-14): the UI promises natural-
language editing everywhere and currently delivers it nowhere.

## Recommended fix

- Build real extraction: given a mapping field's current `Transform`, the ERP type's
  available source fields, and a user's message, produce a structured, *proposed*
  `FieldMappingChange` (not a free-text reply) — reusing the LLM infrastructure the
  mapping-job proposer already uses (`src/shared/llm`, see BE-08's background) rather than
  building a second LLM integration pattern.
- Do not auto-apply the result. Match the connection-level assistant box's already-good
  pattern (FE-14): show the proposed change inline (which field, old transform, new
  transform, confidence/why), with explicit "Add as a change" / "Discard" actions — never
  write to the draft on send.
- When the model can't confidently produce a structured change (ambiguous field reference,
  a transform kind BE-08 hasn't implemented yet, a source field that doesn't exist), say so
  plainly and ask a clarifying question — don't fall back to echoing the user's message as
  if something happened.
- This depends on BE-08 existing first: there is no real `FieldMapping`/`Transform` to
  propose a change to until that ticket's data model is behind the schema.

## Acceptance criteria

- [ ] A reasonably-phrased message naming a field and a desired change ("use the price
      before discount for unit_price") produces a structured, reviewable proposed change,
      not free text.
- [ ] The proposed change is never applied automatically; an explicit accept/discard step
      is required, same pattern as the connection-level assistant box.
- [ ] A message the model can't resolve (ambiguous field, unsupported transform kind, bad
      source field) gets an honest "couldn't tell" response, not a fabricated draft.
- [ ] The panel no longer tells the user to go check a JSON tab for a change that was
      never made.
