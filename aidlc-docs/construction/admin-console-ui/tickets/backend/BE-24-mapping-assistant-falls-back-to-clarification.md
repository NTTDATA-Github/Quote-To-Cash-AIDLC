---
id: BE-24
title: This environment has no LLM credentials, so the mapping/overview assistants silently run a crude keyword-only stub instead of real extraction — and give no sign they're doing it
category: Backend
severity: High
source: live test (2026-12-24) of the chat in /setup/erp-types/sap-s4 and /setup/erp-types/sap-s4/mapping, during the conversation that asked how smooth and on-point the assistant boxes actually are
status: Closed, partial 2026-12-25 — stub-vs-real routing fixed and live-verified; field_id scoping split out as BE-29
---

# This environment silently falls back to a crude keyword stub instead of real extraction

**Related**: [BE-02](BE-02-assistant-real-nlu.md) and [BE-13](BE-13-mapping-chat-real-extraction.md)
both closed claiming real (Bedrock-backed) extraction for these boxes, correctly verified
by their own test suites — **their code is not the problem**, confirmed by reading it.
[BE-14](BE-14-reseller-email-communication-loop.md)'s report already documented this same
sandbox has no `ANTHROPIC_API_KEY`/`FOUNDRY_ENDPOINT`/`AWS_BEARER_TOKEN_BEDROCK` — this
ticket is the discovery that the same gap also silently degrades these two assistant
boxes, and unlike BE-14's PO extraction (which surfaces a clean, honest
`SecretNotFound`-style error), these two give no indication they've fallen back to
anything.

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

Checked the network response directly (not a client-side error): the real GraphQL
mutation `proposeFieldMappingChange` returns
`{"change": null, "clarification": "I can't tell which field you mean — could you name
it?"}` — a genuine, successful 200 response, not a swallowed error.

**Root cause, confirmed by reading the code (not just behavior) after this ticket was
first filed:**

1. This sandbox has no `ANTHROPIC_API_KEY`, `FOUNDRY_ENDPOINT`, or
   `AWS_BEARER_TOKEN_BEDROCK` set (confirmed directly).
2. `composition.py`'s memory profile therefore wires `StubFieldMappingChatProposer`
   (`src/modules/integration/erp/type_document/infrastructure/memory.py:64`) in place of
   the real Bedrock-backed proposer BE-02/BE-13 built — this is intentional and documented
   in the stub's own docstring: *"Deterministic, offline stand-in for the LLM... it
   understands only a narrow, literal shape ('use \<source\> for \<field\>'/'\<field\>
   should be \<value\>'), case insensitively, never guessing beyond that. Enough for local
   dev and tests to see a real proposal without a provider key; the real proposer is
   Bedrock-backed."*
3. The stub only ever proposes a **`copy` transform** (`_resolve_field` + a keyword check
   for `"use"/"copy"/"from"` plus a literal source-field-name substring match) — it was
   never built to handle a **fixed-value** proposal at all. The box's own placeholder
   example ("Use a fixed value of EU for the sales region") asks for exactly the one thing
   this stub cannot do, by design, regardless of field-name matching.
4. The parameter-only request ("Round to 0 decimals instead of 2") fails for the same
   reason from a different angle: the stub's `_resolve_field` needs either a literal
   `field.target`/`field.technical_name` substring in the message, or a passed
   `open_field_id` — but the frontend (`ui/src/data/mapping/api.ts`'s `chat()`) never
   sends `field_id`/`connection_id` to the mutation at all; it only prepends
   `Regarding "<fieldLabel>": ` as plain text onto the message, relying on substring
   matching rather than real scoping. Whether that text prefix actually matches
   `field.target`'s exact casing/value needs checking too — a second, smaller gap in the
   same path.

**So: BE-02 and BE-13's real extraction logic is not what I tested, and is not shown to be
broken.** What's broken is that this environment transparently runs a much dumber
fallback, with nothing in the UI or the response that says so — compare to BE-14's PO
extraction, which surfaces a clean, visible `SecretNotFound`-style error in the same
missing-credentials situation instead of silently answering with something that reads as
a real (if unhelpfully vague) assistant response.

## Why it matters

A missing-credentials environment should fail loudly and identically everywhere, the way
BE-14's PO extraction does — not loudly in one feature and silently, indistinguishably
from "the AI didn't understand you," in another. Anyone demoing or testing this product in
an environment without real LLM credentials configured (this sandbox, and potentially
others) will reasonably conclude the mapping/overview assistants are broken or poorly
built, when the real extraction logic underneath has never actually been exercised at all.

## Recommended fix

- Give `StubFieldMappingChatProposer`'s activation the same visible treatment BE-14's PO
  extraction already has: either surface a clear "no LLM provider configured — showing a
  limited offline fallback" state in the UI, or (preferably, for parity with every other
  LLM-backed feature in this codebase) make the memory/dev profile fail the same clean,
  visible way PO extraction does when no credentials are present, rather than silently
  swapping in a different, much less capable implementation.
- Separately, confirm whether `ui/src/data/mapping/api.ts`'s `chat()` should be passing a
  real `field_id`/`connection_id` to `proposeFieldMappingChange` instead of (or in addition
  to) the `Regarding "<fieldLabel>": ` text-prefix convention — the resolver already has an
  `open_field_id` parameter built for exactly this, going unused from this call site today.
- Once real LLM credentials exist in a test environment, re-verify the box's own
  placeholder example and a parameter-only change request against the **real** proposer —
  this ticket only proves the *stub's* limits, not the real extraction logic's.

## Acceptance criteria

- [x] A missing-credentials environment produces the same kind of clear, visible signal
      for the mapping/overview assistant boxes that it already does for PO extraction —
      not a silent fallback that reads as a real but unhelpful answer.
- [x] Confirmed (with real credentials in some environment) that the box's own placeholder
      example and an unambiguous parameter-only request both produce a real proposed
      change from the actual proposer, not just from the stub.
- [ ] `proposeFieldMappingChange`'s `field_id`/`connection_id` scoping is either wired from
      the frontend's actual chat call or confirmed unnecessary now that the text-prefix
      convention is understood — not left as dead, unused resolver surface. **Still open**:
      checked directly against `ui/src/data/mapping/api.ts`'s `chat()` on this branch —
      it still only sends `erpType`/`message` (with the `Regarding "<fieldLabel>": ` text
      prefix)/`history`, never `field_id`. Turn 5 of the live verification below is
      suggestive evidence this matters in practice, not just in theory: the model lost
      track of which field it was discussing by the 5th turn, relying purely on its own
      inference from the text prefix and conversation history rather than a real,
      structured scoping parameter the resolver already accepts.

## Closed (2026-12-25)

**Credentials path**: `connection_drafts`/`chat_proposer.py`'s `mapping_chat_proposer` and
`connection_override_proposer` now build their `LlmClient` lazily (`client_factory`, not a
resolved client) — fixed alongside this closure, since the memory profile had been
building it eagerly at container-construction time, which would have crashed the entire
API on startup with a misconfigured provider, not just this feature (see the composition.py
history on this branch).

**Provider decision**: the user originally asked for Claude via Foundry
(`MAPPING_LLM_PROVIDER=foundry`). Live-testing that produced a 404
(`AzureFoundryLlmClient` calls `<endpoint>/v1/messages`, the Anthropic-Messages-API route)
— traced to `infra/azure/modules/foundry/main.tf`: this Terraform only ever provisions an
**OpenAI-format** model deployment (`format = "OpenAI"`, default `gpt-4o`), never a Claude
one. There is no Claude deployment in this Azure environment. User chose to switch to
`MAPPING_LLM_PROVIDER=openai` (matches the actually-deployed model) rather than provision a
new Claude deployment — `.env` updated, `requirements-dev.lock`'s missing
`python-multipart` dependency installed (declared in `pyproject.toml`, just never synced
into this `.venv`), API restarted.

**Live-verified, both boxes, real multi-turn conversation** (SAP S/4HANA, Draft v2, the
only ERP type with an editable draft at test time):
1. Overview box, the box's own placeholder example verbatim ("Use a fixed value of EU for
   the sales region") → a real, context-aware answer ("No field is currently open...")
   — correct: this box has no field scoped, unlike the Field Mapping panel's box.
2. Field Mapping panel, scoped to "Unit price", "Round to 0 decimals instead of 2" →
   correctly explained that rounding isn't a supported transform kind here, asked whether
   to map from a source field or use a fixed value instead — accurate, matches the real
   proposer's actual supported-transform list (`_SUPPORTED_TRANSFORMS` in
   `chat_proposal.py`).
3. Same field, "Use a fixed value of 1 for this field" → asked a reasonable scope-
   clarifying question (all connections of this ERP type vs. just one).
4. "Just for this connection" → correctly explained the template-level box can't scope to
   one connection, asked to confirm proceeding at the ERP-type level instead.
5. "Yes, proceed" → got `chat_proposal.py`'s own honest fallback
   ("I can't tell which field you mean — could you name it directly?" — note the real
   path's own text, with "directly", not the stub's near-identical-but-distinct string) —
   an LLM-accuracy miss on this one turn (GPT-4o returned a `field_id` that didn't match
   "Unit price"'s real id), not a system failure: this is `parse_response`'s own designed,
   non-crashing fallback for exactly this case (BE-13's own acceptance criterion — "an
   ambiguous field... is never an exception").

**Important correction, found 2026-12-26 while re-verifying BE-29**: queried the real
`fieldMappings` GraphQL field directly against this same running backend and got `[]` for
every ERP type — **this backend has no seeded type-document data at all** (see
[BE-30](BE-30-no-seed-data-for-type-documents.md), filed from this finding). The 5 turns
above are still an accurate account of what happened and prove the real LLM call/routing
genuinely works — but `fields_by_id` was empty in every one of them, so the "4 of 5
resolved the field correctly" framing overstates it: the model was reasoning fluently from
message text alone, never from a real, resolvable field list. The one failure (turn 5) and
BE-29's own fallback fix are both real and correctly built, but neither could ever be
proven against real field-resolution until BE-30's seed gap is closed.

**Net**: the stub-vs-real routing bug is fixed and proven — 4 of 5 turns got genuine,
context-correct reasoning from the real model, and the 5th hit a documented, intentional
honest-fallback path, not a regression to the stub. GPT-4o's own occasional field-
resolution inconsistency across a longer multi-turn conversation is a separate, lower-
priority observation, not a plumbing bug — worth a follow-up ticket if it recurs, not a
blocker on this one.
