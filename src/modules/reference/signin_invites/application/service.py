"""SignInInviteService (BE-19): lets an operator hand an in-progress ERP connection's
sign-in off to a teammate, by email, without giving them an operator account.

Reuses BE-14's existing `EmailSender` (the only email-sending capability in this
backend) rather than building a second path, and `ErpInstanceService.complete_sign_in`
for the one thing redeeming an invite actually does — set the connection's secret. The
token itself is never stored, only its hash (`hashlib.sha256`, compared with
`hmac.compare_digest` — the same constant-time discipline the inbound-webhook signature
checks already use); storing the hash means a compromise of this service's own storage
can't be replayed into a working invite.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets as secret_gen
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from src.shared.types import ErpInstanceId, generate_id

from ..domain.errors import SignInInviteAlreadyUsed, SignInInviteExpired, SignInInviteNotFound
from ..domain.models import SignInInvite

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.modules.reference.erp_instances.application.service import ErpInstanceService
    from src.modules.reference.erp_instances.domain.models import ErpInstance
    from src.shared.email.client import EmailSender

    from .ports import SignInInviteRepository

# Matches the Connect wizard's own fixture (`ui/src/data/connections/api.ts`'s
# `sendSignInInvite`) — kept in step so a real invite behaves the way the UI's mock
# already told an operator to expect, even while that wizard itself stays fixture-backed
# (BE-20's own precedent: wiring Connections to GraphQL is a separate frontend ticket).
DEFAULT_TTL = timedelta(hours=72)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class SignInInviteService:
    def __init__(
        self,
        repository: SignInInviteRepository,
        erp_instances: ErpInstanceService,
        email_sender: EmailSender,
        public_base_url: str,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        ttl: timedelta = DEFAULT_TTL,
    ) -> None:
        self._repository = repository
        self._erp_instances = erp_instances
        self._email_sender = email_sender
        self._public_base_url = public_base_url.rstrip("/")
        self._clock = clock
        self._ttl = ttl

    def invite(
        self, erp_instance_id: ErpInstanceId, email: str, *, invited_by: str
    ) -> SignInInvite:
        """Emails `email` a link that finishes signing in to `erp_instance_id` — refused
        for a connection that's already live (BE-12's own `is_live`): there's nothing
        left to hand off."""
        erp_instance = self._erp_instances.get(erp_instance_id)
        if erp_instance is None:
            raise ValueError(f"erp_instance '{erp_instance_id}' not found")
        if erp_instance.is_live:
            raise ValueError(
                f"'{erp_instance.label}' is already signed in — there's nothing to finish"
            )
        token = secret_gen.token_urlsafe(32)
        now = self._clock()
        invite = SignInInvite(
            invite_id=generate_id("sii"),
            erp_instance_id=str(erp_instance_id),
            email=email,
            token_hash=_hash(token),
            created_at=now.isoformat(),
            created_by=invited_by,
            expires_at=(now + self._ttl).isoformat(),
        )
        self._repository.add(invite)
        self._send(invite, token, erp_instance, invited_by)
        return invite

    def _send(
        self, invite: SignInInvite, token: str, erp_instance: ErpInstance, invited_by: str
    ) -> None:
        link = f"{self._public_base_url}/sign-in-invites/{invite.invite_id}/{token}"
        who = invited_by or "A teammate"
        body = (
            f'{who} asked you to finish signing in to the "{erp_instance.label}" ERP '
            f"connection.\n\n"
            f"Open this link and enter the connection's password or API key:\n{link}\n\n"
            f"This link expires {invite.expires_at} and can only be used once."
        )
        self._email_sender.send(invite.email, f"Finish signing in to {erp_instance.label}", body)

    def peek(self, invite_id: str, token: str) -> SignInInvite:
        """Validates a link is still good without redeeming it — side-effect-free, so the
        invite page itself can be loaded (a `GET`) any number of times before the
        teammate actually submits the form."""
        invite = self._repository.get(invite_id)
        if invite is None or not hmac.compare_digest(invite.token_hash, _hash(token)):
            raise SignInInviteNotFound(invite_id)
        if invite.used_at is not None:
            raise SignInInviteAlreadyUsed(invite_id)
        if self._clock() >= datetime.fromisoformat(invite.expires_at):
            raise SignInInviteExpired(invite_id)
        return invite

    def redeem(
        self, invite_id: str, token: str, secret: str, *, completed_by: str = ""
    ) -> ErpInstance:
        """Sets the connection's secret and marks the invite used — in that order, so a
        failure setting the secret leaves the invite still usable for a retry, rather
        than silently burning it."""
        invite = self.peek(invite_id, token)
        erp_instance = self._erp_instances.complete_sign_in(
            ErpInstanceId(invite.erp_instance_id), secret, saved_by=completed_by or invite.email
        )
        self._repository.mark_used(invite_id, self._clock().isoformat())
        return erp_instance
