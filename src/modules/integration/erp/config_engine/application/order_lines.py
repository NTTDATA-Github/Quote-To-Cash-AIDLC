"""Order-line normalization shared by every ERP's `submit` mapping.

Ported from `build_salesorder_lines` (NetSuite) / `build_sale_order_lines` (Odoo), which
were identical: net the unit price against any flat per-unit discount, default a bad/missing
quantity to 1.0, and pull out the tax codes as a plain list. This is arithmetic (subtraction,
float parsing with a fallback) a declarative mapping rule has no primitive for — rather than
grow the mapping DSL two new rule keys for one calculation every profile needs the same way,
it is normalized once here, in Python, before the engine ever sees the order payload.
"""

from __future__ import annotations

from typing import Any


def normalize_order_lines(order_payload: dict[str, Any]) -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = []
    for raw in order_payload.get("lines", []) or []:
        try:
            qty = float(raw.get("quantity", 0) or 0)
        except (TypeError, ValueError):
            qty = 0.0
        unit_price = raw.get("unit_price")
        line_discount = raw.get("line_discount")
        net_price: float | None = None
        currency: str | None = None
        if unit_price is not None:
            price = float(unit_price["amount"])
            discount = float(line_discount["amount"]) if line_discount is not None else 0.0
            net_price = max(price - discount, 0.0)
            currency = unit_price["currency"]
        lines.append(
            {
                "line_id": raw.get("line_id"),
                "product_key": str(raw.get("product_key") or "UNKNOWN"),
                "quantity": max(qty, 0.0) or 1.0,
                "unit_of_measure": str(raw.get("unit_of_measure") or ""),
                "net_price": net_price,
                "currency": currency,
                "tax_codes": [t["code"] for t in (raw.get("tax_rates") or [])],
            }
        )
    return lines
