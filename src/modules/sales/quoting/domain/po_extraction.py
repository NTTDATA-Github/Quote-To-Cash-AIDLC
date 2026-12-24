"""Pure PO-extraction logic (BE-14's PO-in): build the prompt from a reseller's own
valid quotes, and parse/validate the model's reply against them. Mirrors the mapping
module's `domain/proposal.py` split — stdlib only, no AI SDK, so everything except the
actual provider call (`application/po_extraction_service.py`) is unit tested offline.

Never asks the model for price, and never reads one back: `submitOrder` always prices
every line from the quote on file, never from whatever the PO itself claims (see
`QuoteOrderIntake`) — a hallucinated or mismatched PO price is simply not something this
step looks at.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import QuoteLine

_OBJECT = re.compile(r"\{.*\}", re.S)
_REQUIRED_LINE_KEYS = {"description", "quantity", "confidence"}


@dataclass(frozen=True)
class ExtractedLine:
    """One PO line as read off the document. `product_key` is `None` whenever the model
    could not tie the line to one of the reseller's own quoted products, OR named one
    that isn't actually on any of their quotes — either way `matched` is `False` and the
    line stays in the draft (flagged), never silently dropped, so an operator never
    under-orders without seeing why."""

    product_key: str | None
    description: str
    quantity: str
    confidence: int
    matched: bool


def build_system_prompt(quote_lines: list[QuoteLine]) -> str:
    catalog = "\n".join(
        f"- {line.product_key}: {line.name or line.product_key}" for line in quote_lines
    )
    return f"""You read a reseller's purchase order (a PDF, possibly scanned) and extract, \
against the reseller's own already-quoted products listed below, ONLY: which product \
each line is for, its quantity, and the reseller's own PO/order number as printed on the \
document. Never extract, infer, or report a price for any line — prices come only from \
the quote already on file, never from the PO itself.

The reseller's quoted products for this PO:
{catalog}

Rules:
- `po_number` is the reseller's own order/PO number as printed on the document — not the \
quote id, not an invoice number.
- For each line item on the PO, match it to the single best `product_key` from the list \
above by name/description. If no quoted product plausibly matches, set `product_key` to \
null rather than guessing — keep the line with its raw description so an operator can \
match it by hand instead.
- `confidence` is an integer 0-100, calibrated strictly: below 40 whenever the match is a \
guess (an abbreviated or generic description, or more than one quoted product could \
plausibly fit); above 95 only when the description unambiguously names exactly one \
quoted product.
- Reply with ONLY a JSON object, no prose, no markdown fences:
{{"po_number": str, "lines": [{{"product_key": str|null, "description": str, \
"quantity": str, "confidence": int}}]}}
"""


def build_user_prompt() -> str:
    return "Extract this purchase order."


def parse_response(text: str, valid_product_keys: set[str]) -> tuple[str, list[ExtractedLine]]:
    """Raises `ValueError` on a malformed reply so the caller retries (`retry_with_backoff`)."""
    match = _OBJECT.search(text)
    if not match:
        raise ValueError(f"model did not return a JSON object: {text[:200]!r}")
    result = json.loads(match.group(0))
    if not isinstance(result.get("lines"), list):
        raise ValueError(f"malformed PO extraction, missing 'lines': {result}")

    po_number = str(result.get("po_number") or "").strip()
    lines: list[ExtractedLine] = []
    for item in result["lines"]:
        if not item.keys() >= _REQUIRED_LINE_KEYS:
            raise ValueError(f"malformed PO line, missing keys: {item}")
        confidence = item["confidence"]
        if (
            not isinstance(confidence, int | float)
            or isinstance(confidence, bool)
            or confidence < 0
            or confidence > 100
        ):
            raise ValueError(f"malformed PO line, confidence must be 0-100: {item}")
        product_key = item.get("product_key")
        matched = product_key is not None and product_key in valid_product_keys
        lines.append(
            ExtractedLine(
                product_key=product_key if matched else None,
                description=str(item["description"]),
                quantity=str(item["quantity"]),
                confidence=int(confidence),
                matched=matched,
            )
        )
    return po_number, lines
