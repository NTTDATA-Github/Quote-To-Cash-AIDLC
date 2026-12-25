"""ConnectionDraftService — create, save, and resume a Connect wizard draft server-side
(BE-05), and resolve its tested secret for `createConnectionFromDraft` (BE-25)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from src.shared.types import generate_id

from ..domain.errors import ConnectionDraftNotFound
from ..domain.models import MAX_REACHED_STEP, ConnectionDraft, DraftSecretInfo

if TYPE_CHECKING:
    from src.shared.secrets import SecretStore

    from .ports import ConnectionDraftRepository


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class ConnectionDraftService:
    def __init__(self, repository: ConnectionDraftRepository, secrets: SecretStore) -> None:
        self._repository = repository
        self._secrets = secrets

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
    ) -> ConnectionDraft:
        """Saves the tested secret into the secret store (SECURITY-12 — the same
        discipline as `ErpInstanceService.register`/`update`), never into the draft row
        itself. A fresh `secret_ref` is minted once, the first time this draft's sign-in
        is tested, and reused for every later retest of the same draft."""
        if len(secret.strip()) < 8:
            raise ValueError("The secret is too short.")
        draft = self.get(draft_id)
        if not draft.secret_ref:
            draft.secret_ref = f"connection-draft/{draft_id}"
        self._secrets.put_secret(draft.secret_ref, secret)
        draft.sign_in = {
            "method": method,
            "loginUrl": login_url,
            "appId": app_id,
            "secretExpiresOn": secret_expires_on,
        }
        draft.secret_info = DraftSecretInfo(
            saved_at=_now_iso(), saved_by=saved_by, last4=secret[-4:] if len(secret) >= 4 else None
        )
        self._repository.update(draft)
        return draft

    def resolve_secret(self, draft_id: str) -> str | None:
        """The raw secret last tested for this draft, for `createConnectionFromDraft`
        (BE-25) to hand to `ErpInstanceService.register` — never returned to the client."""
        draft = self.get(draft_id)
        if not draft.secret_ref:
            return None
        return self._secrets.get_secret(draft.secret_ref)
