"""Quoting domain errors."""

from __future__ import annotations


class QuoteNotFound(Exception):
    """No quote on file for this id/reseller — an order cannot reply to a quote that
    isn't there (FR-B2)."""

    def __init__(self, quote_id: str) -> None:
        super().__init__(f"quote '{quote_id}' not found")
        self.quote_id = quote_id


class QuoteNotValid(Exception):
    """The quote exists but isn't ISSUED-and-in-window today, so its prices no longer
    hold (FR-B1)."""

    def __init__(self, quote_id: str) -> None:
        super().__init__(
            f"quote '{quote_id}' is not open for an order "
            "(expired, already used, or not yet issued)"
        )
        self.quote_id = quote_id


class PriceNotQuoted(Exception):
    """An ordered line has no matching priced line on the quote — refused (FR-B3)."""

    def __init__(self, product_key: str) -> None:
        super().__init__(f"no quoted price on file for '{product_key}'")
        self.product_key = product_key


class NoErpRouteConfigured(Exception):
    """The issuing subsidiary has no active ERP erp_instance to route to — a quote
    can't be issued until an operator sets one (Increment 7: routing is decided at
    quote-issue time, not derived from items at order time)."""

    def __init__(self, subsidiary_id: str) -> None:
        super().__init__(f"subsidiary '{subsidiary_id}' has no active ERP route")
        self.subsidiary_id = subsidiary_id


class ResellerPaused(Exception):
    """A paused reseller (`pauseReseller`) is refused new business (BE-23): no new quote
    can be issued to them, and no order can be placed against any of their quotes, until
    an operator resumes them. Orders already placed before the pause are unaffected —
    this blocks new work, not delivery of what's already in flight."""

    def __init__(self, tenant_id: str) -> None:
        super().__init__(f"reseller '{tenant_id}' is paused — resume it first")
        self.tenant_id = tenant_id
