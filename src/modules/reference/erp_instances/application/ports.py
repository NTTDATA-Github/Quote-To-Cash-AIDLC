"""Ports the erp_instances module depends on (implemented by infrastructure)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from src.shared.erp_probe import ProbeSample
    from src.shared.types import ErpInstanceId

    from ..domain.models import CheckKind, ConnectionCheck, ErpInstance


class ErpInstanceRepository(Protocol):
    def add(self, erp_instance: ErpInstance) -> None: ...
    def get(self, erp_instance_id: ErpInstanceId) -> ErpInstance | None: ...
    def update(self, erp_instance: ErpInstance) -> None: ...
    def remove(self, erp_instance_id: ErpInstanceId) -> None: ...
    def list_active(self) -> list[ErpInstance]: ...
    def list_all(self) -> list[ErpInstance]: ...
    def update_checks(
        self, erp_instance_id: ErpInstanceId, patch: dict[CheckKind, ConnectionCheck]
    ) -> None:
        """Merges `patch` onto whatever `checks` is stored right now — never a full
        replace (BE-12): `run_checks`/`record_check` hold a erp_instance fetched before a
        probe/delivery/reconcile that can take seconds, so writing back every field (or
        even all four checks) from that now-possibly-stale snapshot would silently revert
        a rename/pause/secret edit, or a `sending`/`reading` outcome recorded meanwhile, by
        something else. A real implementation does this as one atomic merge (Postgres:
        `checks || patch`), not read-then-write. Does nothing for a erp_instance that no
        longer exists (same "a late report about a removed erp_instance is not worth
        failing over" rule as `record_check` itself)."""
        ...
    def increment_in_use(self, erp_instance_id: ErpInstanceId) -> None:
        """One more real request to this connection just started (BE-20) — called from
        `ErpInstanceService.track_request`, never on its own. Does nothing for a
        erp_instance that no longer exists, same "a late report isn't worth failing over"
        rule as `update_checks`."""
        ...
    def decrement_in_use(self, erp_instance_id: ErpInstanceId) -> None:
        """The matching real request just finished (BE-20), always from the same
        `track_request`'s `finally`. Never goes below zero."""
        ...


class NativeConnectionProbe(Protocol):
    """A real, per-erp_type auth check for an ERP whose real auth the generic
    `AuthConfig`-based probe strategies can't produce — NetSuite's per-request OAuth1
    signature, see `erp_catalog.py`'s NETSUITE spec (`auth_type="NONE"` there is honest,
    not a placeholder). Returns `None` when this `erp_type` has no native check, so the
    caller falls back to the generic probe."""

    def __call__(
        self, erp_type: str, base_url: str, credentials: dict[str, str], secret: str
    ) -> ProbeSample | None: ...
