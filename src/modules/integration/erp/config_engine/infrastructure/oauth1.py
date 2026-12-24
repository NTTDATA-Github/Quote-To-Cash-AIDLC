"""OAuth 1.0a (HMAC-SHA256) request signing — NetSuite's Token-Based Authentication.

Ported unchanged from the hand-written NetSuite adapter's own `oauth1_authorization_header`/
`_pct` (since deleted, BE-15): pure, deterministic given `nonce`/`timestamp`, so
unit-testable without a server.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import random
import time
import urllib.parse


def _pct(value: str) -> str:
    return urllib.parse.quote(str(value), safe="")


def oauth1_authorization_header(
    method: str,
    url: str,
    *,
    account_id: str,
    consumer_key: str,
    token_id: str,
    consumer_secret: str,
    token_secret: str,
    nonce: str | None = None,
    timestamp: str | None = None,
) -> str:
    """Build a NetSuite TBA `Authorization: OAuth ...` header. Query-string params in `url`
    are folded into the signature base string per the OAuth 1.0a spec; the JSON body is not
    signed. `nonce`/`timestamp` default to a fresh random/current value — pass fixed ones in
    a test for a deterministic header."""
    nonce = nonce or "".join(random.choices("abcdefghijklmnopqrstuvwxyz0123456789", k=20))
    timestamp = timestamp or str(int(time.time()))
    split = urllib.parse.urlsplit(url)
    base_url = urllib.parse.urlunsplit((split.scheme, split.netloc, split.path, "", ""))
    oauth_params = {
        "oauth_consumer_key": consumer_key,
        "oauth_token": token_id,
        "oauth_signature_method": "HMAC-SHA256",
        "oauth_timestamp": timestamp,
        "oauth_nonce": nonce,
        "oauth_version": "1.0",
    }
    all_params = list(oauth_params.items()) + urllib.parse.parse_qsl(split.query)
    normalized = "&".join(f"{_pct(k)}={_pct(v)}" for k, v in sorted(all_params))
    base_string = f"{method.upper()}&{_pct(base_url)}&{_pct(normalized)}"
    signing_key = f"{_pct(consumer_secret)}&{_pct(token_secret)}"
    signature = base64.b64encode(
        hmac.new(signing_key.encode("utf-8"), base_string.encode("utf-8"), hashlib.sha256).digest()
    ).decode("ascii")
    header_params = {**oauth_params, "oauth_signature": signature}
    parts = ", ".join(f'{k}="{_pct(v)}"' for k, v in header_params.items())
    return f'OAuth realm="{account_id.upper()}", {parts}'
