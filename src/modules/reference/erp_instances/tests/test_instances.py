from __future__ import annotations

import pytest

from src.modules.reference.erp_instances.application.service import ErpInstanceService
from src.modules.reference.erp_instances.domain.erp_catalog import (
    TARGET_BASE_URL,
    TARGET_CREDENTIAL,
    TARGET_LABEL,
    TARGET_SECRET,
    find_erp,
)
from src.modules.reference.erp_instances.domain.errors import ErpInstanceNotFound
from src.modules.reference.erp_instances.domain.events import (
    ERP_INSTANCE_PAUSED,
    ERP_INSTANCE_REGISTERED,
    ERP_INSTANCE_RENAMED,
    ERP_INSTANCE_RESUMED,
)
from src.modules.reference.erp_instances.domain.models import ErpInstance, ErpInstanceStatus
from src.modules.reference.erp_instances.infrastructure.memory import InMemoryErpInstanceRepository
from src.shared.erp_probe import StubErpProbe
from src.shared.messaging.facts import CollectingFactPublisher
from src.shared.secrets import EnvSecretStore
from src.shared.types import ErpInstanceId


def _service() -> ErpInstanceService:
    return ErpInstanceService(
        InMemoryErpInstanceRepository(),
        CollectingFactPublisher(),
        EnvSecretStore(),
        StubErpProbe(),
    )


def test_register_creates_active_erp_instance_with_prefixed_id() -> None:
    svc = _service()
    instance = svc.register(
        erp_type="ODOO",
        label="Odoo EU-1",
        base_url="http://odoo:8069",
        credentials={"database": "odoo", "username": "admin"},
        secret="raw-secret-eu1",
    )
    assert instance.erp_instance_id.startswith("inst_")
    assert instance.status is ErpInstanceStatus.ACTIVE
    assert instance.is_active
    assert svc.get(instance.erp_instance_id) is instance


def test_register_pause_resume_each_publish_a_fact_without_leaking_secrets() -> None:
    svc = _service()
    facts: CollectingFactPublisher = svc._facts  # type: ignore[attr-defined]
    conn = svc.register(
        erp_type="ODOO",
        label="Odoo EU-1",
        base_url="http://odoo:8069",
        credentials={"database": "odoo", "username": "admin"},
        secret="raw-secret-eu1",
    )
    svc.pause(conn.erp_instance_id)
    svc.resume(conn.erp_instance_id)

    types = [f.event_type for f in facts.published]
    assert types == [ERP_INSTANCE_REGISTERED, ERP_INSTANCE_PAUSED, ERP_INSTANCE_RESUMED]
    for fact in facts.published:
        assert fact.payload["erp_instance_id"] == str(conn.erp_instance_id)
        assert "secret_ref" not in fact.payload
        assert "username" not in fact.payload


def test_rename_updates_the_label_and_publishes_a_fact() -> None:
    svc = _service()
    facts: CollectingFactPublisher = svc._facts  # type: ignore[attr-defined]
    conn = svc.register(
        erp_type="ODOO",
        label="Odoo AWS POC",
        base_url="http://odoo:8069",
        credentials={},
        secret=None,
    )
    renamed = svc.rename(conn.erp_instance_id, "Odoo")
    assert renamed.label == "Odoo"
    assert svc.get(conn.erp_instance_id).label == "Odoo"  # type: ignore[union-attr]
    assert facts.published[-1].event_type == ERP_INSTANCE_RENAMED


def test_rename_rejects_a_blank_label_and_an_unknown_erp_instance() -> None:
    svc = _service()
    conn = svc.register(
        erp_type="ODOO",
        label="Odoo",
        base_url="http://odoo:8069",
        credentials={},
        secret=None,
    )
    with pytest.raises(ValueError, match="blank"):
        svc.rename(conn.erp_instance_id, "   ")
    with pytest.raises(ErpInstanceNotFound):
        svc.rename(ErpInstanceId("conn_nope"), "New name")


def test_secret_is_generated_into_a_reference_not_stored_raw() -> None:
    secrets = EnvSecretStore()
    svc = ErpInstanceService(
        InMemoryErpInstanceRepository(), CollectingFactPublisher(), secrets, StubErpProbe()
    )
    conn = svc.register(
        erp_type="ODOO",
        label="Odoo US-1",
        base_url="https://odoo-us.example",
        credentials={"database": "odoo_us", "username": "api"},
        secret="raw-secret-us1",
    )
    # secret_ref is a pointer; no plaintext password field exists on the model
    assert conn.secret_ref == f"erp-erp_instance/{conn.erp_instance_id}"
    assert secrets.get_secret(conn.secret_ref) == "raw-secret-us1"
    assert not hasattr(conn, "password")


def test_test_endpoint_probes_a_registered_erp_instance() -> None:
    svc = _service()
    conn = svc.register(
        erp_type="SHOPIFY",
        label="Shopify store",
        base_url="https://shopify.example",
        credentials={},
        secret=None,
    )
    sample = svc.test_endpoint(conn.erp_instance_id, path="/orders")
    # StubErpProbe never dials out — it returns a canned sample, proving the wiring
    # (auth built from the stored erp_instance, single request, one sample back).
    assert sample.error is None
    assert sample.text is not None


def test_test_endpoint_raises_for_an_unknown_erp_instance() -> None:
    svc = _service()
    with pytest.raises(ErpInstanceNotFound):
        svc.test_endpoint(ErpInstanceId("conn_nope"))


def test_erp_type_is_normalized() -> None:
    conn = _service().register(
        erp_type="  shopify  ",
        label="Shopify store",
        base_url="https://shopify.example",
        credentials={},
        secret="tok",
    )
    assert conn.erp_type == "SHOPIFY"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("label", "   "),
        ("erp_type", "   "),
        ("base_url", "not-a-url"),
        ("base_url", "ftp://shopify.example"),
        ("base_url", ""),
    ],
)
def test_register_rejects_a_blank_or_malformed_field(field: str, value: str) -> None:
    """A typo in any of these free-typed fields must fail loudly at registration, not
    sit silently until the first probe or delivery against it fails instead."""
    kwargs = {
        "erp_type": "SHOPIFY",
        "label": "Shopify store",
        "base_url": "https://shopify.example",
        "credentials": {},
        "secret": "tok",
    }
    kwargs[field] = value
    with pytest.raises(ValueError):
        _service().register(**kwargs)


def test_register_rejects_an_unknown_auth_type() -> None:
    with pytest.raises(ValueError):
        _service().register(
            erp_type="SHOPIFY",
            label="Shopify store",
            base_url="https://shopify.example",
            credentials={},
            secret="tok",
            auth_type="BEARER_TOKEM",
        )


def _registered(svc: ErpInstanceService, secret: str | None = "raw-secret-eu1") -> ErpInstance:
    return svc.register(
        erp_type="ODOO",
        label="Odoo EU-1",
        base_url="http://odoo:8069",
        credentials={"database": "odoo", "username": "admin"},
        secret=secret,
    )


def test_update_changes_editable_fields_and_keeps_the_stored_secret_when_blank() -> None:
    svc = _service()
    conn = _registered(svc)
    updated = svc.update(
        conn.erp_instance_id,
        label="Odoo EU-2",
        base_url="http://odoo2:8069",
        credentials={"database": "odoo2", "username": "ops"},
        secret=None,
    )
    assert updated.label == "Odoo EU-2"
    assert updated.base_url == "http://odoo2:8069"
    assert updated.credentials == {"database": "odoo2", "username": "ops"}
    assert updated.erp_type == "ODOO"  # fixed: changing it would change the adapter
    assert svc._secrets.get_secret(conn.secret_ref) == "raw-secret-eu1"  # type: ignore[attr-defined]


def test_update_with_a_new_secret_replaces_the_stored_one() -> None:
    svc = _service()
    conn = _registered(svc)
    svc.update(
        conn.erp_instance_id,
        label="Odoo EU-1",
        base_url="http://odoo:8069",
        credentials={"database": "odoo", "username": "admin"},
        secret="rotated",
    )
    assert svc._secrets.get_secret(conn.secret_ref) == "rotated"  # type: ignore[attr-defined]


@pytest.mark.parametrize("base_url", ["odoo.example.com", "ftp://odoo", "http://"])
def test_update_rejects_a_base_url_that_is_not_a_url(base_url: str) -> None:
    svc = _service()
    conn = _registered(svc)
    with pytest.raises(ValueError, match="base_url"):
        svc.update(
            conn.erp_instance_id,
            label="Odoo EU-1",
            base_url=base_url,
            credentials={},
            secret=None,
        )


def test_update_raises_for_an_unknown_erp_instance() -> None:
    svc = _service()
    with pytest.raises(ErpInstanceNotFound):
        svc.update(
            ErpInstanceId("conn_missing"),
            label="x",
            base_url="http://x",
            credentials={},
            secret=None,
        )


def test_odoo_catalog_entry_asks_for_exactly_what_registration_needs() -> None:
    spec = find_erp("ODOO")
    assert spec is not None
    by_target: dict[str, list[str]] = {}
    for f in spec.fields:
        by_target.setdefault(f.target, []).append(f.key)
    assert by_target[TARGET_LABEL] == ["label"]
    assert by_target[TARGET_BASE_URL] == ["base_url"]
    assert sorted(by_target[TARGET_CREDENTIAL]) == ["database", "username"]
    assert by_target[TARGET_SECRET] == ["password"]
    assert find_erp("NOT_AN_ERP") is None
