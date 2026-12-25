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


class _FailingProbe:
    """A fake `ErpProbe` that always answers the one failure the test asks for — lets
    `run_checks`'s classification (sign_in vs. reachable) be tested without a real probe."""

    def __init__(self, error: str, status_code: int | None) -> None:
        self._error = error
        self._status_code = status_code

    def fetch_samples(self, *, base_url, auth, secret_ref, requests):
        from src.shared.erp_probe import ProbeSample

        return [
            ProbeSample(label=r.label, error=self._error, status_code=self._status_code)
            for r in requests
        ]


def _service_with(probe) -> ErpInstanceService:
    return ErpInstanceService(
        InMemoryErpInstanceRepository(), CollectingFactPublisher(), EnvSecretStore(), probe
    )


def test_run_checks_all_pass_gives_working_health() -> None:
    svc = _service()  # StubErpProbe never fails
    conn = _registered(svc)
    checks = svc.run_checks(conn.erp_instance_id)
    by_kind = {c.kind: c for c in checks}
    assert by_kind["sign_in"].outcome == "passed"
    assert by_kind["reachable"].outcome == "passed"
    assert by_kind["sending"].outcome == "not_run"
    assert by_kind["reading"].outcome == "not_run"
    assert svc.get(conn.erp_instance_id).health == "working"  # type: ignore[union-attr]


def test_run_checks_classifies_401_as_sign_in_failure_not_reachable() -> None:
    svc = _service_with(_FailingProbe("HTTP 401: Unauthorized", 401))
    conn = _registered(svc)
    by_kind = {c.kind: c for c in svc.run_checks(conn.erp_instance_id)}
    assert by_kind["sign_in"].outcome == "failed"
    assert by_kind["reachable"].outcome == "passed"  # we did reach the ERP
    assert svc.get(conn.erp_instance_id).health == "cant_sign_in"  # type: ignore[union-attr]


def test_run_checks_classifies_a_network_failure_as_unreachable_not_sign_in() -> None:
    svc = _service_with(_FailingProbe("cannot reach ERP: timed out", None))
    conn = _registered(svc)
    by_kind = {c.kind: c for c in svc.run_checks(conn.erp_instance_id)}
    assert by_kind["reachable"].outcome == "failed"
    assert by_kind["sign_in"].outcome == "not_run"  # never proven either way
    assert svc.get(conn.erp_instance_id).health == "unreachable"  # type: ignore[union-attr]


def test_run_checks_without_a_secret_is_not_run_not_failed() -> None:
    # No `auth_type` override needed: ODOO's catalog entry (`erp_catalog.py`) has a
    # `TARGET_SECRET` field regardless of what `auth_type` this erp_instance was given —
    # `needs_secret`/`is_live` read the catalog, not `auth_type`, for a cataloged ERP type.
    svc = _service_with(_FailingProbe("should never be called", None))
    conn = _registered(svc, secret=None)
    by_kind = {c.kind: c for c in svc.run_checks(conn.erp_instance_id)}
    assert by_kind["sign_in"].outcome == "not_run"
    assert by_kind["reachable"].outcome == "not_run"
    assert conn.health == "not_live"


def test_needs_secret_reads_the_catalog_not_auth_type_for_a_cataloged_erp() -> None:
    """NetSuite's own catalog entry is honestly `auth_type="NONE"` (it signs every request
    itself via OAuth1) but still has a `TARGET_SECRET` field — `needs_secret` must say
    `True` for it anyway, or a NetSuite erp_instance with no secret would never show
    `not_live`."""
    svc = _service()
    conn = svc.register(
        erp_type="NETSUITE",
        label="NetSuite",
        base_url="https://1234567.suitetalk.api.netsuite.com",
        credentials={"account_id": "1234567"},
        secret=None,
    )
    assert conn.auth_type == "NONE"
    assert conn.needs_secret is True
    assert conn.health == "not_live"


def test_paused_health_overrides_a_failed_check() -> None:
    svc = _service_with(_FailingProbe("HTTP 401: Unauthorized", 401))
    conn = _registered(svc)
    svc.run_checks(conn.erp_instance_id)
    svc.pause(conn.erp_instance_id)
    assert svc.get(conn.erp_instance_id).health == "paused"  # type: ignore[union-attr]


def test_record_check_updates_sending_or_reading_and_ignores_an_unknown_instance() -> None:
    svc = _service()
    conn = _registered(svc)
    svc.record_check(conn.erp_instance_id, "sending", "passed")
    checks = svc.get(conn.erp_instance_id).checks  # type: ignore[union-attr]
    assert checks["sending"].outcome == "passed"
    assert checks["sending"].at is not None
    svc.record_check(ErpInstanceId("inst_missing"), "sending", "failed")  # must not raise


def test_register_captures_secret_metadata_never_the_secret() -> None:
    svc = _service()
    conn = svc.register(
        erp_type="ODOO",
        label="Odoo EU-1",
        base_url="http://odoo:8069",
        credentials={},
        secret="raw-secret-eu1",
        saved_by="pat",
    )
    assert conn.secret_info is not None
    assert conn.secret_info.saved_by == "pat"
    assert conn.secret_info.last4 == "raw-secret-eu1"[-4:]


def test_register_omits_last4_for_a_short_secret() -> None:
    conn = _service().register(
        erp_type="ODOO", label="Odoo", base_url="http://odoo:8069", credentials={}, secret="abc"
    )
    assert conn.secret_info is not None
    assert conn.secret_info.last4 is None


def test_register_sets_environment_and_since_update_keeps_them_unless_given() -> None:
    # Not cataloged and `auth_type="NONE"` (the default): `needs_secret` falls back to
    # `auth_type`, so this erp_instance is live immediately with no secret at all.
    svc = _service()
    conn = svc.register(
        erp_type="A_CUSTOM_ERP",
        label="Custom",
        base_url="http://custom.example.com",
        credentials={},
        secret=None,
        environment="sandbox",
    )
    assert conn.environment == "sandbox"
    assert conn.since is not None
    updated = svc.update(
        conn.erp_instance_id,
        label="Custom",
        base_url="http://custom.example.com",
        credentials={},
        secret=None,
    )
    assert updated.environment == "sandbox"  # omitted on update -> unchanged
    assert updated.since == conn.since  # since is set once, at registration


def test_health_is_not_live_until_a_secret_is_saved_for_an_auth_type_that_needs_one() -> None:
    svc = _service()
    conn = svc.register(
        erp_type="ODOO",
        label="Odoo",
        base_url="http://odoo:8069",
        credentials={},
        secret=None,
        auth_type="BASIC",
    )
    assert conn.health == "not_live"
    updated = svc.update(
        conn.erp_instance_id,
        label="Odoo",
        base_url="http://odoo:8069",
        credentials={},
        secret="now-set",
    )
    assert updated.health == "working"


def test_update_with_a_new_secret_clears_a_stale_sign_in_failure() -> None:
    svc = _service_with(_FailingProbe("HTTP 401: Unauthorized", 401))
    conn = _registered(svc)
    svc.run_checks(conn.erp_instance_id)
    assert svc.get(conn.erp_instance_id).health == "cant_sign_in"  # type: ignore[union-attr]
    updated = svc.update(
        conn.erp_instance_id,
        label="Odoo EU-1",
        base_url="http://odoo:8069",
        credentials={},
        secret="a-corrected-secret",
    )
    assert "sign_in" not in updated.checks
    assert "reachable" not in updated.checks
    assert updated.health == "working"


def test_a_new_erp_instance_defaults_to_the_uis_own_standard_polling() -> None:
    conn = _registered(_service())
    assert conn.request_limit == 4
    assert conn.in_use_requests == 0
    assert conn.polling.batch_size == 50
    assert conn.polling.every_minutes == 15
    assert conn.polling.older_than_days == 14
    assert conn.polling.older_every_hours == 2


def test_set_request_limit_updates_and_persists() -> None:
    svc = _service()
    conn = _registered(svc)
    updated = svc.set_request_limit(conn.erp_instance_id, 10)
    assert updated.request_limit == 10
    assert svc.get(conn.erp_instance_id).request_limit == 10  # type: ignore[union-attr]


@pytest.mark.parametrize("out_of_range", [0, 21, -1])
def test_set_request_limit_rejects_outside_1_to_20(out_of_range: int) -> None:
    svc = _service()
    conn = _registered(svc)
    with pytest.raises(ValueError):
        svc.set_request_limit(conn.erp_instance_id, out_of_range)


def test_set_request_limit_on_an_unknown_erp_instance_raises() -> None:
    svc = _service()
    with pytest.raises(ErpInstanceNotFound):
        svc.set_request_limit(ErpInstanceId("inst_missing"), 5)


def test_track_request_is_a_real_in_flight_count_not_a_fabricated_one() -> None:
    svc = _service()
    conn = _registered(svc)
    assert svc.get(conn.erp_instance_id).in_use_requests == 0  # type: ignore[union-attr]
    with svc.track_request(conn.erp_instance_id):
        assert svc.get(conn.erp_instance_id).in_use_requests == 1  # type: ignore[union-attr]
        with svc.track_request(conn.erp_instance_id):
            assert svc.get(conn.erp_instance_id).in_use_requests == 2  # type: ignore[union-attr]
        assert svc.get(conn.erp_instance_id).in_use_requests == 1  # type: ignore[union-attr]
    assert svc.get(conn.erp_instance_id).in_use_requests == 0  # type: ignore[union-attr]


def test_track_request_decrements_even_when_the_wrapped_call_raises() -> None:
    svc = _service()
    conn = _registered(svc)
    with pytest.raises(RuntimeError), svc.track_request(conn.erp_instance_id):
        raise RuntimeError("the adapter call failed")
    assert svc.get(conn.erp_instance_id).in_use_requests == 0  # type: ignore[union-attr]


def test_complete_sign_in_sets_the_secret_and_makes_the_connection_live() -> None:
    svc = _service()
    conn = _registered(svc, secret=None)
    assert not conn.is_live

    updated = svc.complete_sign_in(conn.erp_instance_id, "the-real-password", saved_by="alex")

    assert updated.is_live
    assert updated.since is not None
    assert updated.secret_info is not None
    assert updated.secret_info.saved_by == "alex"


def test_complete_sign_in_clears_a_stale_failed_sign_in_check() -> None:
    svc = _service()
    conn = _registered(svc, secret=None)
    svc.record_check(conn.erp_instance_id, "sign_in", "failed", note="no secret yet")

    updated = svc.complete_sign_in(conn.erp_instance_id, "the-real-password")

    assert "sign_in" not in updated.checks


def test_complete_sign_in_on_an_unknown_erp_instance_raises() -> None:
    svc = _service()
    with pytest.raises(ErpInstanceNotFound):
        svc.complete_sign_in(ErpInstanceId("inst_missing"), "a-secret")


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
