"""Ports the config engine's application layer depends on."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from ..domain.errors import ProfileHttpError

__all__ = [
    "HttpSender",
    "JsonRpcSender",
    "ProfileHttpError",
    "ProfileRepository",
    "RawResponse",
    "TransportError",
]

if TYPE_CHECKING:
    from src.modules.integration.erp.application.ports import ErpTarget

    from ..domain.models import AuthMethod, Profile


@dataclass(frozen=True)
class RawResponse:
    status: int
    headers: dict[str, str]  # lower-cased names
    body: Any  # parsed JSON, or None for an empty body


class TransportError(Exception):
    """The request never got a response (DNS, connection refused, timeout)."""

    def __init__(self, message: str, *, kind: str) -> None:
        super().__init__(message)
        self.kind = kind  # "TIMEOUT" | "CONNECTION"


class HttpSender(Protocol):
    """One HTTP call. Signing is a wire concern, not a mapping one (the same reasoning as
    `JsonRpcSender` below): the sender adds whatever `auth_method` needs (a static header, a
    cached OAuth2 client-credentials token, or a fresh per-request OAuth1 signature over
    `method`+`url`) rather than a profile author producing it as a mapped header value.
    Raises `TransportError` on a network-level failure; any received status (2xx or not)
    comes back as a `RawResponse` — classification is the caller's job, since what counts as
    an error is per-profile (`errors.py`)."""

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
    ) -> RawResponse: ...


class JsonRpcSender(Protocol):
    """One Odoo-style JSON-RPC call for `object.execute_kw` (`service="object"`). The sender
    authenticates (`common.authenticate`, using `target.credentials["database"]`/
    `["username"]` and `target.secret` as the password) and threads the resulting uid as
    `execute_kw`'s own 2nd argument — a wire/session concern a profile author never writes
    out, the same reasoning `HttpSender.auth_method` uses. Raises `TransportError` on a
    network-level failure, and `ProfileHttpError` (terminal=True) for a failed
    authentication or for Odoo's own JSON-RPC business-error convention (an error inside a
    200 response — there is no status code to classify against `errors.py` for that).

    `model=None` means "authenticate only, don't call `execute_kw`" — a profile's
    `test_connection` step uses this to force a fresh (uncached) login, proving real
    reachability+auth the same way the hand-written adapter's own `test_connection` did."""

    def call(
        self,
        *,
        target: ErpTarget,
        base_url: str,
        model: str | None,
        action: str | None,
        args: list[Any],
        timeout: float,
    ) -> Any: ...


class ProfileRepository(Protocol):
    def get(self, erp_type: str, connection_id: str | None = None) -> Profile | None: ...
