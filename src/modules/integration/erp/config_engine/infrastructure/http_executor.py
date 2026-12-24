"""Real network adapters for the engine's `HttpSender`/`JsonRpcSender` ports: stdlib-only
HTTP (like every hand-written adapter it replaces), signing whatever `auth_method` needs."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import TYPE_CHECKING, Any

from src.shared.erp_auth.strategies import apply_auth
from src.shared.erp_auth.types import AuthConfig, AuthType

from ..application.ports import ProfileHttpError, RawResponse, TransportError
from .oauth1 import oauth1_authorization_header

if TYPE_CHECKING:
    from src.modules.integration.erp.application.ports import ErpTarget

    from ..domain.models import AuthMethod

_AUTH_TYPE = {"NONE": AuthType.NONE, "BASIC": AuthType.BASIC, "BEARER_TOKEN": AuthType.BEARER_TOKEN}


class RestHttpSender:
    """A plain REST/OData HTTP call. `OAUTH2_CLIENT_CREDENTIALS` tokens are cached per
    (token_url, client_id) in-process, the same scope a hand-written adapter's own instance
    variable would have had."""

    def __init__(self) -> None:
        self._oauth2_cache: dict[tuple[str, str], tuple[str, float]] = {}

    def send(
        self,
        *,
        method: str,
        url: str,
        headers: dict[str, str],
        body: Any,
        timeout: float,
        target: ErpTarget,
        auth_method: AuthMethod,
    ) -> RawResponse:
        final_headers = {"Accept": "application/json", **headers}
        if body is not None:
            final_headers.setdefault("Content-Type", "application/json")
        try:
            final_headers.update(self._auth_headers(method, url, target, auth_method))
        except ValueError as exc:
            raise ProfileHttpError(str(exc), terminal=True) from exc
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            url, data=data, headers=final_headers, method=method.upper()
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
                parsed = json.loads(raw) if raw else None
                # Lowercase: a reverse proxy between us and the ERP may re-case header
                # names in transit; dict() over the raw headers would freeze whatever case
                # arrives on the wire (bit us in staging for NetSuite's Location header).
                return RawResponse(
                    response.status, {k.lower(): v for k, v in response.headers.items()}, parsed
                )
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            return RawResponse(
                exc.code, {k.lower(): v for k, v in (exc.headers or {}).items()}, _try_json(raw)
            )
        except TimeoutError as exc:
            raise TransportError(str(exc), kind="TIMEOUT") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise TransportError(str(exc), kind="CONNECTION") from exc

    def _auth_headers(
        self, method: str, url: str, target: ErpTarget, auth_method: AuthMethod
    ) -> dict[str, str]:
        if auth_method == "OAUTH1_HMAC_SHA256":
            return {"Authorization": self._oauth1_header(method, url, target)}
        if auth_method == "OAUTH2_CLIENT_CREDENTIALS":
            return {"Authorization": f"Bearer {self._oauth2_token(target)}"}
        config = AuthConfig(auth_type=_AUTH_TYPE[auth_method], params=dict(target.credentials))
        return apply_auth(config, target.secret or None).headers

    def _oauth1_header(self, method: str, url: str, target: ErpTarget) -> str:
        account_id = target.credentials.get("account_id", "")
        consumer_key = target.credentials.get("consumer_key", "")
        token_id = target.credentials.get("token_id", "")
        try:
            secret = json.loads(target.secret) if target.secret else {}
            consumer_secret = str(secret["consumer_secret"])
            token_secret = str(secret["token_secret"])
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise ProfileHttpError(
                "OAuth1 secret must be JSON with consumer_secret and token_secret", terminal=True
            ) from exc
        if not (account_id and consumer_key and token_id):
            raise ProfileHttpError(
                "OAuth1 credentials must include account_id, consumer_key and token_id",
                terminal=True,
            )
        return oauth1_authorization_header(
            method,
            url,
            account_id=account_id,
            consumer_key=consumer_key,
            token_id=token_id,
            consumer_secret=consumer_secret,
            token_secret=token_secret,
        )

    def _oauth2_token(self, target: ErpTarget) -> str:
        token_url = target.credentials.get("token_url", "")
        client_id = target.credentials.get("client_id", "")
        if not token_url or not client_id:
            raise ProfileHttpError(
                "OAuth2 client-credentials needs token_url and client_id", terminal=True
            )
        cache_key = (token_url, client_id)
        cached = self._oauth2_cache.get(cache_key)
        if cached and cached[1] > time.monotonic():
            return cached[0]
        body = (
            f"grant_type=client_credentials&client_id={client_id}" f"&client_secret={target.secret}"
        ).encode("ascii")
        request = urllib.request.Request(
            token_url,
            data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=10.0) as response:
                parsed = json.loads(response.read())
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise ProfileHttpError(f"OAuth2 token request failed: {exc}", terminal=False) from exc
        token = parsed.get("access_token")
        if not token:
            raise ProfileHttpError("OAuth2 token response had no access_token", terminal=True)
        expires_in = float(parsed.get("expires_in") or 300)
        self._oauth2_cache[cache_key] = (token, time.monotonic() + max(expires_in - 30, 0))
        return token


def _try_json(raw: bytes) -> Any:
    try:
        return json.loads(raw) if raw else None
    except (json.JSONDecodeError, ValueError):
        return None


class _AccessDenied(ProfileHttpError):
    """The uid used for this call was rejected — `OdooJsonRpcSender.call` retries it once
    with a fresh login. A `ProfileHttpError` subclass (not a bare signal) so that if the
    retry is *also* denied, it still surfaces as the terminal failure the old adapter
    would have raised, instead of an exception `engine_adapter` doesn't catch.

    `status_code=401` (BE-12): Odoo's JSON-RPC reports a bad login inside an HTTP 200
    envelope, with no real HTTP status to read — without a synthetic one here, the
    `sign_in` vs `reachable` check classification (which reads `status_code`) would
    never see an Odoo credential failure as anything but "unreachable"."""

    def __init__(self, message: str) -> None:
        super().__init__(message, terminal=True, status_code=401)


class OdooJsonRpcSender:
    """Odoo's JSON-RPC: authenticates to get a uid, cached per (base_url, database,
    username, secret) — the hand-written adapter authenticates once per port method and
    reuses that uid across every query inside it; caching here gets the same "don't
    re-login for every single call" behavior without the engine needing to know a submit
    spans several steps. `model=None` forces a fresh, uncached login (`test_connection`)."""

    def __init__(self) -> None:
        self._uid_cache: dict[tuple[str, str, str, str], int] = {}

    def call(
        self,
        *,
        target: ErpTarget,
        base_url: str,
        model: str | None,
        action: str | None,
        args: list[Any],
        timeout: float,
    ) -> Any:
        uid = self._authenticate(target, base_url, timeout, fresh=model is None)
        if model is None:
            return {"uid": uid}
        database = target.credentials.get("database", "")
        try:
            return self._jsonrpc(
                base_url,
                "object",
                "execute_kw",
                [database, uid, target.secret, model, action, *args],
                timeout,
            )
        except _AccessDenied:
            # A uid served from the cache can go stale (Odoo restarted, session store
            # cleared) — retry once with a fresh login. If that's ALSO denied,
            # `_AccessDenied` is itself a terminal `ProfileHttpError`, so it still
            # reaches `engine_adapter` as the terminal failure the old adapter would
            # have raised, not an uncaught exception.
            self._evict(target, base_url)
            uid = self._authenticate(target, base_url, timeout, fresh=True)
            return self._jsonrpc(
                base_url,
                "object",
                "execute_kw",
                [database, uid, target.secret, model, action, *args],
                timeout,
            )

    def _evict(self, target: ErpTarget, base_url: str) -> None:
        database = target.credentials.get("database", "")
        username = target.credentials.get("username", "")
        self._uid_cache.pop((base_url, database, username, target.secret or ""), None)

    def _authenticate(
        self, target: ErpTarget, base_url: str, timeout: float, *, fresh: bool
    ) -> int:
        database = target.credentials.get("database", "")
        username = target.credentials.get("username", "")
        key = (base_url, database, username, target.secret or "")
        if not fresh and key in self._uid_cache:
            return self._uid_cache[key]
        uid = self._jsonrpc(
            base_url, "common", "authenticate", [database, username, target.secret, {}], timeout
        )
        if not uid:
            # `status_code=401` (BE-12): same reasoning as `_AccessDenied` above — Odoo's
            # own HTTP response is a plain 200 either way, so this is the only place a bad
            # password can be told apart from a genuinely unreachable server.
            raise ProfileHttpError("authentication failed", terminal=True, status_code=401)
        self._uid_cache[key] = uid
        return uid

    def _jsonrpc(
        self, base_url: str, service: str, method: str, args: list[Any], timeout: float
    ) -> Any:
        import random

        payload = json.dumps(
            {
                "jsonrpc": "2.0",
                "method": "call",
                "params": {"service": service, "method": method, "args": args},
                "id": random.randint(1, 1_000_000_000),
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            base_url.rstrip("/") + "/jsonrpc",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                parsed = json.loads(response.read())
        except urllib.error.HTTPError as exc:
            raise ProfileHttpError(
                f"HTTP {exc.code}", terminal=not (500 <= exc.code < 600), status_code=exc.code
            ) from exc
        except TimeoutError as exc:
            raise TransportError(str(exc), kind="TIMEOUT") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise TransportError(str(exc), kind="CONNECTION") from exc

        if parsed.get("error"):
            error = parsed["error"]
            data = error.get("data") or {}
            message = data.get("message") or error.get("message") or "Odoo error"
            # A cached uid whose session Odoo has since dropped (restart, expiry) comes
            # back as this specific exception, not a generic validation failure — worth
            # one retry with a fresh login rather than rejecting an order the account
            # could actually place.
            if data.get("name") == "odoo.exceptions.AccessDenied":
                raise _AccessDenied(str(message))
            raise ProfileHttpError(str(message), terminal=True)
        return parsed.get("result")
