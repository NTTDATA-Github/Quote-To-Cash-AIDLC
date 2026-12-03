"""Pure two-sided value comparison (ADR-0027 step 2).

Given the platform's canonical order lines and the ERP's current lines, return the fields that
disagree, each as `{"field", "platform", "erp"}` — the data behind the Conflict Queue's
"Conflicting Fields" column ("Quantity (reseller 5, ERP 4)"). No I/O, no framework; lines are
plain dicts so this stays decoupled from any adapter's own line type.

Compares quantity and unit price per matched line (by product key). Numbers are normalised
before comparison, so "5" vs "5.0" is not a false difference. Lines only on one side are not
reported here — that is a line-identity conflict (#7), a separate detector.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any


def _num(value: Any) -> str | None:
    """Normalise a numeric value to a canonical string, or None if it isn't a number. Uses
    Decimal.normalize() so "5.0" == "5" and "99.00" == "99", without the `rstrip("0")` trap
    that would turn "100" into "1"."""
    if value is None or value == "":
        return None
    try:
        return format(Decimal(str(value)).normalize(), "f")
    except (InvalidOperation, ValueError):
        return None


def _price(unit_price: Any) -> str | None:
    """Platform unit price is the money payload `{"amount", "currency"}`; pull the amount."""
    if isinstance(unit_price, dict):
        return _num(unit_price.get("amount"))
    return _num(unit_price)


def compare_order_values(
    canonical_lines: list[dict[str, Any]], erp_lines: list[dict[str, Any]]
) -> list[dict[str, str]]:
    """Fields that differ between the platform and the ERP for the lines they share.

    `canonical_lines`: the platform payload lines (`product_key`, `quantity`, `unit_price` as the
    money payload). `erp_lines`: `{"product_key", "quantity", "unit_price"}` (strings are fine).
    """
    erp_by_key = {str(line.get("product_key")): line for line in erp_lines}
    diffs: list[dict[str, str]] = []
    for line in canonical_lines:
        key = str(line.get("product_key") or "")
        erp = erp_by_key.get(key)
        if erp is None:
            continue
        plat_qty, erp_qty = _num(line.get("quantity")), _num(erp.get("quantity"))
        if plat_qty is not None and erp_qty is not None and plat_qty != erp_qty:
            diffs.append({"field": f"Quantity · {key}", "platform": plat_qty, "erp": erp_qty})
        plat_price, erp_price = _price(line.get("unit_price")), _price(erp.get("unit_price"))
        if plat_price is not None and erp_price is not None and plat_price != erp_price:
            diffs.append({"field": f"Unit price · {key}", "platform": plat_price, "erp": erp_price})
    return diffs
