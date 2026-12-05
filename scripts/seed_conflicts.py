"""Seed a representative order conflict for each category, for demos/presentations.

Runs against whatever DATABASE_URL is already in the environment (APP_PROFILE=postgres) -
run it inside the api/worker container so it uses that container's own injected credentials,
never a connection string typed or read by the operator. Picks real, pre-existing order_ids
rather than inventing fake ones, so "Open order" and the reseller/PO lookups in the UI still
resolve.

Usage (from inside the api or worker container):
    python -m scripts.seed_conflicts
"""

from __future__ import annotations

from src.composition import build_container
from src.modules.integration.conflicts.domain.models import ConflictSource
from src.shared.config import get_settings

TENANT_ID = "tnt_demo"

# (order_id, reason_code, reason, terminal) - reason text is written to land on the rule
# classify() already matches (src/modules/integration/conflicts/domain/categories.py), so
# the category is deterministic, not an LLM guess.
_DELIVERY_CONFLICTS: list[tuple[str, str, str, bool]] = [
    (
        "ord_42e9444867c7",
        "erp_rejected",
        "Customer ACME-004 is on credit hold in NetSuite.",
        True,
    ),
    (
        "ord_a892c88de5b4",
        "erp_rejected",
        "Unknown item: SKU 'LED-HB-150W-OLD' not found in NetSuite catalog.",
        True,
    ),
    (
        "ord_1d4debf032f3",
        "erp_rejected",
        "Order price $124.75 does not match NetSuite pricelist price $131.00 for item LED-HB-150W.",
        False,
    ),
    (
        "ord_ab99e8aa3c97",
        "erp_rejected",
        "Ship-to address rejected: postcode '00000' is not a valid US ZIP code.",
        True,
    ),
    (
        "ord_conn_21bd2258c6d9_1004",
        "erp_rejected",
        "Duplicate order: external ID 'PO-10493-dup' already exists in NetSuite.",
        True,
    ),
]

# One RECONCILE-source value mismatch, to show the "Conflicting fields" table too.
_VALUE_MISMATCH_ORDER_ID = "ord_conn_4021d54f13b1_1001"
_VALUE_MISMATCH_FIELDS = [
    {"field": "quantity", "platform": "5", "erp": "4"},
    {"field": "unitPrice", "platform": "124.75", "erp": "131.00"},
]


def main() -> None:
    settings = get_settings()
    if settings.profile != "postgres":
        raise SystemExit(f"seed_conflicts requires APP_PROFILE=postgres (got {settings.profile!r})")
    container = build_container(settings)

    for order_id, reason_code, reason, terminal in _DELIVERY_CONFLICTS:
        conflict = container.conflicts.record_failure(
            tenant_id=TENANT_ID,
            order_id=order_id,
            reason_code=reason_code,
            reason=reason,
            terminal=terminal,
            source=ConflictSource.DELIVERY.value,
        )
        print(f"{order_id}: {conflict.category} ({conflict.conflict_id})")

    conflict = container.conflicts.note_value_conflict(
        tenant_id=TENANT_ID, order_id=_VALUE_MISMATCH_ORDER_ID, fields=_VALUE_MISMATCH_FIELDS
    )
    if conflict is not None:
        print(f"{_VALUE_MISMATCH_ORDER_ID}: value mismatch ({conflict.conflict_id})")
    else:
        print(f"{_VALUE_MISMATCH_ORDER_ID}: skipped (a different conflict is already open)")


if __name__ == "__main__":
    main()
