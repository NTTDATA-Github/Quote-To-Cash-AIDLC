"""POExtractionService — BE-14's PO-in.

An operator uploads the PDF a reseller emailed back; this turns it into a reviewable
*draft* (never a submitted order) matched against that reseller's own currently-valid
quotes. Confirming the draft still goes through the existing `submitOrder`/
`QuoteOrderIntake` path unchanged — same "assistant proposes, human confirms" pattern as
the mapping proposer and the Field Mapping chat (BE-13); this service only proposes.

No draft table: the draft is returned straight to the caller and lives only in the
operator's review screen until they submit or discard it — there is nothing here worth
persisting (ADR-0028: the real record of intent is the order `submitOrder` creates, not
an intermediate scratch row). If the operator navigates away, they re-upload; that's
an acceptable cost for not building storage/cleanup for a one-shot review step.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

from src.shared.llm.client import retry_with_backoff

from ..domain.po_extraction import (
    ExtractedLine,
    build_system_prompt,
    build_user_prompt,
    parse_response,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.shared.types import TenantId

    from .ports import DocumentLlmClient
    from .service import QuoteService

_MAX_PDF_BYTES = 15 * 1024 * 1024


class UnsupportedPdf(ValueError):
    """Not a PDF, too large, or — once uploaded — not matchable to any valid quote."""


@dataclass(frozen=True)
class PurchaseOrderDraft:
    quote_id: str | None  # None when the PO couldn't be tied to one quote — an operator picks
    po_number: str
    lines: list[ExtractedLine]
    warnings: list[str]


class POExtractionService:
    def __init__(
        self, quotes: QuoteService, document_client: Callable[[], DocumentLlmClient]
    ) -> None:
        # `document_client` is a factory, not a resolved client — same "build it only
        # when actually called" shape as this codebase's other LLM-backed services
        # (e.g. `LlmConflictExplainer(lambda: _llm_client(...))`), so a missing API key
        # surfaces as a clear error on the one request that needs it, not a startup crash.
        self._quotes = quotes
        self._client = document_client

    def extract(
        self, *, tenant_id: TenantId, pdf_bytes: bytes, on: date | None = None
    ) -> PurchaseOrderDraft:
        if not pdf_bytes.startswith(b"%PDF"):
            raise UnsupportedPdf("not a PDF file")
        if len(pdf_bytes) > _MAX_PDF_BYTES:
            raise UnsupportedPdf(f"PDF exceeds the {_MAX_PDF_BYTES // (1024 * 1024)} MB limit")

        as_of = on or date.today()
        quotes = self._quotes.list_quotes_for_tenant(tenant_id)
        valid_quotes = [q for q in quotes if q.is_valid_on(as_of)]
        if not valid_quotes:
            raise UnsupportedPdf(
                f"reseller '{tenant_id}' has no currently valid quote to match a PO against"
            )

        all_lines = [line for quote in valid_quotes for line in quote.lines]
        valid_keys = {line.product_key for line in all_lines}
        system = build_system_prompt(all_lines)
        user = build_user_prompt()

        client = self._client()
        po_number, lines = retry_with_backoff(
            lambda: parse_response(client.ask_with_document(system, user, pdf_bytes), valid_keys)
        )

        warnings: list[str] = []
        quote_id = _best_matching_quote(valid_quotes, lines)
        if quote_id is None:
            warnings.append("Could not tell which quote this PO is against — pick one by hand.")
        unmatched = [line for line in lines if not line.matched]
        if unmatched:
            warnings.append(
                f"{len(unmatched)} line(s) didn't match a quoted product — review by hand."
            )
        if not po_number:
            warnings.append("Couldn't find a PO number on the document — enter one by hand.")

        return PurchaseOrderDraft(
            quote_id=quote_id, po_number=po_number, lines=lines, warnings=warnings
        )


def _best_matching_quote(quotes: list, lines: list[ExtractedLine]) -> str | None:
    """Which of the reseller's valid quotes this PO is against: the one covering the
    most matched lines by product key. No matched line, or a tie at zero, returns
    `None` — an operator picks rather than this guessing between equally-poor fits."""
    matched_keys = {line.product_key for line in lines if line.matched}
    if not matched_keys:
        return None
    best_quote_id: str | None = None
    best_score = 0
    for quote in quotes:
        score = len(matched_keys & {line.product_key for line in quote.lines})
        if score > best_score:
            best_quote_id, best_score = quote.quote_id, score
    return best_quote_id
