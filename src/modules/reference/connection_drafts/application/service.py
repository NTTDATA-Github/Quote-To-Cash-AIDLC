"""ConnectionDraftService — create, save, and resume a Connect wizard draft server-side
(BE-05), and resolve its tested secret for `createConnectionFromDraft` (BE-25)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from src.modules.reference.erp_instances.domain.erp_catalog import find_erp
from src.modules.reference.erp_instances.domain.models import normalize_erp_type
from src.shared.erp_auth import AuthConfig, AuthType
from src.shared.erp_probe import SampleRequestSpec
from src.shared.types import generate_id

from ..domain.errors import ConnectionDraftNotFound
from ..domain.models import MAX_REACHED_STEP, ConnectionDraft, DraftSecretInfo

if TYPE_CHECKING:
    from src.modules.reference.erp_instances.application.ports import NativeConnectionProbe
    from src.shared.erp_probe import ErpProbe, ProbeSample
    from src.shared.secrets import SecretStore

    from .ports import ConnectionDraftRepository

# NetSuite's real auth is a per-request OAuth1 signature (erp_catalog.py's own
# `auth_type="NONE"` there is honest, not a placeholder) — nothing this service's probe
# strategies can produce from a password alone, same documented limit as a registered
# NetSuite connection's own "test erp_instance" check. BE-33 fixes the one ERP whose
# `auth_type` a probe actually can verify (Odoo, BASIC); NONE stays unverified here too.
_UNVERIFIABLE_AUTH_TYPES = frozenset({"NONE"})


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class ConnectionDraftService:
    def __init__(
        self,
        repository: ConnectionDraftRepository,
        secrets: SecretStore,
        probe: ErpProbe,
        native_probe: NativeConnectionProbe | None = None,
    ) -> None:
        self._repository = repository
        self._secrets = secrets
        self._probe = probe
        self._native_probe = native_probe

    def create(self, type_id: str) -> ConnectionDraft:
        if not type_id.strip():
            raise ValueError("typeId must not be blank")
        draft = ConnectionDraft(draft_id=generate_id("draft"), type_id=type_id)
        self._repository.add(draft)
        return draft

    def get(self, draft_id: str) -> ConnectionDraft:
        draft = self._repository.get(draft_id)
        if draft is None:
            raise ConnectionDraftNotFound(draft_id)
        return draft

    def save(
        self,
        draft_id: str,
        *,
        reached_step: int,
        type_id: str | None = None,
        name: str | None = None,
        address: str | None = None,
        environment: str | None = None,
        sign_in: dict[str, Any] | None = None,
        subsidiaries: list[dict[str, Any]] | None = None,
        mapping: str | None = None,
    ) -> ConnectionDraft:
        draft = self.get(draft_id)
        if type_id is not None and type_id != draft.type_id:
            draft.type_id = type_id
            # A sales area/subsidiary ID belongs to one ERP type (same reasoning the
            # frontend's own `applyPatch` used) — switching clears what no longer applies.
            draft.subsidiaries = []
        if name is not None:
            draft.name = name
        if address is not None:
            draft.address = address
        if environment is not None:
            draft.environment = environment
        if sign_in is not None:
            draft.sign_in = {**draft.sign_in, **sign_in}
        if subsidiaries is not None:
            draft.subsidiaries = subsidiaries
        if mapping is not None:
            draft.mapping = mapping
        draft.reached_step = max(draft.reached_step, min(reached_step, MAX_REACHED_STEP))
        self._repository.update(draft)
        return draft

    def delete(self, draft_id: str) -> None:
        self._repository.remove(draft_id)

    def test_sign_in(
        self,
        draft_id: str,
        *,
        method: str,
        login_url: str,
        app_id: str,
        secret: str,
        secret_expires_on: str | None,
        saved_by: str,
        database: str | None = None,
    ) -> ConnectionDraft:
        """Saves the tested secret into the secret store (SECURITY-12 — the same
        discipline as `ErpInstanceService.register`/`update`), never into the draft row
        itself. A fresh `secret_ref` is minted once, the first time this draft's sign-in
        is tested, and reused for every later retest of the same draft — but only once a
        test actually succeeds (BE-33): a failed retest must never overwrite an
        already-working secret a previous successful test saved.

        Odoo's JSON-RPC login needs a database name the wizard's simplified two-field
        sign-in doesn't otherwise collect (`appId`/`secret` only) — `database` is that one
        extra value, optional because `_UNVERIFIABLE_AUTH_TYPES` erp_types never read it."""
        if not secret.strip():
            raise ValueError("Enter the secret.")
        draft = self.get(draft_id)
        erp_type = normalize_erp_type(draft.type_id)
        spec = find_erp(erp_type)
        # No catalog entry (SAP S/4, Dynamics 365 today) means no adapter either — `go
        # live` already refuses those with "isn't supported yet", so there is nothing a
        # real probe could usefully check; treat it the same as an unverifiable auth_type
        # rather than guessing "BASIC" and probing an address with no real ERP behind it.
        auth_type = spec.auth_type if spec is not None else "NONE"
        if auth_type not in _UNVERIFIABLE_AUTH_TYPES:
            credentials = {"username": app_id, **({"database": database} if database else {})}
            sample = self._probe_credentials(
                erp_type, draft.address, credentials, secret, auth_type
            )
            if sample.error is not None:
                raise ValueError(sample.error)
        if not draft.secret_ref:
            draft.secret_ref = f"connection-draft/{draft_id}"
        self._secrets.put_secret(draft.secret_ref, secret)
        draft.sign_in = {
            "method": method,
            "loginUrl": login_url,
            "appId": app_id,
            "database": database,
            "secretExpiresOn": secret_expires_on,
        }
        draft.secret_info = DraftSecretInfo(
            saved_at=_now_iso(), saved_by=saved_by, last4=secret[-4:] if len(secret) >= 4 else None
        )
        self._repository.update(draft)
        return draft

    def _probe_credentials(
        self,
        erp_type: str,
        base_url: str,
        credentials: dict[str, str],
        secret: str,
        auth_type: str,
    ) -> ProbeSample:
        """Same "native adapter check, else the generic `AuthConfig` probe" order as
        `ErpInstanceService._probe_now` — not a second network path, so this gets the same
        `ERP_PROBE_ALLOW_PRIVATE_ADDRESSES`-gated SSRF guard the real probe already has.
        The generic path needs a `secret_ref`; a scratch one, never the draft's own, so a
        bad candidate secret is never the value `resolve_secret` could read."""
        if self._native_probe is not None:
            native = self._native_probe(erp_type, base_url, credentials, secret)
            if native is not None:
                return native
        scratch_ref = f"connection-draft/sign-in-test/{generate_id('secret')}"
        self._secrets.put_secret(scratch_ref, secret)
        auth = AuthConfig(auth_type=AuthType(auth_type), params=credentials)
        [sample] = self._probe.fetch_samples(
            base_url=base_url,
            auth=auth,
            secret_ref=scratch_ref,
            requests=[SampleRequestSpec(label="test", path="")],
        )
        return sample

    def resolve_secret(self, draft_id: str) -> str | None:
        """The raw secret last tested for this draft, for `createConnectionFromDraft`
        (BE-25) to hand to `ErpInstanceService.register` — never returned to the client."""
        draft = self.get(draft_id)
        if not draft.secret_ref:
            return None
        return self._secrets.get_secret(draft.secret_ref)
