from __future__ import annotations

from src.modules.reference.tenancy.domain.models import Reseller
from src.modules.reference.tenancy.infrastructure.memory import InMemoryResellerRepository
from src.shared.types import TenantId


def test_upsert_defaults_to_active_with_no_contact_email() -> None:
    repo = InMemoryResellerRepository()
    repo.upsert(TenantId("tnt_a"), "Acme Resellers")
    reseller = repo.get(TenantId("tnt_a"))
    assert reseller is not None
    assert reseller.status == "active"
    assert reseller.contact_email is None


def test_upsert_again_preserves_status_and_contact_email() -> None:
    """Renaming (create_binding/rename_reseller both just call upsert) must not reset a
    paused reseller back to active or drop its contact email — BE-10."""
    repo = InMemoryResellerRepository()
    repo.upsert(TenantId("tnt_a"), "Acme Resellers")
    reseller = repo.get(TenantId("tnt_a"))
    assert reseller is not None
    reseller.status = "paused"
    reseller.contact_email = "ops@acme.example.com"
    repo.update(reseller)

    repo.upsert(TenantId("tnt_a"), "Acme Resellers Inc")

    renamed = repo.get(TenantId("tnt_a"))
    assert renamed == Reseller(
        tenant_id=TenantId("tnt_a"),
        name="Acme Resellers Inc",
        status="paused",
        contact_email="ops@acme.example.com",
    )


def test_update_sets_status_and_contact_email() -> None:
    repo = InMemoryResellerRepository()
    repo.upsert(TenantId("tnt_a"), "Acme Resellers")
    reseller = repo.get(TenantId("tnt_a"))
    assert reseller is not None
    reseller.contact_email = "ops@acme.example.com"
    repo.update(reseller)
    assert repo.get(TenantId("tnt_a")).contact_email == "ops@acme.example.com"  # type: ignore[union-attr]
