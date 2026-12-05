"""Ports the erp_instances module depends on (implemented by infrastructure)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from src.shared.types import ErpInstanceId

    from ..domain.models import ErpInstance


class ErpInstanceRepository(Protocol):
    def add(self, erp_instance: ErpInstance) -> None: ...
    def get(self, erp_instance_id: ErpInstanceId) -> ErpInstance | None: ...
    def update(self, erp_instance: ErpInstance) -> None: ...
    def list_active(self) -> list[ErpInstance]: ...
    def list_all(self) -> list[ErpInstance]: ...
