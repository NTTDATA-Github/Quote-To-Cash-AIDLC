from __future__ import annotations

import pytest

from src.modules.reference.connection_drafts.application.service import ConnectionDraftService
from src.modules.reference.connection_drafts.domain.errors import ConnectionDraftNotFound
from src.modules.reference.connection_drafts.infrastructure.memory import (
    InMemoryConnectionDraftRepository,
)
from src.shared.erp_probe import ProbeSample, StubErpProbe
from src.shared.secrets import EnvSecretStore


def _service() -> ConnectionDraftService:
    # `StubErpProbe` + no native probe: same "stub mode" convention `composition.py` uses
    # for the memory profile's own tests — no real network call, deterministic success.
    return ConnectionDraftService(
        InMemoryConnectionDraftRepository(), EnvSecretStore(), StubErpProbe()
    )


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


def test_test_sign_in_rejects_an_empty_secret() -> None:
    svc = _service()
    draft = svc.create("odoo")
    with pytest.raises(ValueError, match="Enter the secret"):
        svc.test_sign_in(
            draft.draft_id,
            method="password",
            login_url="",
            app_id="integration-user",
            secret="   ",
            secret_expires_on=None,
            saved_by="a.rao",
        )


def test_test_sign_in_accepts_a_short_secret_the_real_demo_password_has_five_chars() -> None:
    """BE-33: the old `len(secret) < 8` check would have rejected the real demo Odoo
    password ("admin") outright — the real probe, not an arbitrary length floor, is what
    decides pass/fail now."""
    svc = _service()
    draft = svc.create("odoo")
    updated = svc.test_sign_in(
        draft.draft_id,
        method="password",
        login_url="",
        app_id="admin",
        secret="admin",
        secret_expires_on=None,
        saved_by="a.rao",
    )
    assert updated.secret_info is not None


class _RejectingProbe:
    """Always rejects, like a real ERP would for a wrong password (BE-33)."""

    def fetch_samples(self, **_kwargs: object) -> list[ProbeSample]:
        return [ProbeSample(label="test", error="HTTP 401: Unauthorized", status_code=401)]


def test_test_sign_in_rejects_a_wrong_password_with_the_real_reason() -> None:
    svc = ConnectionDraftService(
        InMemoryConnectionDraftRepository(), EnvSecretStore(), _RejectingProbe()
    )
    draft = svc.create("odoo")
    svc.save(draft.draft_id, reached_step=2, address="https://odoo.example.com")
    with pytest.raises(ValueError, match="401"):
        svc.test_sign_in(
            draft.draft_id,
            method="password",
            login_url="",
            app_id="admin",
            secret="wrongpassword123",
            secret_expires_on=None,
            saved_by="a.rao",
            database="odoo",
        )
    # a rejected test must never save a secret the draft would later go live with
    assert svc.resolve_secret(draft.draft_id) is None


def test_test_sign_in_failed_retest_does_not_clobber_a_known_good_secret() -> None:
    probe = _AcceptThenRejectProbe()
    svc = ConnectionDraftService(InMemoryConnectionDraftRepository(), EnvSecretStore(), probe)
    draft = svc.create("odoo")
    svc.save(draft.draft_id, reached_step=2, address="https://odoo.example.com")
    svc.test_sign_in(
        draft.draft_id,
        method="password",
        login_url="",
        app_id="admin",
        secret="admin",
        secret_expires_on=None,
        saved_by="a.rao",
        database="odoo",
    )
    assert svc.resolve_secret(draft.draft_id) == "admin"

    with pytest.raises(ValueError):
        svc.test_sign_in(
            draft.draft_id,
            method="password",
            login_url="",
            app_id="admin",
            secret="wrongpassword123",
            secret_expires_on=None,
            saved_by="a.rao",
            database="odoo",
        )
    assert svc.resolve_secret(draft.draft_id) == "admin"


class _AcceptThenRejectProbe:
    """The first call succeeds (the real password), every later call fails — enough to
    prove a failed retest can't overwrite the secret the first, successful test saved."""

    def __init__(self) -> None:
        self._calls = 0

    def fetch_samples(self, **_kwargs: object) -> list[ProbeSample]:
        self._calls += 1
        if self._calls == 1:
            return [ProbeSample(label="test", text="{}")]
        return [ProbeSample(label="test", error="HTTP 401: Unauthorized", status_code=401)]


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
