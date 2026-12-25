"""In-memory connection_draft repository (tests + simple local runs)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..domain.models import ConnectionDraft


class InMemoryConnectionDraftRepository:
    def __init__(self) -> None:
        self._by_id: dict[str, ConnectionDraft] = {}

    def add(self, draft: ConnectionDraft) -> None:
        self._by_id[draft.draft_id] = draft

    def get(self, draft_id: str) -> ConnectionDraft | None:
        return self._by_id.get(draft_id)

    def update(self, draft: ConnectionDraft) -> None:
        self._by_id[draft.draft_id] = draft

    def remove(self, draft_id: str) -> None:
        self._by_id.pop(draft_id, None)
