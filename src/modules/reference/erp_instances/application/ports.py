"""Ports the erp_instances module depends on (implemented by infrastructure)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from src.shared.erp_probe import ProbeSample
    from src.shared.types import ErpInstanceId

    from ..domain.models import ErpInstance


class ErpInstanceRepository(Protocol):
    def add(self, erp_instance: ErpInstance) -> None: ...
    def get(self, erp_instance_id: ErpInstanceId) -> ErpInstance | None: ...
    def update(self, erp_instance: ErpInstance) -> None: ...
    def remove(self, erp_instance_id: ErpInstanceId) -> None: ...
    def list_active(self) -> list[ErpInstance]: ...
    def list_all(self) -> list[ErpInstance]: ...


class NativeConnectionProbe(Protocol):
    """A real, per-erp_type auth check for an ERP whose real auth the generic
    `AuthConfig`-based probe strategies can't produce — NetSuite's per-request OAuth1
    signature, see `erp_catalog.py`'s NETSUITE spec (`auth_type="NONE"` there is honest,
    not a placeholder). Returns `None` when this `erp_type` has no native check, so the
    caller falls back to the generic probe."""

    def __call__(
        self, erp_type: str, base_url: str, credentials: dict[str, str], secret: str
    ) -> ProbeSample | None: ...
