"""In-memory sign-in invite repository — the memory composition profile, and unit tests."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..domain.models import SignInInvite


class InMemorySignInInviteRepository:
    def __init__(self) -> None:
        self._rows: dict[str, SignInInvite] = {}

    def add(self, invite: SignInInvite) -> None:
        self._rows[invite.invite_id] = invite

    def get(self, invite_id: str) -> SignInInvite | None:
        return self._rows.get(invite_id)

    def mark_used(self, invite_id: str, used_at: str) -> None:
        row = self._rows.get(invite_id)
        if row is not None:
            self._rows[invite_id] = replace(row, used_at=used_at)
