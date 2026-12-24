"""In-memory binding repository that enforces the uniqueness invariants."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..domain.models import BindingStatus, Reseller

if TYPE_CHECKING:
    from src.shared.types import BindingId, ErpInstanceId, TenantId

    from ..domain.models import TenantErpInstanceBinding


class InMemoryBindingRepository:
    def __init__(self) -> None:
        self._by_id: dict[BindingId, TenantErpInstanceBinding] = {}

    def add(self, binding: TenantErpInstanceBinding) -> None:
        self._by_id[binding.binding_id] = binding

    def get(self, binding_id: BindingId) -> TenantErpInstanceBinding | None:
        return self._by_id.get(binding_id)

    def update(self, binding: TenantErpInstanceBinding) -> None:
        self._by_id[binding.binding_id] = binding

    def find_by_tenant_and_erp_instance(
        self, tenant_id: TenantId, erp_instance_id: ErpInstanceId
    ) -> TenantErpInstanceBinding | None:
        return next(
            (
                b
                for b in self._by_id.values()
                if b.tenant_id == tenant_id
                and b.erp_instance_id == erp_instance_id
                and b.status is not BindingStatus.REMOVED
            ),
            None,
        )

    def find_by_erp_instance_and_customer(
        self, erp_instance_id: ErpInstanceId, erp_customer_id: str
    ) -> TenantErpInstanceBinding | None:
        return next(
            (
                b
                for b in self._by_id.values()
                if b.erp_instance_id == erp_instance_id
                and b.erp_customer_id == erp_customer_id
                and b.status is not BindingStatus.REMOVED
            ),
            None,
        )

    def list_all(self) -> list[TenantErpInstanceBinding]:
        return list(self._by_id.values())


class InMemoryResellerRepository:
    def __init__(self) -> None:
        self._by_tenant: dict[TenantId, Reseller] = {}

    def upsert(self, tenant_id: TenantId, name: str) -> None:
        existing = self._by_tenant.get(tenant_id)
        self._by_tenant[tenant_id] = Reseller(
            tenant_id=tenant_id,
            name=name,
            status=existing.status if existing else "active",
            contact_email=existing.contact_email if existing else None,
        )

    def get(self, tenant_id: TenantId) -> Reseller | None:
        return self._by_tenant.get(tenant_id)

    def list_all(self) -> list[Reseller]:
        return list(self._by_tenant.values())

    def update(self, reseller: Reseller) -> None:
        self._by_tenant[reseller.tenant_id] = reseller
