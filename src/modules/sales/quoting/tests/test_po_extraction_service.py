"""POExtractionService (BE-14's PO-in) against a fake `DocumentLlmClient` — no network."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import pytest

from src.modules.sales.quoting.application.po_extraction_service import (
    POExtractionService,
    UnsupportedPdf,
)
from src.modules.sales.quoting.application.service import QuoteService
from src.modules.sales.quoting.domain.models import EndCustomer, QuoteLine
from src.modules.sales.quoting.infrastructure.memory import (
    InMemoryQuoteRepository,
    InMemorySubsidiaryRepository,
    InMemorySubsidiaryRouteRepository,
)
from src.shared.money import Money
from src.shared.types import TenantId

_MINIMAL_PDF = b"%PDF-1.4\n%fake-for-tests\n"


class _FakeDocumentClient:
    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls: list[bytes] = []

    def ask_with_document(self, system: str, user: str, pdf_bytes: bytes) -> str:
        self.calls.append(pdf_bytes)
        return self.reply


def _quote_service() -> QuoteService:
    return QuoteService(
        InMemoryQuoteRepository(),
        InMemorySubsidiaryRepository(),
        InMemorySubsidiaryRouteRepository(),
    )


def _issue_quote(svc: QuoteService, tenant_id: str = "tnt_acme") -> str:
    company = svc.create_subsidiary(name="Dist", country="US", language="en")
    svc.set_erp_route(company.subsidiary_id, "conn_odoo_us")
    quote = svc.issue_quote(
        tenant_id=TenantId(tenant_id),
        subsidiary_id=company.subsidiary_id,
        end_customer=EndCustomer(name="Downstream", ship_to="1 Main St"),
        currency="USD",
        valid_from=date(2026, 1, 1),
        valid_until=date(2026, 12, 31),
        lines=[
            QuoteLine(product_key="ANVIL", name="Anvil", unit_price=Money(Decimal("10.00"), "USD"))
        ],
    )
    return quote.quote_id


def test_extract_rejects_a_non_pdf_upload() -> None:
    svc = POExtractionService(_quote_service(), lambda: _FakeDocumentClient("{}"))
    with pytest.raises(UnsupportedPdf, match="not a PDF"):
        svc.extract(tenant_id=TenantId("tnt_acme"), pdf_bytes=b"not a pdf")


def test_extract_rejects_an_oversized_pdf() -> None:
    svc = POExtractionService(_quote_service(), lambda: _FakeDocumentClient("{}"))
    oversized = b"%PDF-1.4" + b"0" * (16 * 1024 * 1024)
    with pytest.raises(UnsupportedPdf, match="exceeds"):
        svc.extract(tenant_id=TenantId("tnt_acme"), pdf_bytes=oversized)


def test_extract_rejects_a_reseller_with_no_valid_quote() -> None:
    svc = POExtractionService(_quote_service(), lambda: _FakeDocumentClient("{}"))
    with pytest.raises(UnsupportedPdf, match="no currently valid quote"):
        svc.extract(tenant_id=TenantId("tnt_nobody"), pdf_bytes=_MINIMAL_PDF)


def test_extract_matches_lines_and_identifies_the_quote() -> None:
    quote_service = _quote_service()
    quote_id = _issue_quote(quote_service)
    reply = json.dumps(
        {
            "po_number": "PO-9981",
            "lines": [
                {
                    "product_key": "ANVIL",
                    "description": "Anvil x5",
                    "quantity": "5",
                    "confidence": 96,
                }
            ],
        }
    )
    client = _FakeDocumentClient(reply)
    svc = POExtractionService(quote_service, lambda: client)

    draft = svc.extract(tenant_id=TenantId("tnt_acme"), pdf_bytes=_MINIMAL_PDF, on=date(2026, 6, 1))

    assert draft.quote_id == quote_id
    assert draft.po_number == "PO-9981"
    assert len(draft.lines) == 1
    assert draft.lines[0].matched is True
    assert draft.warnings == []
    assert client.calls == [_MINIMAL_PDF]


def test_extract_flags_an_unmatched_quote_and_missing_po_number() -> None:
    quote_service = _quote_service()
    _issue_quote(quote_service)
    reply = json.dumps(
        {
            "po_number": "",
            "lines": [
                {
                    "product_key": None,
                    "description": "Mystery item",
                    "quantity": "1",
                    "confidence": 15,
                }
            ],
        }
    )
    svc = POExtractionService(quote_service, lambda: _FakeDocumentClient(reply))

    draft = svc.extract(tenant_id=TenantId("tnt_acme"), pdf_bytes=_MINIMAL_PDF, on=date(2026, 6, 1))

    assert draft.quote_id is None
    assert any("pick a quote by hand" in w or "pick one by hand" in w for w in draft.warnings)
    assert any("didn't match" in w for w in draft.warnings)
    assert any("PO number" in w for w in draft.warnings)
