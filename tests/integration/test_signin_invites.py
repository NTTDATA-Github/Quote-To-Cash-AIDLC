"""BE-19: an operator emails a teammate a time-limited, single-use link
(`sendSignInInvite`, operator GraphQL) to finish signing in to an in-progress
connection; the teammate completes it on a plain, unauthenticated HTML page this
backend serves directly (`src.api.http.signin_invites`) — no operator account needed.

Lives under tests/ (not under src/), same reason as `test_be14_email_graphql.py`:
imports the api host layer, which the import-linter layered contract forbids module
code from doing.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

pytest.importorskip("httpx")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from src.api.graphql.context import GraphQLContext  # noqa: E402
from src.api.graphql.operator.schema import build_operator_schema  # noqa: E402
from src.api.http import signin_invites  # noqa: E402
from src.composition import Container, build_container  # noqa: E402
from src.modules.reference.erp_instances.application.service import ErpInstanceService  # noqa: E402
from src.shared.config import Settings, get_settings  # noqa: E402

if TYPE_CHECKING:
    from src.modules.reference.erp_instances.domain.models import ErpInstance

_SCHEMA = build_operator_schema()
_LINK_RE = re.compile(r"http://testserver/sign-in-invites/(\S+)/(\S+)")


class _FakeEmailSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))


def _settings() -> Settings:
    return replace(
        get_settings(),
        profile="memory",
        erp_adapter_mode="stub",
        worker_roles=frozenset(),
        mapping_llm_provider=None,
        public_base_url="http://testserver",
    )


def _context(container: Container, username: str = "jamie") -> GraphQLContext:
    return GraphQLContext(
        container=container, tenant_id="tnt_demo", roles=("ADMIN", "INTEGRATION"), username=username
    )


def _not_yet_live(container: Container) -> ErpInstance:
    service = ErpInstanceService(
        container.erp_instances, container.facts, container.secrets, container.erp_probe
    )
    return service.register(
        erp_type="ODOO",
        label="Odoo EU-1",
        base_url="http://odoo:8069",
        credentials={"database": "odoo", "username": "admin"},
        secret=None,
    )


def _link(sender: _FakeEmailSender) -> tuple[str, str, str]:
    """Returns (invite_id, token, full_link) from the one email sent."""
    [email] = sender.sent
    match = _LINK_RE.search(email[2])
    assert match, f"no sign-in link found in email body: {email[2]!r}"
    return match.group(1), match.group(2), match.group(0)


def test_send_sign_in_invite_emails_a_working_link() -> None:
    container = build_container(_settings())
    sender = _FakeEmailSender()
    container.email_sender = sender
    connection = _not_yet_live(container)
    ctx = _context(container)

    result = _SCHEMA.execute_sync(
        """
        mutation($id: String!, $email: String!) {
          sendSignInInvite(erpInstanceId: $id, email: $email) { email expiresAt }
        }
        """,
        variable_values={"id": str(connection.erp_instance_id), "email": "alex@example.com"},
        context_value=ctx,
    )
    assert not result.errors, result.errors
    assert result.data["sendSignInInvite"]["email"] == "alex@example.com"
    invite_id, token, _link_text = _link(sender)
    assert invite_id and token


def test_send_sign_in_invite_refuses_a_connection_already_live() -> None:
    container = build_container(_settings())
    sender = _FakeEmailSender()
    container.email_sender = sender
    service = ErpInstanceService(
        container.erp_instances, container.facts, container.secrets, container.erp_probe
    )
    live = service.register(
        erp_type="ODOO",
        label="Odoo EU-1",
        base_url="http://odoo:8069",
        credentials={"database": "odoo", "username": "admin"},
        secret="already-set",
    )
    ctx = _context(container)

    result = _SCHEMA.execute_sync(
        """
        mutation($id: String!, $email: String!) {
          sendSignInInvite(erpInstanceId: $id, email: $email) { email }
        }
        """,
        variable_values={"id": str(live.erp_instance_id), "email": "alex@example.com"},
        context_value=ctx,
    )
    assert result.errors
    assert "already signed in" in result.errors[0].message
    assert sender.sent == []


def _http_app(container: Container) -> TestClient:
    app = FastAPI()
    app.state.container = container
    app.include_router(signin_invites.router)
    return TestClient(app)


def test_the_invited_teammate_completes_sign_in_without_an_operator_account() -> None:
    container = build_container(_settings())
    sender = _FakeEmailSender()
    container.email_sender = sender
    connection = _not_yet_live(container)
    ctx = _context(container)
    _SCHEMA.execute_sync(
        """
        mutation($id: String!, $email: String!) {
          sendSignInInvite(erpInstanceId: $id, email: $email) { email }
        }
        """,
        variable_values={"id": str(connection.erp_instance_id), "email": "alex@example.com"},
        context_value=ctx,
    )
    invite_id, token, _link_text = _link(sender)
    client = _http_app(container)

    page = client.get(f"/sign-in-invites/{invite_id}/{token}")
    assert page.status_code == 200
    assert "Finish signing in" in page.text

    done = client.post(
        f"/sign-in-invites/{invite_id}/{token}", data={"secret": "the-real-password"}
    )
    assert done.status_code == 200
    assert "Signed in" in done.text
    assert "Odoo EU-1" in done.text

    updated = container.erp_instances.get(connection.erp_instance_id)
    assert updated is not None
    assert updated.is_live


def test_a_sign_in_invite_link_cannot_be_used_twice() -> None:
    container = build_container(_settings())
    sender = _FakeEmailSender()
    container.email_sender = sender
    connection = _not_yet_live(container)
    ctx = _context(container)
    _SCHEMA.execute_sync(
        """
        mutation($id: String!, $email: String!) {
          sendSignInInvite(erpInstanceId: $id, email: $email) { email }
        }
        """,
        variable_values={"id": str(connection.erp_instance_id), "email": "alex@example.com"},
        context_value=ctx,
    )
    invite_id, token, _link_text = _link(sender)
    client = _http_app(container)

    first = client.post(f"/sign-in-invites/{invite_id}/{token}", data={"secret": "first-secret"})
    assert "Signed in" in first.text

    second = client.post(f"/sign-in-invites/{invite_id}/{token}", data={"secret": "second-secret"})
    assert second.status_code == 200
    assert "already used" in second.text


def test_an_unknown_or_tampered_sign_in_link_shows_a_generic_error() -> None:
    container = build_container(_settings())
    client = _http_app(container)

    page = client.get("/sign-in-invites/sii_missing/not-a-real-token")
    assert page.status_code == 200
    assert "doesn" in page.text

    post = client.post(
        "/sign-in-invites/sii_missing/not-a-real-token", data={"secret": "whatever"}
    )
    assert post.status_code == 200
    assert "doesn" in post.text
