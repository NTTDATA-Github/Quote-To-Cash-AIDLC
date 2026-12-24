"""Tenancy domain model: the tenant↔erp_instance binding."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.shared.types import BindingId, ErpInstanceId, TenantId


class BindingStatus(str, Enum):
    TO_VERIFY = "TO_VERIFY"
    VERIFIED = "VERIFIED"
    REMOVED = "REMOVED"


@dataclass
class TenantErpInstanceBinding:
    """Maps a reseller to their customer record inside one ERP erp_instance.

    `erp_customer_id` is operator-only (never exposed to resellers, FR-19).
    """

    binding_id: BindingId
    tenant_id: TenantId
    erp_instance_id: ErpInstanceId
    erp_customer_id: str
    status: BindingStatus = BindingStatus.TO_VERIFY

    @property
    def is_verified(self) -> bool:
        return self.status is BindingStatus.VERIFIED


@dataclass
class Reseller:
    """Display name for a tenant_id (business-facing). `tenant_id` stays the stable,
    opaque partition key used everywhere else (RLS, the tenant_id claim, webhook
    URLs) — this is purely the human-readable label the UI shows instead, the same role
    `Subsidiary.name` plays for the operator's own side.

    `status` is "active" or "paused" (BE-10) — nothing but `pause_reseller`/
    `resume_reseller` sets it; `contact_email` is BE-14's dependency, settable on its own."""

    tenant_id: TenantId
    name: str
    status: str = "active"
    contact_email: str | None = None
