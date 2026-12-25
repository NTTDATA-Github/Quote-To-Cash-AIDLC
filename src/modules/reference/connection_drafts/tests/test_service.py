from __future__ import annotations

import pytest

from src.modules.reference.connection_drafts.application.service import ConnectionDraftService
from src.modules.reference.connection_drafts.domain.errors import ConnectionDraftNotFound
from src.modules.reference.connection_drafts.infrastructure.memory import (
    InMemoryConnectionDraftRepository,
)
from src.shared.secrets import EnvSecretStore


def _service() -> ConnectionDraftService:
    return ConnectionDraftService(InMemoryConnectionDraftRepository(), EnvSecretStore())


def test_create_starts_at_step_two_with_blank_fields() -> None:
    svc = _service()
    draft = svc.create("sap-s4")
    assert draft.draft_id.startswith("draft_")
    assert draft.type_id == "sap-s4"
    assert draft.reached_step == 2
    assert draft.name == ""
    assert draft.secret_ref is None


def test_get_missing_draft_raises_not_found() -> None:
    svc = _service()
    with pytest.raises(ConnectionDraftNotFound):
        svc.get("draft_doesnotexist")


def test_save_patches_fields_and_only_advances_reached_step() -> None:
    svc = _service()
    draft = svc.create("netsuite")
    svc.save(draft.draft_id, reached_step=3, name="Northwind", address="https://ns.example.com")
    saved = svc.get(draft.draft_id)
    assert saved.name == "Northwind"
    assert saved.address == "https://ns.example.com"
    assert saved.reached_step == 3

    # A step number behind the furthest reached never moves it backwards.
    svc.save(draft.draft_id, reached_step=1, name="Northwind EU")
    assert svc.get(draft.draft_id).reached_step == 3


def test_save_clamps_reached_step_to_the_last_wizard_step() -> None:
    svc = _service()
    draft = svc.create("netsuite")
    svc.save(draft.draft_id, reached_step=99)
    assert svc.get(draft.draft_id).reached_step == 6


def test_changing_type_id_clears_subsidiaries() -> None:
    svc = _service()
    draft = svc.create("netsuite")
    subsidiary = {
        "id": "sub-1",
        "name": "A",
        "erpCompany": {"kind": "netsuite_subsidiary", "subsidiaryId": "1"},
    }
    svc.save(draft.draft_id, reached_step=4, subsidiaries=[subsidiary])
    assert len(svc.get(draft.draft_id).subsidiaries) == 1

    svc.save(draft.draft_id, reached_step=4, type_id="odoo")
    reloaded = svc.get(draft.draft_id)
    assert reloaded.type_id == "odoo"
    assert reloaded.subsidiaries == []


def test_test_sign_in_stores_the_raw_secret_and_only_metadata_on_the_draft() -> None:
    svc = _service()
    draft = svc.create("odoo")
    updated = svc.test_sign_in(
        draft.draft_id,
        method="password",
        login_url="",
        app_id="integration-user",
        secret="super-secret-1",
        secret_expires_on=None,
        saved_by="a.rao",
    )
    assert updated.secret_ref is not None
    assert updated.secret_info is not None
    assert updated.secret_info.last4 == "et-1"
    assert updated.secret_info.saved_by == "a.rao"
    assert svc.resolve_secret(draft.draft_id) == "super-secret-1"

    # Retesting reuses the same secret_ref rather than minting a new one.
    first_ref = updated.secret_ref
    svc.test_sign_in(
        draft.draft_id,
        method="password",
        login_url="",
        app_id="integration-user",
        secret="another-secret",
        secret_expires_on=None,
        saved_by="a.rao",
    )
    assert svc.get(draft.draft_id).secret_ref == first_ref
    assert svc.resolve_secret(draft.draft_id) == "another-secret"


def test_test_sign_in_rejects_a_short_secret() -> None:
    svc = _service()
    draft = svc.create("odoo")
    with pytest.raises(ValueError, match="too short"):
        svc.test_sign_in(
            draft.draft_id,
            method="password",
            login_url="",
            app_id="integration-user",
            secret="short",
            secret_expires_on=None,
            saved_by="a.rao",
        )


def test_resolve_secret_is_none_before_sign_in_is_tested() -> None:
    svc = _service()
    draft = svc.create("odoo")
    assert svc.resolve_secret(draft.draft_id) is None


def test_delete_removes_the_draft() -> None:
    svc = _service()
    draft = svc.create("odoo")
    svc.delete(draft.draft_id)
    with pytest.raises(ConnectionDraftNotFound):
        svc.get(draft.draft_id)
