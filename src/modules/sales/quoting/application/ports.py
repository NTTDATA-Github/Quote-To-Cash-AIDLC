"""Ports for the quoting module."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from src.shared.llm.client import (
    DocumentLlmClient as DocumentLlmClient,  # re-exported for this module
)

if TYPE_CHECKING:
    from src.shared.types import TenantId

    from ..domain.models import Quote, Subsidiary


class QuoteRepository(Protocol):
    def add(self, quote: Quote) -> None: ...
    def update(self, quote: Quote) -> None: ...
    def get(self, quote_id: str) -> Quote | None: ...
    def list_by_tenant(self, tenant_id: TenantId) -> list[Quote]: ...
    def list_all(self) -> list[Quote]: ...


class SubsidiaryRepository(Protocol):
    def add(self, company: Subsidiary) -> None: ...
    def get(self, subsidiary_id: str) -> Subsidiary | None: ...
    def remove(self, subsidiary_id: str) -> None: ...
    def list_all(self) -> list[Subsidiary]: ...


class ResellerStatusReader(Protocol):
    """Only `.get(tenant_id).status` is used (BE-23) — kept this narrow so quoting
    doesn't need to import tenancy's `ResellerRepository` directly."""

    def get(self, tenant_id: TenantId) -> object | None: ...  # duck-typed: .status


class SubsidiaryRouteRepository(Protocol):
    """One subsidiary uses one erp_instance, and one erp_instance belongs to one subsidiary."""

    def set_route(
        self, subsidiary_id: str, erp_instance_id: str, erp_company_id: str = ""
    ) -> None: ...
    def get_route(self, subsidiary_id: str) -> str | None: ...
    def get_company_id(self, subsidiary_id: str) -> str: ...
    def find_by_erp_instance(self, erp_instance_id: str) -> str | None: ...
    def find_subsidiary(self, erp_instance_id: str, erp_company_id: str) -> str | None: ...
