"""Sign-in invite domain errors. All three map to the same generic "this link no longer
works" message at the HTTP edge — which one occurred is for logs, not for an
unauthenticated caller trying tokens to probe state."""

from __future__ import annotations


class SignInInviteNotFound(Exception):
    """No such invite, or the presented token doesn't match its stored hash — the two
    are deliberately indistinguishable to a caller (never confirm an invite id is real
    to someone who doesn't already have its token)."""

    def __init__(self, invite_id: str) -> None:
        super().__init__(f"sign-in invite '{invite_id}' not found")
        self.invite_id = invite_id


class SignInInviteExpired(Exception):
    def __init__(self, invite_id: str) -> None:
        super().__init__(f"sign-in invite '{invite_id}' has expired")
        self.invite_id = invite_id


class SignInInviteAlreadyUsed(Exception):
    def __init__(self, invite_id: str) -> None:
        super().__init__(f"sign-in invite '{invite_id}' was already used")
        self.invite_id = invite_id
