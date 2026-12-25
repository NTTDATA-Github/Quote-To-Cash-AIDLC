"""Ports the connection_drafts module depends on (implemented by infrastructure)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from ..domain.models import ConnectionDraft


class ConnectionDraftRepository(Protocol):
    def add(self, draft: ConnectionDraft) -> None: ...
    def get(self, draft_id: str) -> ConnectionDraft | None: ...
    def update(self, draft: ConnectionDraft) -> None: ...
    def remove(self, draft_id: str) -> None: ...
