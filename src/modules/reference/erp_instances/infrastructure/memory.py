"""In-memory erp_instance repository (tests + simple local runs)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.shared.types import ErpInstanceId

    from ..domain.models import CheckKind, ConnectionCheck, ErpInstance


class InMemoryErpInstanceRepository:
    """Stores the real `ErpInstance` object, so every BE-12 field (checks, secret_info,
    environment, ...) round-trips unchanged — nothing here to keep in sync with the model."""

    def __init__(self) -> None:
        self._by_id: dict[ErpInstanceId, ErpInstance] = {}

    def add(self, erp_instance: ErpInstance) -> None:
        self._by_id[erp_instance.erp_instance_id] = erp_instance

    def get(self, erp_instance_id: ErpInstanceId) -> ErpInstance | None:
        return self._by_id.get(erp_instance_id)

    def update(self, erp_instance: ErpInstance) -> None:
        self._by_id[erp_instance.erp_instance_id] = erp_instance

    def update_checks(
        self, erp_instance_id: ErpInstanceId, patch: dict[CheckKind, ConnectionCheck]
    ) -> None:
        erp_instance = self._by_id.get(erp_instance_id)
        if erp_instance is not None:
            erp_instance.checks = {**erp_instance.checks, **patch}

    def increment_in_use(self, erp_instance_id: ErpInstanceId) -> None:
        erp_instance = self._by_id.get(erp_instance_id)
        if erp_instance is not None:
            erp_instance.in_use_requests += 1

    def decrement_in_use(self, erp_instance_id: ErpInstanceId) -> None:
        erp_instance = self._by_id.get(erp_instance_id)
        if erp_instance is not None:
            erp_instance.in_use_requests = max(0, erp_instance.in_use_requests - 1)

    def remove(self, erp_instance_id: ErpInstanceId) -> None:
        self._by_id.pop(erp_instance_id, None)

    def list_active(self) -> list[ErpInstance]:
        return [c for c in self._by_id.values() if c.is_active]

    def list_all(self) -> list[ErpInstance]:
        return list(self._by_id.values())
