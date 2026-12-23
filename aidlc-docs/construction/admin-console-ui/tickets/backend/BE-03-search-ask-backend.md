---
id: BE-03
title: Real search/ask backend for the top nav box
category: Backend
severity: Medium
source: UX Audit §8
---

# Real search/ask backend for the top nav box

**Related**: FE-06 (basic frontend wire-up of simple name/ID search)

## Problem
The "Search or ask" box currently does nothing at all (see FE-06 for the minimal frontend fix). Its placeholder promises two things — "Search" and "ask" — the second of which (a natural-language question, consistent with the app's other assistant boxes) needs real backend support: an index to search over, and/or an LLM-backed answering step.

## Why it matters
"Search or ask" is the most prominent, cross-page affordance in the product. FE-06 covers the literal, exact-match case (find this order/connection/subsidiary by name); the "ask" half — the part that would make this genuinely different from a plain search box — needs backend work to deliver.

## Scope
- Decide what "ask" should answer (status questions? "how do I...?" navigation help? both?)
- Build a search index or query path over the relevant entities (orders, connections, subsidiaries, resellers, conflicts)
- If supporting natural-language "ask," define how it differs from the per-page assistant boxes already in the product (avoid a fourth inconsistent assistant pattern — coordinate with FE-14)

## Acceptance criteria
- [ ] Scope decision made and documented: search-only, or search + ask
- [ ] Backend supports whatever is scoped, with the frontend's FE-06 work extended to call it
