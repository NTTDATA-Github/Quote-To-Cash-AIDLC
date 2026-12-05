"""KeycloakAdminClient: the service-account token must be cached across calls (not
refetched on every Admin REST request), and list_users must still assemble the right
users/roles when the per-user role lookups run concurrently.
"""

from __future__ import annotations

import pytest

from src.shared.identity.keycloak_admin import KeycloakAdminClient

_ISSUER = "https://keycloak.example/realms/o2c"


class _FakeResponse:
    def __init__(self, json_body: object, status_code: int = 200) -> None:
        self._json = json_body
        self.status_code = status_code
        self.headers: dict[str, str] = {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"status {self.status_code}")

    def json(self) -> object:
        return self._json


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> tuple[KeycloakAdminClient, list[str]]:
    calls: list[str] = []

    def fake_post(url: str, **kwargs: object) -> _FakeResponse:
        calls.append(f"POST {url}")
        return _FakeResponse({"access_token": "tok-1", "expires_in": 60})

    def fake_get(url: str, **kwargs: object) -> _FakeResponse:
        calls.append(f"GET {url}")
        if url.endswith("/users"):
            return _FakeResponse(
                [
                    {"id": "u1", "username": "integration1", "email": "i@example.com"},
                    {"id": "u2", "username": "orderops1", "email": "o@example.com"},
                    {"id": "svc", "username": "service-account-o2c-admin-api"},
                ]
            )
        if url.endswith("u1/role-mappings/realm"):
            return _FakeResponse([{"name": "INTEGRATION"}])
        if url.endswith("u2/role-mappings/realm"):
            return _FakeResponse([{"name": "ORDER_OPS"}])
        if url.endswith("svc/role-mappings/realm"):
            return _FakeResponse([])  # service account holds none of the back-office roles
        if url.endswith("u2/role-mappings/realm/available"):
            return _FakeResponse(
                [
                    {"id": "role-admin", "name": "ADMIN"},
                    {"id": "role-integration", "name": "INTEGRATION"},
                ]
            )
        raise AssertionError(f"unexpected GET {url}")

    def fake_request(method: str, url: str, **kwargs: object) -> _FakeResponse:
        calls.append(f"{method} {url}")
        return _FakeResponse(None)

    monkeypatch.setattr("httpx.post", fake_post)
    monkeypatch.setattr("httpx.get", fake_get)
    monkeypatch.setattr("httpx.request", fake_request)
    return (
        KeycloakAdminClient(issuer=_ISSUER, client_id="o2c-admin-api", client_secret="secret"),
        calls,
    )


def test_list_users_assembles_roles_and_drops_non_back_office_accounts(
    client: tuple[KeycloakAdminClient, list[str]],
) -> None:
    admin, _ = client
    users = admin.list_users()
    assert {u.username: u.role for u in users} == {
        "integration1": "INTEGRATION",
        "orderops1": "ORDER_OPS",
    }


def test_token_is_fetched_once_and_reused_across_calls(
    client: tuple[KeycloakAdminClient, list[str]],
) -> None:
    admin, calls = client
    admin.list_users()
    admin.list_users()
    post_calls = [c for c in calls if c.startswith("POST")]
    assert len(post_calls) == 1


def test_set_user_role_uses_the_per_user_available_list_not_roles_by_name(
    client: tuple[KeycloakAdminClient, list[str]],
) -> None:
    """The role-lookup must not call GET /roles/{name} - that needs `view-realm`, which
    this service account's Keycloak client role deliberately doesn't grant."""
    admin, calls = client
    admin.set_user_role("u2", "ADMIN")
    assert not any("/roles/ADMIN" in c for c in calls)
    assert any(c.endswith("u2/role-mappings/realm/available") for c in calls)
    assert any(c.startswith("DELETE") for c in calls)
    assert any(c.startswith("POST") and "role-mappings" in c for c in calls)
