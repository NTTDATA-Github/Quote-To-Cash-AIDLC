---
id: BE-24
title: Field Mapping / Overview assistant boxes answer every request with the same generic clarification
category: Backend
severity: High
source: live test (2026-12-24) of the chat in /setup/erp-types/sap-s4 and /setup/erp-types/sap-s4/mapping, during the conversation that asked how smooth and on-point the assistant boxes actually are
---

# Field Mapping / Overview assistant boxes answer every request with the same generic clarification

**Related**: [BE-02](BE-02-assistant-real-nlu.md) and [BE-13](BE-13-mapping-chat-real-extraction.md)
both closed claiming real extraction for these boxes, verified by their own test suites.
This ticket is a live-testing finding that contradicts that in practice, in this
environment — it may be an environment/credentials gap rather than a code regression;
investigate before assuming either.

## Problem

Signed in live and sent three different requests to the two assistant boxes BE-02/BE-13
closed:

1. Field Mapping's "Ask about this mapping" (scoped to `Unit price`): "Use the gross
   amount before tax instead of net amount" → `I can't tell which field you mean — could
   you name it?` (reasonable — `GrossAmount` genuinely isn't one of this SAP type's 46
   known fields, confirmed via the field search box).
2. Same box, follow-up: "The source field is GrossAmount" → **the identical clarification
   again**, even though I'd just named a field — expected, since it still isn't a real
   field, but the identical canned wording gives no indication the second message was
   even read.
3. Same box, a clean, unambiguous, non-field-name request: "Round to 0 decimals instead
   of 2" — a real parameter already visible on the same screen (`round to 2 decimals`),
   with the box already scoped to this one field (`Talking about: Unit price`) → **the
   identical clarification again**: `I can't tell which field you mean — could you name
   it?`
4. The Overview box (`Change the SAP S/4HANA setup`), typing **the box's own placeholder
   example verbatim** — "Use a fixed value of EU for the sales region" → **the identical
   clarification again**.

Checked the network response directly (not a client-side error or fallback): the real
GraphQL mutation `proposeFieldMappingChange` itself returns
`{"change": null, "clarification": "I can't tell which field you mean — could you name
it?"}` for all of these — so this is the backend's real extraction logic producing this
answer, not a UI bug swallowing a different response.

## Why it matters

Case 3 and case 4 above should not plausibly fail this way — one is an unambiguous
non-field-name parameter change on a field the box is already scoped to, the other is the
box's own suggested example copied verbatim. If an operator's exact literal example
prompt — the one thing the product itself tells them to try — doesn't work, the feature
reads as broken rather than "needs a more specific prompt." This may be an environment gap
(this sandbox may be missing the LLM credentials this box's extraction needs — BE-14's own
report documented exactly this gap for PO extraction, "this sandbox has no
ANTHROPIC_API_KEY/FOUNDRY_*/AWS_BEARER_TOKEN_BEDROCK set") rather than a logic bug; if so,
the fix may be "wire real credentials into this environment," not a code change — but
confirm which, since BE-02/BE-13 both claimed to verify this live and closed, so something
has either regressed or their live verification didn't cover this environment/prompt
shape.

## Recommended fix

- First, confirm whether this environment currently has working LLM credentials for the
  path `proposeFieldMappingChange` actually calls — if not, this ticket's real fix may
  just be closing BE-14's already-known credentials gap once, for every LLM-backed feature
  in this environment, not re-diagnosing it per ticket.
- If credentials are present and the failure reproduces anyway, this is a real extraction
  regression or an under-tested prompt shape — trace `proposeFieldMappingChange`'s
  resolver and the extraction prompt itself against cases 3 and 4 above specifically (a
  parameter-only change with no field name; the box's own placeholder text) and compare
  against whatever prompts BE-02/BE-13's own test suites actually exercised — they may not
  have covered either shape.
- Whichever it is, the clarification response is identical, word-for-word, across clearly
  different situations (case 1's "that field doesn't exist" vs. case 3's "that's not a
  field-name request at all") — even once the underlying issue is fixed, consider whether
  the clarification text should vary by situation, so a user can tell "I need to be more
  specific" apart from "something is misconfigured."

## Acceptance criteria

- [ ] Determined and documented whether this was a missing-credentials gap in this
      environment or a real extraction bug — not left ambiguous.
- [ ] The box's own placeholder example (`"Use a fixed value of EU for the sales
      region"`) produces a real proposed change, not a clarification request.
- [ ] A parameter-only change request with no field name (e.g. `"Round to 0 decimals
      instead of 2"`) on a field the box is already scoped to produces a real proposed
      change, not a clarification request.
- [ ] A request naming a field that genuinely isn't in the schema (case 1) still correctly
      asks for clarification — this ticket should not weaken that caution.
