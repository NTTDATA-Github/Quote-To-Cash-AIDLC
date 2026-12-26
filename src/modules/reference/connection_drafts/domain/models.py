"""ConnectionDraft domain model — the Connect wizard's own "saved as you go" state (BE-05).

Everything the wizard collects before "Go live" lives here, keyed by its own draft id and
persisted server-side, so a full page reload or a second browser/session resumes it —
replacing the frontend's in-memory-only store, which lost everything on reload despite the
wizard's own header promising otherwise.

`sign_in`/`subsidiaries` are kept as plain JSON-shaped `dict`/`list[dict]`, the same
reasoning as `ErpInstance.credentials` (ADR-0012): this module only stores and returns
them, never reads inside them — only `createConnectionFromDraft` (BE-25) later reads
`type_id`/`name`/`address`/`environment`/`sign_in["appId"]` to build a real `ErpInstance`.

`secret_ref`/`secret_info` mirror `ErpInstance`'s own split exactly (SECURITY-12): the raw
secret typed at "Save and test sign-in" goes straight into the secret store, never into
this row or anywhere else; `secret_info` is only what was captured the moment it was saved.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

#: The furthest step a draft can reach — one past the wizard's last step (6, since FE-20
#: removed the product-matching step), same "furthest step reached" convention the
#: frontend's own `reachedStep` already used.
MAX_REACHED_STEP = 6


def default_sign_in() -> dict[str, Any]:
    return {
        "method": "password",
        "loginUrl": "",
        "appId": "",
        "database": None,
        "secretExpiresOn": None,
    }


@dataclass
class DraftSecretInfo:
    saved_at: str
    saved_by: str
    # `None` for a secret shorter than 4 characters — same reasoning as `SecretInfo`
    # elsewhere: showing it in full would defeat "only ever the last 4 characters".
    last4: str | None


@dataclass
class ConnectionDraft:
    draft_id: str
    type_id: str
    reached_step: int = 2
    name: str = ""
    address: str = ""
    environment: str | None = None
    sign_in: dict[str, Any] = field(default_factory=default_sign_in)
    subsidiaries: list[dict[str, Any]] = field(default_factory=list)
    mapping: str = "standard"
    secret_ref: str | None = None
    secret_info: DraftSecretInfo | None = None
