"""QuoteService — operator-authored quotes and subsidiaries (Q4=A, Q5=A).

The operator (distributor) issues a quote to a reseller; the reseller then places an
order against it. This service is the write side for both the subsidiary record and
quotes; price resolution for an order reads a quote through `QuoteRepository` directly
(see `ordering.application.order_service.QuoteDirectory`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.shared.types import TenantId, generate_id

from ..domain.errors import NoErpRouteConfigured, QuoteNotFound, QuoteNotValid, ResellerPaused
from ..domain.models import (
    EndCustomer,
    Quote,
    QuoteLine,
    QuoteStatus,
    Subsidiary,
)

if TYPE_CHECKING:
    from datetime import date

    from .ports import (
        QuoteRepository,
        ResellerStatusReader,
        SubsidiaryRepository,
        SubsidiaryRouteRepository,
    )


class QuoteService:
    def __init__(
        self,
        quotes: QuoteRepository,
        companies: SubsidiaryRepository,
        routes: SubsidiaryRouteRepository,
        resellers: ResellerStatusReader | None = None,
    ) -> None:
        self._quotes = quotes
        self._companies = companies
        self._routes = routes
        # BE-23: optional (default None) so a caller that doesn't wire it gets no
        # enforcement, same as before this ticket — not a required dependency of this
        # service's core job.
        self._resellers = resellers

    def _reject_if_paused(self, tenant_id: TenantId) -> None:
        reseller = self._resellers.get(tenant_id) if self._resellers is not None else None
        if reseller is not None and getattr(reseller, "status", "active") == "paused":
            raise ResellerPaused(str(tenant_id))

    # --- subsidiary ---
    def create_subsidiary(
        self,
        *,
        name: str,
        country: str,
        language: str,
        time_zone: str = "",
        currency: str = "",
    ) -> Subsidiary:
        company = Subsidiary(
            subsidiary_id=generate_id("oc"),
            name=name,
            country=country,
            language=language,
            time_zone=time_zone,
            currency=currency,
        )
        self._companies.add(company)
        return company

    def get_subsidiary(self, subsidiary_id: str) -> Subsidiary | None:
        return self._companies.get(subsidiary_id)

    def list_subsidiaries(self) -> list[Subsidiary]:
        return self._companies.list_all()

    def rename_subsidiary(self, subsidiary_id: str, name: str) -> Subsidiary:
        """Cosmetic only, same reasoning as `ErpInstanceService.rename` — nothing keys
        off `name`; routing/bindings/orders all use `subsidiary_id`."""
        if not name.strip():
            raise ValueError("name must not be blank")
        company = self._companies.get(subsidiary_id)
        if company is None:
            raise ValueError(f"unknown subsidiary '{subsidiary_id}'")
        company.name = name
        self._companies.add(company)
        return company

    def remove_subsidiary(self, subsidiary_id: str) -> None:
        """Hard-removes a subsidiary. Refuses one that still has an active ERP route —
        the caller (the GraphQL resolver) is also expected to check for orders already
        placed under it, which this module has no port to ask about itself."""
        if self._companies.get(subsidiary_id) is None:
            raise ValueError(f"unknown subsidiary '{subsidiary_id}'")
        if self._routes.get_route(subsidiary_id) is not None:
            raise ValueError(
                f"subsidiary '{subsidiary_id}' still has an active ERP route — "
                "repoint it to another erp_instance first (there is no route-clearing "
                "mutation, only set_erp_route)"
            )
        self._companies.remove(subsidiary_id)

    # --- subsidiary -> ERP routing (Increment 7) ---
    def set_erp_route(
        self, subsidiary_id: str, erp_instance_id: str, erp_company_id: str = ""
    ) -> None:
        if self._companies.get(subsidiary_id) is None:
            raise ValueError(f"unknown subsidiary '{subsidiary_id}'")
        owner = self._routes.find_by_erp_instance(erp_instance_id)
        if owner is not None and owner != subsidiary_id:
            raise ValueError(
                f"erp_instance '{erp_instance_id}' already belongs to subsidiary '{owner}'"
            )
        self._routes.set_route(subsidiary_id, erp_instance_id, erp_company_id)

    def get_erp_route(self, subsidiary_id: str) -> str | None:
        return self._routes.get_route(subsidiary_id)

    def erp_instance_owner(self, erp_instance_id: str) -> str | None:
        """The subsidiary that already owns this erp_instance, if any — the same check
        `set_erp_route` itself makes, exposed for a caller (BE-01's `requestSubsidiaryMove`)
        that needs to validate a proposed move before it's approved, not just when it's
        applied."""
        return self._routes.find_by_erp_instance(erp_instance_id)

    def get_erp_company_id(self, subsidiary_id: str) -> str:
        return self._routes.get_company_id(subsidiary_id)

    def find_subsidiary(self, erp_instance_id: str, erp_company_id: str) -> str | None:
        return self._routes.find_subsidiary(erp_instance_id, erp_company_id)

    # --- quotes ---
    def issue_quote(
        self,
        *,
        tenant_id: TenantId,
        subsidiary_id: str,
        end_customer: EndCustomer,
        currency: str,
        valid_from: date,
        valid_until: date,
        lines: list[QuoteLine],
    ) -> Quote:
        if not lines:
            raise ValueError("a quote must have at least one line")
        if valid_until < valid_from:
            raise ValueError("valid_until must not precede valid_from")
        self._reject_if_paused(tenant_id)
        if self._companies.get(subsidiary_id) is None:
            raise ValueError(f"unknown subsidiary '{subsidiary_id}'")
        erp_instance_id = self._routes.get_route(subsidiary_id)
        if erp_instance_id is None:
            raise NoErpRouteConfigured(subsidiary_id)
        quote = Quote(
            quote_id=generate_id("qot"),
            tenant_id=tenant_id,
            subsidiary_id=subsidiary_id,
            end_customer=end_customer,
            currency=currency,
            valid_from=valid_from,
            valid_until=valid_until,
            routed_to_erp_instance_id=erp_instance_id,
            lines=list(lines),
            status=QuoteStatus.ISSUED,
        )
        self._quotes.add(quote)
        return quote

    def get_quote(self, quote_id: str) -> Quote | None:
        return self._quotes.get(quote_id)

    def require_valid_quote(self, quote_id: str, *, on: date) -> Quote:
        """The quote an order replies to, if it's still able to price one today (FR-B2).
        Raises rather than returning None/False so a caller can't skip the check. Also
        where `submitOrder` picks up BE-23's pause check — a quote issued while the
        reseller was active still can't be ordered against once they're paused."""
        quote = self.get_quote(quote_id)
        if quote is None:
            raise QuoteNotFound(quote_id)
        if not quote.is_valid_on(on):
            raise QuoteNotValid(quote_id)
        self._reject_if_paused(quote.tenant_id)
        return quote

    def list_quotes_for_tenant(self, tenant_id: TenantId) -> list[Quote]:
        return self._quotes.list_by_tenant(tenant_id)

    def list_quotes(self) -> list[Quote]:
        return self._quotes.list_all()

    def mark_accepted(self, quote_id: str) -> None:
        quote = self._quotes.get(quote_id)
        if quote is None or quote.status is QuoteStatus.ACCEPTED:
            return
        quote.status = QuoteStatus.ACCEPTED
        self._quotes.update(quote)

    def render_quote_email(self, quote: Quote) -> tuple[str, str]:
        """BE-14's quote-out: a plain-text summary, not a generated PDF (the ticket
        allows either; a summary needs no new PDF-rendering dependency). Puts the quote
        id in both the subject and the body, prominently, because PO-in matches an
        incoming PO back to a quote partly by asking the reseller to reference it."""
        subsidiary = self._companies.get(quote.subsidiary_id)
        issuer = subsidiary.name if subsidiary is not None else quote.subsidiary_id
        lines = "\n".join(
            f"- {line.name or line.product_key} ({line.product_key}): "
            f"{line.unit_price.amount} {line.unit_price.currency} / "
            f"{line.unit_of_measure or 'unit'}"
            for line in quote.lines
        )
        subject = f"Quote {quote.quote_id} from {issuer}"
        body = (
            f"Quote {quote.quote_id}, valid {quote.valid_from.isoformat()} to "
            f"{quote.valid_until.isoformat()}.\n\n"
            f"For: {quote.end_customer.name} ({quote.end_customer.ship_to})\n\n"
            f"{lines}\n\n"
            f"Please reference quote {quote.quote_id} on your purchase order when you "
            "place your order."
        )
        return subject, body
