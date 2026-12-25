from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from src.modules.reference.tenancy.infrastructure.memory import InMemoryResellerRepository
from src.modules.sales.quoting.application.service import QuoteService
from src.modules.sales.quoting.domain.errors import (
    NoErpRouteConfigured,
    QuoteNotFound,
    QuoteNotValid,
    ResellerPaused,
)
from src.modules.sales.quoting.domain.models import EndCustomer, QuoteLine, QuoteStatus
from src.modules.sales.quoting.infrastructure.memory import (
    InMemoryQuoteRepository,
    InMemorySubsidiaryRepository,
    InMemorySubsidiaryRouteRepository,
)
from src.shared.money import Money
from src.shared.types import TenantId


def _service(*, resellers: InMemoryResellerRepository | None = None) -> QuoteService:
    return QuoteService(
        InMemoryQuoteRepository(),
        InMemorySubsidiaryRepository(),
        InMemorySubsidiaryRouteRepository(),
        resellers,
    )


def _issue(svc: QuoteService, *, valid_from: date, valid_until: date):
    company = svc.create_subsidiary(name="Dist", country="US", language="en")
    svc.set_erp_route(company.subsidiary_id, "conn_odoo_us")
    return svc.issue_quote(
        tenant_id=TenantId("tnt_a"),
        subsidiary_id=company.subsidiary_id,
        end_customer=EndCustomer(name="Downstream", ship_to="1 Main St"),
        currency="USD",
        valid_from=valid_from,
        valid_until=valid_until,
        lines=[
            QuoteLine(
                product_key="ANVIL", unit_price=Money(Decimal("10.00"), "USD"), unit_of_measure="EA"
            )
        ],
    )


def test_create_subsidiary_stores_time_zone_and_currency() -> None:
    svc = _service()
    company = svc.create_subsidiary(
        name="Dist", country="US", language="en", time_zone="America/Chicago", currency="USD"
    )
    assert company.time_zone == "America/Chicago"
    assert company.currency == "USD"
    stored = svc.get_subsidiary(company.subsidiary_id)
    assert stored is not None
    assert stored.time_zone == "America/Chicago"
    assert stored.currency == "USD"


def test_issued_quote_is_valid_inside_its_window() -> None:
    svc = _service()
    quote = _issue(svc, valid_from=date(2026, 1, 1), valid_until=date(2026, 12, 31))
    assert quote.status is QuoteStatus.ISSUED
    assert quote.is_valid_on(date(2026, 6, 1))
    assert not quote.is_valid_on(date(2025, 12, 31))  # before window
    assert not quote.is_valid_on(date(2027, 1, 1))  # after window


def test_expired_or_accepted_quote_cannot_price_even_in_window() -> None:
    svc = _service()
    quote = _issue(svc, valid_from=date(2026, 1, 1), valid_until=date(2026, 12, 31))
    quote.status = QuoteStatus.ACCEPTED
    assert not quote.is_valid_on(date(2026, 6, 1))  # only ISSUED quotes price an order


def test_issue_quote_rejects_empty_lines_and_bad_window() -> None:
    svc = _service()
    company = svc.create_subsidiary(name="Dist", country="US", language="en")
    with pytest.raises(ValueError):
        svc.issue_quote(
            tenant_id=TenantId("t"),
            subsidiary_id=company.subsidiary_id,
            end_customer=EndCustomer(name="x", ship_to="y"),
            currency="USD",
            valid_from=date(2026, 1, 1),
            valid_until=date(2026, 12, 31),
            lines=[],
        )
    with pytest.raises(ValueError):
        svc.issue_quote(
            tenant_id=TenantId("t"),
            subsidiary_id=company.subsidiary_id,
            end_customer=EndCustomer(name="x", ship_to="y"),
            currency="USD",
            valid_from=date(2026, 12, 31),
            valid_until=date(2026, 1, 1),  # until before from
            lines=[QuoteLine(product_key="A", unit_price=Money(Decimal("1"), "USD"))],
        )


def test_issue_quote_rejects_unknown_subsidiary() -> None:
    svc = _service()
    with pytest.raises(ValueError):
        svc.issue_quote(
            tenant_id=TenantId("t"),
            subsidiary_id="oc_missing",
            end_customer=EndCustomer(name="x", ship_to="y"),
            currency="USD",
            valid_from=date(2026, 1, 1),
            valid_until=date(2026, 12, 31),
            lines=[QuoteLine(product_key="A", unit_price=Money(Decimal("1"), "USD"))],
        )


def test_find_line_matches_by_product_key() -> None:
    svc = _service()
    quote = _issue(svc, valid_from=date(2026, 1, 1), valid_until=date(2026, 12, 31))
    assert quote.find_line("ANVIL") is not None
    assert quote.find_line("NOPE") is None


def test_issue_quote_refuses_when_office_has_no_erp_route() -> None:
    svc = _service()
    company = svc.create_subsidiary(name="Dist", country="US", language="en")
    with pytest.raises(NoErpRouteConfigured):
        svc.issue_quote(
            tenant_id=TenantId("tnt_a"),
            subsidiary_id=company.subsidiary_id,
            end_customer=EndCustomer(name="x", ship_to="y"),
            currency="USD",
            valid_from=date(2026, 1, 1),
            valid_until=date(2026, 12, 31),
            lines=[QuoteLine(product_key="ANVIL", unit_price=Money(Decimal("10"), "USD"))],
        )


def test_quote_stamps_the_offices_current_erp_route() -> None:
    svc = _service()
    quote = _issue(svc, valid_from=date(2026, 1, 1), valid_until=date(2026, 12, 31))
    assert quote.routed_to_erp_instance_id == "conn_odoo_us"

    svc.set_erp_route(quote.subsidiary_id, "conn_odoo_eu")
    assert svc.get_erp_route(quote.subsidiary_id) == "conn_odoo_eu"
    assert quote.routed_to_erp_instance_id == "conn_odoo_us"


def test_one_odoo_belongs_to_one_subsidiary() -> None:
    svc = _service()
    company = svc.create_subsidiary(name="Dist", country="US", language="en")
    other = svc.create_subsidiary(name="Other", country="DE", language="de")
    svc.set_erp_route(company.subsidiary_id, "conn_odoo", "1")

    assert svc.find_subsidiary("conn_odoo", "1") == company.subsidiary_id
    with pytest.raises(ValueError, match="already belongs"):
        svc.set_erp_route(other.subsidiary_id, "conn_odoo", "2")


def test_erp_instance_owner_reports_who_owns_it_or_none() -> None:
    svc = _service()
    company = svc.create_subsidiary(name="Dist", country="US", language="en")
    assert svc.erp_instance_owner("conn_odoo") is None
    svc.set_erp_route(company.subsidiary_id, "conn_odoo", "1")
    assert svc.erp_instance_owner("conn_odoo") == company.subsidiary_id


def test_require_valid_quote_rejects_missing_or_unusable_quotes() -> None:
    svc = _service()
    quote = _issue(svc, valid_from=date(2026, 1, 1), valid_until=date(2026, 12, 31))

    assert svc.require_valid_quote(quote.quote_id, on=date(2026, 6, 1)) is quote
    with pytest.raises(QuoteNotFound):
        svc.require_valid_quote("qot_missing", on=date(2026, 6, 1))
    with pytest.raises(QuoteNotValid):
        svc.require_valid_quote(quote.quote_id, on=date(2027, 1, 1))  # outside the window

    svc.mark_accepted(quote.quote_id)
    with pytest.raises(QuoteNotValid):
        svc.require_valid_quote(quote.quote_id, on=date(2026, 6, 1))  # already used


def test_issue_quote_refuses_a_paused_reseller() -> None:
    """BE-23: pausing a reseller blocks new business, not just a cosmetic label."""
    resellers = InMemoryResellerRepository()
    resellers.upsert(TenantId("tnt_a"), "Acme Reseller")
    reseller = resellers.get(TenantId("tnt_a"))
    assert reseller is not None
    reseller.status = "paused"
    resellers.update(reseller)
    svc = _service(resellers=resellers)
    company = svc.create_subsidiary(name="Dist", country="US", language="en")
    svc.set_erp_route(company.subsidiary_id, "conn_odoo_us")

    with pytest.raises(ResellerPaused):
        svc.issue_quote(
            tenant_id=TenantId("tnt_a"),
            subsidiary_id=company.subsidiary_id,
            end_customer=EndCustomer(name="x", ship_to="y"),
            currency="USD",
            valid_from=date(2026, 1, 1),
            valid_until=date(2026, 12, 31),
            lines=[QuoteLine(product_key="ANVIL", unit_price=Money(Decimal("10"), "USD"))],
        )


def test_issue_quote_allows_an_active_or_unregistered_reseller() -> None:
    """No reseller row at all (never registered through a binding/rename) is treated the
    same as "active" — this check must not become a second way to be refused that an
    unrelated reseller record doesn't even exist for."""
    resellers = InMemoryResellerRepository()
    svc = _service(resellers=resellers)
    quote = _issue(svc, valid_from=date(2026, 1, 1), valid_until=date(2026, 12, 31))
    assert quote.status is QuoteStatus.ISSUED


def test_require_valid_quote_refuses_once_the_reseller_is_paused() -> None:
    """BE-23: `submitOrder` goes through `require_valid_quote` — a quote issued while the
    reseller was active still can't be ordered against once they're paused."""
    resellers = InMemoryResellerRepository()
    resellers.upsert(TenantId("tnt_a"), "Acme Reseller")
    svc = _service(resellers=resellers)
    quote = _issue(svc, valid_from=date(2026, 1, 1), valid_until=date(2026, 12, 31))

    reseller = resellers.get(TenantId("tnt_a"))
    assert reseller is not None
    reseller.status = "paused"
    resellers.update(reseller)

    with pytest.raises(ResellerPaused):
        svc.require_valid_quote(quote.quote_id, on=date(2026, 6, 1))


def test_render_quote_email_includes_quote_id_lines_and_window() -> None:
    """BE-14's quote-out: the quote id must appear prominently (PO-in asks resellers to
    reference it), and every line's product/price/uom shows up."""
    svc = _service()
    quote = _issue(svc, valid_from=date(2026, 1, 1), valid_until=date(2026, 12, 31))

    subject, body = svc.render_quote_email(quote)

    assert quote.quote_id in subject
    assert quote.quote_id in body
    assert "ANVIL" in body
    assert "10.00 USD" in body
    assert "2026-01-01" in body and "2026-12-31" in body
    assert "Downstream" in body
