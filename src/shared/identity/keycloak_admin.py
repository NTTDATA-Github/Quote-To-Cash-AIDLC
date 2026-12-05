"""KeycloakAdminClient — calls Keycloak's own Admin REST API so the in-app User Settings
page can list/add/remove back-office users and set their role, instead of sending an
Administrator to a separate Keycloak login. Plain httpx, same pattern as the outbound
webhook sender and `HttpAdapterRunLauncher` - no Keycloak SDK.

Authenticates as the `o2c-admin-api` service account (client-credentials grant), which
`keycloak-realm-export.json` scopes to only `manage-users`/`view-users` on
`realm-management` - it can administer users, nothing else.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import httpx

# The three back-office roles (kept in sync with `keycloak-realm-export.json` and
# `src/api/graphql/context.py` by hand - duplicated, not imported, because `shared` sits
# below `api` in the layering the import-linter enforces).
BACK_OFFICE_ROLES = ("ADMIN", "INTEGRATION", "ORDER_OPS")


@dataclass(frozen=True)
class AdminUser:
    user_id: str
    username: str
    email: str
    first_name: str
    last_name: str
    role: str | None  # the one back-office role this user holds; None if somehow unset


class KeycloakAdminClient:
    def __init__(
        self, *, issuer: str, client_id: str, client_secret: str, timeout_seconds: float = 10.0
    ) -> None:
        # issuer is "https://<host>/realms/<realm>" (keycloak_issuer); the admin API lives
        # at "https://<host>/admin/realms/<realm>", same host, no extra realm setting needed.
        base = issuer.rstrip("/")
        host, realm = base.rsplit("/realms/", 1)
        self._admin_base = f"{host}/admin/realms/{realm}"
        self._token_url = f"{base}/protocol/openid-connect/token"
        self._client_id = client_id
        self._client_secret = client_secret
        self._timeout = timeout_seconds
        self._token_lock = threading.Lock()
        self._cached_token: str | None = None
        self._cached_token_expiry: float = 0.0

    def _headers(self) -> dict[str, str]:
        # Every Admin REST call on this machine measured ~2.3s round-trip (local Keycloak,
        # not this code) - the service-account token lives 60s server-side, so caching it
        # here turns "N calls => N token fetches" into one fetch per ~minute of use.
        with self._token_lock:
            now = time.monotonic()
            if self._cached_token is not None and now < self._cached_token_expiry:
                return {"Authorization": f"Bearer {self._cached_token}"}
            resp = httpx.post(
                self._token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                },
                timeout=self._timeout,
            )
            resp.raise_for_status()
            body = resp.json()
            self._cached_token = body["access_token"]
            # 10s safety margin so a borderline-expired token is never reused.
            self._cached_token_expiry = now + max(int(body.get("expires_in", 60)) - 10, 0)
            return {"Authorization": f"Bearer {self._cached_token}"}

    def list_users(self) -> list[AdminUser]:
        headers = self._headers()
        resp = httpx.get(f"{self._admin_base}/users", headers=headers, timeout=self._timeout)
        resp.raise_for_status()
        raw_users = resp.json()
        # One role-lookup call per user, fired concurrently - each is an independent GET
        # that only needs the token already fetched above, and serially these added ~2.3s
        # apiece (fine at team scale one at a time, slow enough in sequence that the User
        # Settings page looked hung). Still O(n) calls; batch by role if this ever covers
        # hundreds of accounts.
        with ThreadPoolExecutor(max_workers=min(len(raw_users), 8) or 1) as pool:
            roles = list(pool.map(lambda raw: self._role_of(raw["id"], headers=headers), raw_users))
        users = []
        for raw, role in zip(raw_users, roles, strict=False):
            if role is None:
                continue  # not a back-office account (e.g. the admin-api service account itself)
            users.append(
                AdminUser(
                    user_id=raw["id"],
                    username=raw["username"],
                    email=raw.get("email", ""),
                    first_name=raw.get("firstName", ""),
                    last_name=raw.get("lastName", ""),
                    role=role,
                )
            )
        return users

    def create_user(
        self,
        *,
        username: str,
        email: str,
        first_name: str,
        last_name: str,
        password: str,
        role: str,
    ) -> AdminUser:
        if role not in BACK_OFFICE_ROLES:
            raise ValueError(f"unknown role '{role}'")
        headers = self._headers()
        resp = httpx.post(
            f"{self._admin_base}/users",
            headers=headers,
            json={
                "username": username,
                "email": email,
                "firstName": first_name,
                "lastName": last_name,
                "enabled": True,
                "emailVerified": True,
                "credentials": [{"type": "password", "value": password, "temporary": False}],
            },
            timeout=self._timeout,
        )
        resp.raise_for_status()
        user_id = resp.headers["Location"].rsplit("/", 1)[
            -1
        ]  # Keycloak returns 201 + Location, no body
        self._set_role(user_id, role, headers=headers)
        return AdminUser(
            user_id=user_id,
            username=username,
            email=email,
            first_name=first_name,
            last_name=last_name,
            role=role,
        )

    def remove_user(self, user_id: str) -> None:
        resp = httpx.delete(
            f"{self._admin_base}/users/{user_id}", headers=self._headers(), timeout=self._timeout
        )
        resp.raise_for_status()

    def set_user_role(self, user_id: str, role: str) -> None:
        if role not in BACK_OFFICE_ROLES:
            raise ValueError(f"unknown role '{role}'")
        self._set_role(user_id, role, headers=self._headers())

    def _role_of(self, user_id: str, *, headers: dict[str, str]) -> str | None:
        resp = httpx.get(
            f"{self._admin_base}/users/{user_id}/role-mappings/realm",
            headers=headers,
            timeout=self._timeout,
        )
        resp.raise_for_status()
        held = {r["name"] for r in resp.json()}
        return next((r for r in BACK_OFFICE_ROLES if r in held), None)

    def _set_role(self, user_id: str, role: str, *, headers: dict[str, str]) -> None:
        """Realm roles are assigned/removed by {id, name} pairs, looked up by name. A user
        holds exactly one back-office role through this client - any other one is removed
        first, since nothing in the product distinguishes a multi-role back-office account."""
        mappings_url = f"{self._admin_base}/users/{user_id}/role-mappings/realm"
        current = httpx.get(mappings_url, headers=headers, timeout=self._timeout)
        current.raise_for_status()
        held = [r for r in current.json() if r["name"] in BACK_OFFICE_ROLES]
        if held:
            resp = httpx.request(
                "DELETE", mappings_url, headers=headers, json=held, timeout=self._timeout
            )
            resp.raise_for_status()
        # Not GET /roles/{name}: that needs the `view-realm` realm-management role, which
        # this service account deliberately doesn't have (manage-users/view-users only).
        # The per-user "available" list returns the same role representation and only
        # needs the permissions we already hold. `role` is always in it here - it was
        # just removed above if it was held, and otherwise was never held.
        available = httpx.get(f"{mappings_url}/available", headers=headers, timeout=self._timeout)
        available.raise_for_status()
        role_repr = next(r for r in available.json() if r["name"] == role)
        add = httpx.post(mappings_url, headers=headers, json=[role_repr], timeout=self._timeout)
        add.raise_for_status()
