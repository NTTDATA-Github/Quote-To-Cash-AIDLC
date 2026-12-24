"""Groups open conflicts by shared cause (BE-06) — same reasoning and shape as
`deadletters/domain/clustering.py`'s `cluster_by_rule`: deterministic, free, recomputed
on every read, never calls a model (ADR-0024). `subsidiary_id`/`erp_instance_id` aren't
known to this module (a conflict carries no order projection of its own), so the caller
resolves them per `order_id` and passes them in via `owner_of` — the same join the
GraphQL layer's `_held_order_counts` already does.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .categories import classify
from .models import Severity

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime

    from .models import OrderConflict

_SEVERITY_RANK = {Severity.LOW: 0, Severity.MEDIUM: 1, Severity.HIGH: 2}


@dataclass(frozen=True)
class ConflictGroup:
    group_id: str
    category: str
    reason: str
    subsidiary_id: str
    erp_instance_id: str
    severity: Severity
    opened_at: datetime
    sla_due_at: datetime
    owner: str | None
    conflicts: tuple[OrderConflict, ...]

    @property
    def order_count(self) -> int:
        return len({c.order_id for c in self.conflicts})

    @property
    def conflict_ids(self) -> list[str]:
        return [c.conflict_id for c in self.conflicts]


def _category_of(conflict: OrderConflict) -> str:
    # Same fallback as the GraphQL layer's `_conflict_to_gql`: `category` is computed
    # once in `ConflictService.record_failure`, None only for a row recorded before that
    # column existed.
    if conflict.category is not None:
        return conflict.category
    return classify(conflict.reason_code, conflict.reason).value


def _cause_signature(conflict: OrderConflict) -> str:
    """What actually distinguishes one cause from another within a category. A value
    mismatch's `reason` is a generic count ("1 field differ...",
    `ConflictService.note_value_conflict`) — identical across completely unrelated
    fields/products — so the mismatched fields themselves, not their per-order values,
    are the real signature there. Every other reason is used as-is: no adapter in this
    codebase embeds per-order specifics (a SKU, an address) into its message today — see
    `demo_adapter.py`'s DEMO_REJECTIONS, one fixed string per cause.
    ponytail: mask per-order substrings here if a future adapter's message ever varies
    within one real cause."""
    if conflict.conflicting_fields:
        return "fields:" + "|".join(sorted(f["field"] for f in conflict.conflicting_fields))
    return (conflict.reason or "").strip().lower()


def _group_id(category: str, signature: str, subsidiary_id: str, erp_instance_id: str) -> str:
    # Hashed, not a truncated slug (unlike `clustering.py`'s `_cluster_id`): the UI uses
    # this id to keep one group selected across repeated reads, so two different causes
    # whose slugs collide after truncation must never merge. Deterministic for the same
    # key; never persisted or round-tripped into a mutation (bulk actions take the
    # member conflict ids, never this).
    digest = hashlib.sha1(
        f"{category}\x1f{signature}\x1f{subsidiary_id}\x1f{erp_instance_id}".encode()
    ).hexdigest()
    return f"cnfgrp_{digest[:24]}"


def group_open_conflicts(
    conflicts: list[OrderConflict],
    owner_of: Callable[[str], tuple[str, str]],
) -> list[ConflictGroup]:
    """One group per (category, cause signature, subsidiary, connection), soonest due
    first. `owner_of` resolves an order_id to its (subsidiary_id, erp_instance_id); an
    order missing from the projection groups under ("", "")."""
    buckets: dict[tuple[str, str, str, str], list[OrderConflict]] = defaultdict(list)
    for conflict in conflicts:
        subsidiary_id, erp_instance_id = owner_of(conflict.order_id)
        key = (_category_of(conflict), _cause_signature(conflict), subsidiary_id, erp_instance_id)
        buckets[key].append(conflict)

    groups = []
    for (category, signature, subsidiary_id, erp_instance_id), members in buckets.items():
        owners = {m.assigned_to for m in members}
        groups.append(
            ConflictGroup(
                group_id=_group_id(category, signature, subsidiary_id, erp_instance_id),
                category=category,
                reason=members[0].reason,
                subsidiary_id=subsidiary_id,
                erp_instance_id=erp_instance_id,
                severity=max((m.severity for m in members), key=_SEVERITY_RANK.__getitem__),
                opened_at=min(m.opened_at for m in members),
                sla_due_at=min(m.sla_due_at for m in members),
                owner=next(iter(owners)) if len(owners) == 1 else None,
                conflicts=tuple(members),
            )
        )
    groups.sort(key=lambda g: g.sla_due_at)
    return groups
