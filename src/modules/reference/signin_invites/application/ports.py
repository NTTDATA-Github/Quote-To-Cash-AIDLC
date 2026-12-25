"""Ports for the sign-in invites module."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from ..domain.models import SignInInvite


class SignInInviteRepository(Protocol):
    def add(self, invite: SignInInvite) -> None: ...
    def get(self, invite_id: str) -> SignInInvite | None: ...
    def mark_used(self, invite_id: str, used_at: str) -> None:
        """Only ever moves `used_at` from `None` to a real timestamp — never clears it.
        Called exactly once per successful redemption, after every other check on the
        invite already passed."""
        ...
