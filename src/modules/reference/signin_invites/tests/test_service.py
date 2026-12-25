from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest

from src.modules.reference.erp_instances.application.service import ErpInstanceService
from src.modules.reference.erp_instances.infrastructure.memory import InMemoryErpInstanceRepository
from src.modules.reference.signin_invites.application.service import SignInInviteService
from src.modules.reference.signin_invites.domain.errors import (
    SignInInviteAlreadyUsed,
    SignInInviteExpired,
    SignInInviteNotFound,
)
from src.modules.reference.signin_invites.infrastructure.memory import (
    InMemorySignInInviteRepository,
)
from src.shared.erp_probe import StubErpProbe
from src.shared.messaging.facts import CollectingFactPublisher
from src.shared.secrets import EnvSecretStore

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.modules.reference.erp_instances.domain.models import ErpInstance

_LINK_RE = re.compile(r"http://testserver/sign-in-invites/(\S+)/(\S+)")


class RecordingEmailSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))


def _erp_instances() -> ErpInstanceService:
    return ErpInstanceService(
        InMemoryErpInstanceRepository(), CollectingFactPublisher(), EnvSecretStore(), StubErpProbe()
    )


def _not_yet_live(erp_instances: ErpInstanceService) -> ErpInstance:
    return erp_instances.register(
        erp_type="ODOO",
        label="Odoo EU-1",
        base_url="http://odoo:8069",
        credentials={"database": "odoo", "username": "admin"},
        secret=None,
    )


def _service(
    erp_instances: ErpInstanceService | None = None,
    email_sender: RecordingEmailSender | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> tuple[SignInInviteService, RecordingEmailSender]:
    sender = email_sender or RecordingEmailSender()
    svc = SignInInviteService(
        InMemorySignInInviteRepository(),
        erp_instances or _erp_instances(),
        sender,
        "http://testserver",
        clock=clock,
    )
    return svc, sender


def _link_parts(body: str) -> tuple[str, str]:
    match = _LINK_RE.search(body)
    assert match, f"no sign-in link found in email body: {body!r}"
    return match.group(1), match.group(2)


def test_invite_emails_a_link_tied_to_the_erp_instance_and_expires_in_72_hours() -> None:
    erp_instances = _erp_instances()
    connection = _not_yet_live(erp_instances)
    svc, sender = _service(erp_instances)

    invite = svc.invite(connection.erp_instance_id, "alex@example.com", invited_by="jamie")

    assert invite.erp_instance_id == str(connection.erp_instance_id)
    assert invite.used_at is None
    [email] = sender.sent
    to, subject, body = email
    assert to == "alex@example.com"
    assert "Odoo EU-1" in subject
    assert "jamie" in body
    expires_in = datetime.fromisoformat(invite.expires_at) - datetime.fromisoformat(
        invite.created_at
    )
    assert expires_in == timedelta(hours=72)


def test_invite_refuses_a_connection_that_is_already_live() -> None:
    erp_instances = _erp_instances()
    live = erp_instances.register(
        erp_type="ODOO",
        label="Odoo EU-1",
        base_url="http://odoo:8069",
        credentials={"database": "odoo", "username": "admin"},
        secret="already-set",
    )
    svc, _ = _service(erp_instances)

    with pytest.raises(ValueError, match="already signed in"):
        svc.invite(live.erp_instance_id, "alex@example.com", invited_by="jamie")


def test_invite_refuses_an_unknown_erp_instance() -> None:
    svc, _ = _service()
    with pytest.raises(ValueError, match="not found"):
        svc.invite("inst_missing", "alex@example.com", invited_by="jamie")  # type: ignore[arg-type]


def test_redeem_sets_the_secret_and_makes_the_connection_live() -> None:
    erp_instances = _erp_instances()
    connection = _not_yet_live(erp_instances)
    assert not connection.is_live
    svc, sender = _service(erp_instances)
    svc.invite(connection.erp_instance_id, "alex@example.com", invited_by="jamie")
    invite_id, token = _link_parts(sender.sent[0][2])

    updated = svc.redeem(invite_id, token, "the-real-password", completed_by="alex")

    assert updated.is_live
    assert updated.secret_info is not None
    assert updated.secret_info.saved_by == "alex"


def test_redeem_is_single_use() -> None:
    erp_instances = _erp_instances()
    connection = _not_yet_live(erp_instances)
    svc, sender = _service(erp_instances)
    svc.invite(connection.erp_instance_id, "alex@example.com", invited_by="jamie")
    invite_id, token = _link_parts(sender.sent[0][2])

    svc.redeem(invite_id, token, "first-secret")
    with pytest.raises(SignInInviteAlreadyUsed):
        svc.redeem(invite_id, token, "second-secret")


def test_redeem_refuses_an_expired_invite() -> None:
    erp_instances = _erp_instances()
    connection = _not_yet_live(erp_instances)
    clock = {"now": datetime.now(UTC)}
    svc, sender = _service(erp_instances, clock=lambda: clock["now"])
    svc.invite(connection.erp_instance_id, "alex@example.com", invited_by="jamie")
    invite_id, token = _link_parts(sender.sent[0][2])

    clock["now"] = clock["now"] + timedelta(hours=73)
    with pytest.raises(SignInInviteExpired):
        svc.redeem(invite_id, token, "a-secret")


def test_redeem_refuses_a_wrong_token_or_unknown_invite() -> None:
    erp_instances = _erp_instances()
    connection = _not_yet_live(erp_instances)
    svc, sender = _service(erp_instances)
    svc.invite(connection.erp_instance_id, "alex@example.com", invited_by="jamie")
    invite_id, _token = _link_parts(sender.sent[0][2])

    with pytest.raises(SignInInviteNotFound):
        svc.redeem(invite_id, "wrong-token", "a-secret")
    with pytest.raises(SignInInviteNotFound):
        svc.redeem("sii_missing", "wrong-token", "a-secret")
