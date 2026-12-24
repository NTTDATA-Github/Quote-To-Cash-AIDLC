"""BE-17: `DocumentBackedProfileRepository` overlays a live Field Mapping document's `send`
rows onto the static builtin `Profile` — proves the overlay itself, in isolation from any
real HTTP transport (see `tests/integration/test_netsuite_engine_against_mock.py`/
`test_odoo_engine_against_fake_rpc.py` for the wire-level proof)."""

from __future__ import annotations

import json

import pytest

from src.modules.integration.erp.config_engine.domain.mapping import MappingError
from src.modules.integration.erp.config_engine.domain.models import (
    AuthConfig,
    Profile,
    Step,
)
from src.modules.integration.erp.type_document.application.service import TypeDocumentService
from src.modules.integration.erp.type_document.infrastructure.document_backed_profiles import (
    DocumentBackedProfileRepository,
)
from src.modules.integration.erp.type_document.infrastructure.memory import (
    MemoryInstanceOverrideRepository,
    MemoryTypeDocumentRepository,
)


def _rest_profile() -> Profile:
    return Profile(
        erp_type="TESTERP",
        name="Test",
        api_style="REST_JSON",
        auth=AuthConfig(allowed_methods=["NONE"], default="NONE"),
        operations={
            "submit": [
                Step(
                    name="create",
                    method="POST",
                    path="/orders",
                    body={
                        "entity": {"id": {"from": "erp_customer_id"}},
                        "externalId": {"from": "order_id"},
                    },
                )
            ],
            "fetch_status": [Step(name="get", path="/orders/{erp_order_id}")],
        },
    )


def _jsonrpc_profile() -> Profile:
    return Profile(
        erp_type="TESTERP",
        name="Test",
        api_style="JSON_RPC",
        auth=AuthConfig(allowed_methods=["NONE"], default="NONE"),
        operations={
            "submit": [
                Step(
                    name="create",
                    rpc_model="sale.order",
                    rpc_action="create",
                    args=[[{"partner_id": {"from": "erp_customer_id"}}], {}],
                )
            ],
            "fetch_status": [Step(name="find", rpc_model="sale.order", rpc_action="search_read")],
        },
    )


class _StaticBuiltin:
    def __init__(self, profile: Profile) -> None:
        self._profile = profile

    def get(self, erp_type: str, connection_id: str | None = None) -> Profile | None:
        return self._profile if erp_type == "TESTERP" else None


def _field(technical_name: str, rule: dict) -> dict:
    return {
        "id": "f1",
        "direction": "send",
        "target": "customer_po",
        "technical_name": technical_name,
        "transform": "copy",
        "rule": rule,
        "missing": None,
        "examples": [],
    }


def _approved_service(fields: list[dict]) -> TypeDocumentService:
    svc = TypeDocumentService(MemoryTypeDocumentRepository(), MemoryInstanceOverrideRepository())
    content = {"fields": fields, "status_rules": [], "error_rules": [], "retry": {}}
    svc.save_draft("TESTERP", json.dumps(content), base_version=0, author="alice")
    svc.approve_version("TESTERP", 1, approver="bob")
    return svc


def test_no_live_document_returns_the_static_profile_unchanged() -> None:
    builtin = _StaticBuiltin(_rest_profile())
    documents = TypeDocumentService(
        MemoryTypeDocumentRepository(), MemoryInstanceOverrideRepository()
    )
    repo = DocumentBackedProfileRepository(builtin, documents)
    assert repo.get("TESTERP") == _rest_profile()


def test_body_path_overlay_patches_the_request_body() -> None:
    builtin = _StaticBuiltin(_rest_profile())
    documents = _approved_service([_field("submit.body.po_number", {"from": "po_number"})])
    repo = DocumentBackedProfileRepository(builtin, documents)

    profile = repo.get("TESTERP")

    body = profile.operations["submit"][0].body
    assert body["po_number"] == {"from": "po_number"}
    # untouched: the static profile's own fields for this operation stay exactly as they were
    assert body["entity"] == {"id": {"from": "erp_customer_id"}}
    assert body["externalId"] == {"from": "order_id"}
    # the static profile this came from is never mutated (the builtin repo may cache it)
    assert _rest_profile().operations["submit"][0].body.get("po_number") is None


def test_args_path_overlay_patches_a_json_rpc_profile() -> None:
    builtin = _StaticBuiltin(_jsonrpc_profile())
    documents = _approved_service(
        [_field("submit.args.0.0.client_order_ref", {"from": "order_id"})]
    )
    repo = DocumentBackedProfileRepository(builtin, documents)

    profile = repo.get("TESTERP")

    fields = profile.operations["submit"][0].args[0][0]
    assert fields["client_order_ref"] == {"from": "order_id"}
    assert fields["partner_id"] == {"from": "erp_customer_id"}


def test_unknown_operation_raises_loudly_not_skipped() -> None:
    builtin = _StaticBuiltin(_rest_profile())
    documents = _approved_service([_field("no_such_operation.body.x", {"const": "x"})])
    repo = DocumentBackedProfileRepository(builtin, documents)

    with pytest.raises(MappingError):
        repo.get("TESTERP")


def test_malformed_technical_name_raises_loudly() -> None:
    builtin = _StaticBuiltin(_rest_profile())
    documents = _approved_service([_field("not_a_path", {"const": "x"})])
    repo = DocumentBackedProfileRepository(builtin, documents)

    with pytest.raises(MappingError):
        repo.get("TESTERP")


def test_out_of_range_list_index_raises_loudly() -> None:
    builtin = _StaticBuiltin(_jsonrpc_profile())
    documents = _approved_service([_field("submit.args.9.0.x", {"const": "x"})])
    repo = DocumentBackedProfileRepository(builtin, documents)

    with pytest.raises(MappingError):
        repo.get("TESTERP")


def test_read_direction_fields_are_never_applied() -> None:
    builtin = _StaticBuiltin(_rest_profile())
    read_field = _field("fetch_status.body.status", {"from": "status"})
    read_field["direction"] = "read"
    documents = _approved_service([read_field])
    repo = DocumentBackedProfileRepository(builtin, documents)

    profile = repo.get("TESTERP")
    assert profile == _rest_profile()
