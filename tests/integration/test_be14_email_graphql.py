"""Operator GraphQL wiring for BE-14: quote-out (`sendQuoteEmail`) and PO-in
(`extractPurchaseOrder`). Status-out has its own direct test at the service level
(`webhooks_outbound/tests/test_dispatch.py`) since it has no GraphQL surface of its own.

Lives under tests/ (not under src/), same reason as `test_resellers_graphql.py`: imports
the api host layer, which the import-linter layered contract forbids module code from
doing.
"""

from __future__ import annotations

import base64
import json
from dataclasses import replace

from src.api.graphql.context import GraphQLContext
from src.api.graphql.operator.schema import build_operator_schema
from src.composition import build_container
from src.modules.sales.quoting.application.po_extraction_service import POExtractionService
from src.shared.config import Settings, get_settings
from src.shared.types import TenantId

_SCHEMA = build_operator_schema()
_MINIMAL_PDF = b"%PDF-1.4\n%fake-for-tests\n"


class _FakeEmailSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))


class _FakeDocumentClient:
    def __init__(self, reply: str) -> None:
        self.reply = reply

    def ask_with_document(self, system: str, user: str, pdf_bytes: bytes) -> str:
        return self.reply


def _settings() -> Settings:
    return replace(
        get_settings(),
        profile="memory",
        erp_adapter_mode="stub",
        worker_roles=frozenset(),
        mapping_llm_provider=None,
    )


def _context(container, username: str = "alice") -> GraphQLContext:
    return GraphQLContext(
        container=container, tenant_id="tnt_acme", roles=("ORDER_OPS", "ADMIN"), username=username
    )


def _issue_quote(container, ctx: GraphQLContext) -> str:
    company = container.quote_service.create_subsidiary(name="Dist", country="US", language="en")
    container.quote_service.set_erp_route(company.subsidiary_id, "conn_odoo_us")
    result = _SCHEMA.execute_sync(
        f"""
        mutation {{
            issueQuote(
                tenantId: "tnt_acme", subsidiaryId: "{company.subsidiary_id}",
                endCustomerName: "Downstream", shipTo: "1 Main St", currency: "USD",
                validFrom: "2026-01-01", validUntil: "2026-12-31",
                lines: [{{productKey: "ANVIL", name: "Anvil", unitPrice: 10.0}}]
            ) {{ quoteId }}
        }}
        """,
        context_value=ctx,
    )
    assert not result.errors, result.errors
    return result.data["issueQuote"]["quoteId"]


def test_send_quote_email_uses_the_reseller_contact_email() -> None:
    container = build_container(_settings())
    fake_sender = _FakeEmailSender()
    container.email_sender = fake_sender
    ctx = _context(container)
    container.resellers.upsert(TenantId("tnt_acme"), "Acme Retail")
    container.resellers.update(
        replace(container.resellers.get(TenantId("tnt_acme")), contact_email="ops@acme.example.com")
    )
    quote_id = _issue_quote(container, ctx)

    result = _SCHEMA.execute_sync(
        f'mutation {{ sendQuoteEmail(quoteId: "{quote_id}") }}', context_value=ctx
    )

    assert not result.errors, result.errors
    assert result.data["sendQuoteEmail"] is True
    assert len(fake_sender.sent) == 1
    to, subject, body = fake_sender.sent[0]
    assert to == "ops@acme.example.com"
    assert quote_id in subject
    assert quote_id in body


def test_send_quote_email_refuses_without_a_contact_email_on_file() -> None:
    container = build_container(_settings())
    container.email_sender = _FakeEmailSender()
    ctx = _context(container)
    container.resellers.upsert(TenantId("tnt_acme"), "Acme Retail")
    quote_id = _issue_quote(container, ctx)

    result = _SCHEMA.execute_sync(
        f'mutation {{ sendQuoteEmail(quoteId: "{quote_id}") }}', context_value=ctx
    )

    assert result.errors
    assert "contact email" in str(result.errors[0])


def test_extract_purchase_order_returns_a_reviewable_draft() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    quote_id = _issue_quote(container, ctx)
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
    container.po_extraction = POExtractionService(
        container.quote_service, lambda: _FakeDocumentClient(reply)
    )

    pdf_base64 = base64.b64encode(_MINIMAL_PDF).decode("ascii")
    result = _SCHEMA.execute_sync(
        f"""
        mutation {{
            extractPurchaseOrder(
                tenantId: "tnt_acme", filename: "po.pdf", pdfBase64: "{pdf_base64}"
            ) {{
                quoteId poNumber warnings
                lines {{ productKey description quantity confidence matched }}
            }}
        }}
        """,
        context_value=ctx,
    )

    assert not result.errors, result.errors
    draft = result.data["extractPurchaseOrder"]
    assert draft["quoteId"] == quote_id
    assert draft["poNumber"] == "PO-9981"
    assert draft["warnings"] == []
    assert draft["lines"] == [
        {
            "productKey": "ANVIL",
            "description": "Anvil x5",
            "quantity": "5",
            "confidence": 96,
            "matched": True,
        }
    ]


def test_extract_purchase_order_rejects_invalid_base64() -> None:
    container = build_container(_settings())
    ctx = _context(container)

    result = _SCHEMA.execute_sync(
        """
        mutation {
            extractPurchaseOrder(
                tenantId: "tnt_acme", filename: "po.pdf", pdfBase64: "not-valid-base64!!"
            ) { poNumber }
        }
        """,
        context_value=ctx,
    )

    assert result.errors
    assert "base64" in str(result.errors[0])
