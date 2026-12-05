"""Groups dead letters by likely shared root cause, and gives each group a verdict.

Deterministic and free — runs on every page load, no LLM involved (see ADR-0024: compute
cheap things on the read path, keep anything that calls a model off it). A future AI
triage (slice 3) re-clusters more cleverly by *meaning*, not just exact string match, and
falls back to this when it's unavailable or its answer doesn't validate — so this is also
the floor every operator view can always fall back to, never a dead end on its own.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import TYPE_CHECKING

from .models import ClusterVerdict, DeadLetterCluster

if TYPE_CHECKING:
    from .models import DeadLetter

# Substrings (lowercase) in reason/description that suggest the failure was transient and
# the same resend is likely to succeed now. Conservative on purpose: anything not matched
# here defaults to NEEDS_HUMAN, never to PURGE - only a human, or a future AI *suggestion*
# a human still has to click, ever proposes destroying a message.
_TRANSIENT_HINTS: tuple[str, ...] = (
    "timeout",
    "timed out",
    "unavailable",
    "temporarily",
    "erp_instance reset",
    "503",
    "too many requests",
    "429",
)


def _normalized_reason(dead_letter: DeadLetter) -> str:
    return (dead_letter.reason or "").strip().lower()


def _verdict_for(dead_letters: list[DeadLetter]) -> ClusterVerdict:
    text = " ".join(f"{dl.reason or ''} {dl.description or ''}".lower() for dl in dead_letters)
    if any(hint in text for hint in _TRANSIENT_HINTS):
        return ClusterVerdict.SAFE_TO_RESEND
    return ClusterVerdict.NEEDS_HUMAN


def _cluster_id(source: str, event_type: str, reason: str) -> str:
    # Readable and deterministic within one response - never round-tripped back to a
    # mutation (bulk actions send the member dead-letter ids, not this), so it only needs
    # to be a stable, debuggable grouping key for the duration of one list() call.
    slug = re.sub(r"[^a-z0-9]+", "-", f"{source}-{event_type}-{reason}".lower()).strip("-")
    return f"rule_{slug[:80]}"


def cluster_by_rule(dead_letters: list[DeadLetter]) -> list[DeadLetterCluster]:
    """One cluster per exact (source, event_type, normalized reason) — the floor every
    other clustering strategy falls back to. Doesn't notice that two differently-worded
    reasons share one real cause; that's exactly the gap an AI triage closes later."""
    groups: dict[tuple[str, str, str], list[DeadLetter]] = defaultdict(list)
    for dl in dead_letters:
        groups[(dl.source, dl.event_type, _normalized_reason(dl))].append(dl)

    clusters = [
        DeadLetterCluster(
            cluster_id=_cluster_id(*key),
            label=f"{key[1]} from {key[0]}: {key[2] or 'unknown reason'}",
            verdict=_verdict_for(members),
            member_ids=tuple(dl.id for dl in members),
            verdict_source="RULE",
        )
        for key, members in groups.items()
    ]
    # Biggest, most actionable clusters first.
    clusters.sort(key=lambda c: len(c.member_ids), reverse=True)
    return clusters
