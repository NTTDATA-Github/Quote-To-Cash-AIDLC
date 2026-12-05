"""Ports the ordering application depends on (implemented by other modules' adapters).

Kept as narrow queries so ordering never imports catalog/tenancy internals directly.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from src.shared.types import ErpInstanceId, TenantId


class BindingQuery(Protocol):
    def is_bound(self, tenant_id: TenantId, erp_instance_id: ErpInstanceId) -> bool: ...
