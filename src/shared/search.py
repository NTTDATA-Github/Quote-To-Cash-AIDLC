"""Generic text matching for the top-nav "Search or ask" box's literal half (BE-03).

Scores a flat list of candidates — built by the caller from several unrelated entities
(orders, connections, subsidiaries, resellers, conflicts) — against a typed query, and
returns them ranked. Deliberately knows nothing about any entity's own shape: the
GraphQL resolver builds `SearchCandidate`s from its own domain objects, this module only
scores and orders them, the same separation `grouping.py`'s `group_open_conflicts` keeps
from its own caller.
"""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

# Below this ratio, two strings are treated as unrelated rather than a likely typo —
# chosen so single-character transpositions/typos on short ids and names still match
# (e.g. "orx-104" vs "ord-104") without matching on short, mostly-unrelated strings.
_FUZZY_THRESHOLD = 0.6


@dataclass(frozen=True)
class SearchCandidate:
    """One entity a query can find. `fields` is every piece of text it can be found
    by (id, name, a related party's name, ...) — the candidate's best-matching field
    decides its rank, so a reseller found by name scores the same as one found by id."""

    entity_type: str  # "order" | "connection" | "subsidiary" | "reseller" | "conflict"
    id: str
    title: str
    subtitle: str
    fields: tuple[str, ...]


def _field_score(query: str, field: str) -> float:
    f = field.strip().lower()
    if not f:
        return 0.0
    if f == query:
        return 100.0
    if f.startswith(query):
        return 90.0
    if query in f:
        return 70.0
    ratio = SequenceMatcher(None, query, f).ratio()
    return ratio * 55 if ratio >= _FUZZY_THRESHOLD else 0.0


def rank_matches(
    query: str, candidates: Sequence[SearchCandidate], limit: int = 20
) -> list[SearchCandidate]:
    """The candidates whose best-matching field scores above zero, highest first. Ties
    keep `candidates`' own order (a stable sort), so the caller's own entity ordering
    decides which of two equally-good matches comes first. Blank query matches nothing —
    a global search box with nothing typed has nothing to show, not everything."""
    q = query.strip().lower()
    if not q:
        return []
    scored = ((max((_field_score(q, f) for f in c.fields), default=0.0), c) for c in candidates)
    positive = (pair for pair in scored if pair[0] > 0)
    ranked = sorted(positive, key=lambda pair: pair[0], reverse=True)
    return [c for _, c in ranked[:limit]]
