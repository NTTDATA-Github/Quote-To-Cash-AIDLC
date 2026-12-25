"""The sign-in invite primitive (BE-19): a time-limited, single-use link an operator
sends a teammate so they can finish signing in to an in-progress ERP connection without
a full operator account. Only the token's hash is ever stored (ADR-style — same
"never store the thing itself, only enough to verify it" discipline `secret_ref`/
`SecretInfo` already use for connection secrets); the raw token exists only in the email
and the URL the teammate clicks.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SignInInvite:
    invite_id: str
    erp_instance_id: str
    email: str
    token_hash: str
    created_at: str
    created_by: str
    expires_at: str
    used_at: str | None = None
