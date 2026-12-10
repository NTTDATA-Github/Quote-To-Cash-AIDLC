"""In-memory erp_instance repository (tests + simple local runs)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.shared.types import ErpInstanceId

    from ..domain.models import ErpInstance


class InMemoryErpInstanceRepository:
    def __init__(self) -> None:
        self._by_id: dict[ErpInstanceId, ErpInstance] = {}

    def add(self, erp_instance: ErpInstance) -> None:
        self._by_id[erp_instance.erp_instance_id] = erp_instance

    def get(self, erp_instance_id: ErpInstanceId) -> ErpInstance | None:
        return self._by_id.get(erp_instance_id)

    def update(self, erp_instance: ErpInstance) -> None:
        self._by_id[erp_instance.erp_instance_id] = erp_instance

    def remove(self, erp_instance_id: ErpInstanceId) -> None:
        self._by_id.pop(erp_instance_id, None)

    def list_active(self) -> list[ErpInstance]:
        return [c for c in self._by_id.values() if c.is_active]

    def list_all(self) -> list[ErpInstance]:
        return list(self._by_id.values())
