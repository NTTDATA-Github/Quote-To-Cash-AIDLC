"""BE-17: `DocumentBackedProfileRepository` overlays a live Field Mapping document's `send`
rows onto the static builtin `Profile` — proves the overlay itself, in isolation from any
real HTTP transport (see `tests/integration/test_netsuite_engine_against_mock.py`/
`test_odoo_engine_against_fake_rpc.py` for the wire-level proof)."""

from __future__ import annotations

import json

import pytest

from src.modules.integration.erp.config_engine.domain.errors import classify_status
from src.modules.integration.erp.config_engine.domain.mapping import MappingError
from src.modules.integration.erp.config_engine.domain.models import (
    AuthConfig,
    BodyRule,
    ErrorRules,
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


def _rest_profile(errors: ErrorRules | None = None) -> Profile:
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
        errors=errors or ErrorRules(),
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


def _error_rule(statuses: list, action: str, message_contains: str | None = None) -> dict:
    return {
        "id": "e1",
        "match": {"statuses": statuses, "message_contains": message_contains},
        "action": action,
        "reseller_message": None,
        "silent_note": None,
        "built_in": False,
    }


def _approved_service(
    fields: list[dict], error_rules: list[dict] | None = None
) -> TypeDocumentService:
    svc = TypeDocumentService(MemoryTypeDocumentRepository(), MemoryInstanceOverrideRepository())
    content = {
        "fields": fields,
        "status_rules": [],
        "error_rules": error_rules or [],
        "retry": {},
    }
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


# ---------- BE-27: error-action rules ----------


def test_retry_backoff_rule_makes_an_otherwise_terminal_status_transient() -> None:
    """The static profile has no transient statuses at all — a live `retry_backoff` rule
    is the only reason this 418 is ever retried instead of rejecting the order outright."""
    builtin = _StaticBuiltin(_rest_profile(ErrorRules()))
    documents = _approved_service([], [_error_rule([418], "retry_backoff")])
    repo = DocumentBackedProfileRepository(builtin, documents)

    profile = repo.get("TESTERP")

    error = classify_status(profile.errors, 418, None)
    assert error.terminal is False
    # the static profile's own (empty) list is untouched by this read
    assert _rest_profile().errors.transient == []


def test_non_retry_action_forces_an_individually_listed_status_terminal() -> None:
    """The static profile already retries 503 — a live `stop_alert` rule overrides that
    for this erp_type, same "operator's approved document wins" principle as field
    mappings overriding the static request body."""
    builtin = _StaticBuiltin(_rest_profile(ErrorRules(transient=[503])))
    documents = _approved_service([], [_error_rule([503], "stop_alert")])
    repo = DocumentBackedProfileRepository(builtin, documents)

    profile = repo.get("TESTERP")

    error = classify_status(profile.errors, 503, None)
    assert error.terminal is True


def test_wildcard_transient_entry_is_left_alone() -> None:
    """A status only covered by the "5XX" wildcard can't be safely carved out of it — this
    documents the limitation rather than silently doing nothing useful."""
    builtin = _StaticBuiltin(_rest_profile(ErrorRules(transient=["5XX"])))
    documents = _approved_service([], [_error_rule([503], "stop_alert")])
    repo = DocumentBackedProfileRepository(builtin, documents)

    profile = repo.get("TESTERP")

    error = classify_status(profile.errors, 503, None)
    assert error.terminal is False  # still transient via the untouched "5XX" wildcard


def test_message_contains_rule_classifies_across_known_error_body_shapes() -> None:
    """`message_contains` is the one `ErrorMatch` field, besides `statuses`, an operator
    can actually author through `ErrorRuleForm` — wired by checking the extracted message
    against every known error-body shape, not just one ERP's own (NetSuite's, here)."""
    builtin = _StaticBuiltin(_rest_profile())
    documents = _approved_service(
        [], [_error_rule([], "retry_backoff", message_contains="temporarily unavailable")]
    )
    repo = DocumentBackedProfileRepository(builtin, documents)

    profile = repo.get("TESTERP")

    netsuite_shaped = {"o:errorDetails": [{"detail": "temporarily unavailable, try later"}]}
    error = classify_status(profile.errors, 400, netsuite_shaped)
    assert error.terminal is False

    unrelated_body = {"o:errorDetails": [{"detail": "invalid field value"}]}
    still_terminal = classify_status(profile.errors, 400, unrelated_body)
    assert still_terminal.terminal is True


def test_message_contains_rule_is_checked_before_the_static_profiles_own_body_rules() -> None:
    """The operator's approved rule wins over whatever the static profile would otherwise
    have classified this same message as — same "document overrides the static default"
    principle as a field mapping overriding the request body."""
    static_errors = ErrorRules(
        body_rules=[BodyRule(path="title", contains="rate limited", then="terminal")]
    )
    builtin = _StaticBuiltin(_rest_profile(static_errors))
    documents = _approved_service(
        [], [_error_rule([], "retry_backoff", message_contains="rate limited")]
    )
    repo = DocumentBackedProfileRepository(builtin, documents)

    profile = repo.get("TESTERP")

    error = classify_status(profile.errors, 429, {"title": "rate limited, slow down"})
    assert error.terminal is False  # the live rule's "transient", not the static "terminal"


def test_timeout_token_is_ignored_not_wired() -> None:
    """`"TIMEOUT"` names a network-level failure `classify_status` never sees (it only
    classifies HTTP responses) — present in `match.statuses` today without error, but
    inert until there's a call site for it."""
    builtin = _StaticBuiltin(_rest_profile())
    documents = _approved_service([], [_error_rule(["TIMEOUT"], "retry_backoff")])
    repo = DocumentBackedProfileRepository(builtin, documents)

    profile = repo.get("TESTERP")
    assert profile.errors == ErrorRules()


def test_no_error_rules_leaves_the_static_profile_unchanged() -> None:
    builtin = _StaticBuiltin(_rest_profile(ErrorRules(transient=[503])))
    documents = _approved_service([])
    repo = DocumentBackedProfileRepository(builtin, documents)

    assert repo.get("TESTERP") == _rest_profile(ErrorRules(transient=[503]))


# ---------- BE-32: the UI's lowercase `erpType` key vs. the adapter's uppercase key ----------


def test_document_saved_under_the_uis_lowercase_key_patches_a_real_uppercase_adapter_call() -> None:
    """The UI/chat only ever sends lowercase `erpType` (`erpTypes.ts`'s `typeId`), but a
    real registered connection's adapter is bound to the uppercase `erp_type` the registry
    uses (BE-32). `TypeDocumentService` must reconcile the two, or a document an operator
    saves through the real UI is silently invisible at real delivery time — exactly the gap
    BE-32 found live."""
    builtin = _StaticBuiltin(_rest_profile())
    svc = TypeDocumentService(MemoryTypeDocumentRepository(), MemoryInstanceOverrideRepository())
    content = {
        "fields": [_field("submit.body.po_number", {"from": "po_number"})],
        "status_rules": [],
        "error_rules": [],
        "retry": {},
    }
    svc.save_draft("testerp", json.dumps(content), base_version=0, author="alice")
    svc.approve_version("testerp", 1, approver="bob")
    repo = DocumentBackedProfileRepository(builtin, svc)

    # a real adapter (`registry.py`) always calls `.get()` with its own uppercase key
    profile = repo.get("TESTERP")

    assert profile.operations["submit"][0].body["po_number"] == {"from": "po_number"}
