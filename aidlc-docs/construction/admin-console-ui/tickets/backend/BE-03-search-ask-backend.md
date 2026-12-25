---
id: BE-03
title: Real search/ask backend for the top nav box
category: Backend
severity: Medium
source: UX Audit §8
status: Closed, scoped to literal search (commit c8ce15c) — "ask" deliberately deferred, see Resolution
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

## Resolution (2026-12-24)

**Scope decision: search-only. "Ask" is deliberately deferred, not built.**

The ticket itself names the safest call: "the safest choice, if 'ask' needs real NLU, is
to scope this ticket to the literal search half now ... and document 'ask' as
deliberately deferred until FE-14 lands and the pattern is settled, rather than build a
fourth bespoke pattern." Checked FE-14
([frontend/FE-14-assistant-boxes-standardize.md](../frontend/FE-14-assistant-boxes-standardize.md))
before deciding: it has no `status:` line — not started — so the inline-review/
accept-discard pattern it would settle on for the other three assistant boxes isn't
settled yet. Building "ask" now would mean inventing a *fourth* interaction pattern
(free-text answer in a dropdown?) with nothing to make it consistent with. Taking this
ticket's own escape hatch: literal search is built, real, and useful today; "ask" stays
undone until FE-14 lands and an LLM-backed answering step can follow whatever pattern it
settles on, reusing `src/shared/llm`/`_llm_client` (ADR-0023) like BE-02/BE-13 did — not
a new integration.

**What was built (the literal search half):**

- `src/shared/search.py` — a framework-free, generic `rank_matches(query, candidates)`:
  scores each candidate's best-matching field (exact > prefix > substring > fuzzy, via
  `difflib.SequenceMatcher`), so a typo (`"netsiute-prod"`) or a partial id/name still
  finds the right row. Knows nothing about orders/connections/etc — the caller builds
  the candidates. Unit-tested in `src/shared/tests/test_search.py` (10 cases).
- `Query.globalSearch(query: String!) -> [GlobalSearchResultType!]!`
  (`src/api/graphql/operator/schema.py`, `_global_search_candidates`/`global_search`;
  type in `src/api/graphql/operator/types.py`) — one ranked list across orders,
  connections, subsidiaries, resellers and *open* conflicts (resolved/dismissed ones are
  excluded, same default as `conflictGroups`). Builds candidates straight from the raw
  projections/domain objects each other list query already reads (never the full
  `_order_to_gql`/`_erp_instance_to_gql` conversions — a nav search needs an id, a title
  and a subtitle, not an order's lines or a connection's checks). Gated behind the same
  `BACK_OFFICE_ROLES` every other operator query requires.
- Integration-tested end to end against a real in-memory container in
  `tests/integration/test_global_search_graphql.py` (7 cases): finds an order by client
  reference, a connection by label, a subsidiary by name, a reseller by name, an open
  conflict by its category/reason (and confirms a resolved one is excluded), blank query
  returns nothing, and exact matches outrank partial ones.

**Known, deliberate simplification**: a "conflict" result carries the individual
`conflict_id`, not a computed group id — the frontend (FE-06) has no stable per-conflict
route today (conflicts are selected on the Conflicts page by a hashed group id,
`group_open_conflicts` in `grouping.py`), so it lands on the Conflicts queue itself
rather than guessing at a deep link. Revisit if/when conflicts get a real per-id route.

Verified clean: `pytest src tests -q` — 808 passed, 4 skipped (791 baseline + 17 new:
10 in `test_search.py`, 7 in `test_global_search_graphql.py`); `ruff format --check` /
`ruff check` / `lint-imports` all clean.
