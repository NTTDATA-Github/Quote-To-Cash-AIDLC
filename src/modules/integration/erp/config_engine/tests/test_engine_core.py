"""Covers the fixes made after the first advisor review of the engine promotion:
idempotency-before-resolution, `MISSING` propagating through list literals instead of
leaking the sentinel into a JSON body, the `per_item`/`grouped` read-join conventions, and
that `test_connection`/`fetch_order` are bound only when a profile defines them."""

from __future__ import annotations

from urllib.parse import urlsplit

from src.modules.integration.erp.application.ports import ErpTarget
from src.modules.integration.erp.config_engine.application.engine_adapter import (
    ConfigEngineAdapter,
)
from src.modules.integration.erp.config_engine.application.ports import RawResponse, TransportError
from src.modules.integration.erp.config_engine.application.reads import run_list_operation
from src.modules.integration.erp.config_engine.domain.extract import run_extract
from src.modules.integration.erp.config_engine.domain.mapping import MISSING, Scope, build
from src.modules.integration.erp.config_engine.domain.models import (
    AuthConfig,
    ErrorRules,
    ListExtract,
    Profile,
    RequiredField,
    Step,
)

_TARGET = ErpTarget(erp_type="TESTERP", base_url="http://fake", credentials={}, secret="")


class _RecordingSender:
    def __init__(self, responses):
        self.responses = responses
        self.calls: list[str] = []
        self.timeouts: list[float] = []

    def send(self, *, method, url, headers, body, timeout, target, auth_method):
        path = urlsplit(url).path
        self.calls.append(path)
        self.timeouts.append(timeout)
        response = self.responses[path]
        if isinstance(response, Exception):
            raise response
        return response


class _NoRpc:
    def call(self, **kwargs):
        raise AssertionError("not used")


class _RecordingRpc:
    def __init__(self, result):
        self.result = result
        self.timeouts: list[float] = []

    def call(self, *, target, base_url, model, action, args, timeout):
        self.timeouts.append(timeout)
        return self.result


def test_find_existing_short_circuits_before_resolution() -> None:
    """A redelivered order that already exists must return success without ever running
    the per-line `Resolution` queries, even if a line's SKU would now fail to resolve."""
    sender = _RecordingSender({"/orders/by-ref": RawResponse(200, {}, {"id": "SO-1"})})
    profile = Profile(
        erp_type="TESTERP",
        name="Test",
        api_style="REST_JSON",
        auth=AuthConfig(allowed_methods=["NONE"], default="NONE"),
        operations={
            "find_existing": [
                Step(name="find", path="/orders/by-ref", extract={"erp_order_id": "id"})
            ],
            "submit": [
                Step(name="create", path="/orders", method="POST", extract={"erp_order_id": "id"})
            ],
        },
        unsupported={"fetch_status": "n/a"},
        line_resolutions=[],
        errors=ErrorRules(),
    )
    adapter = ConfigEngineAdapter(
        "TESTERP",
        profiles=type("Repo", (), {"get": staticmethod(lambda t: profile)})(),
        sender=sender,
        jsonrpc=_NoRpc(),
    )
    result = adapter.submit(_TARGET, {"lines": [{"product_key": "UNKNOWN", "quantity": 1}]})
    assert result.success
    assert result.erp_order_id == "SO-1"
    assert sender.calls == ["/orders/by-ref"]  # "/orders" (create) and any resolution never ran


def test_missing_list_item_omits_the_whole_list() -> None:
    """A many2many-style list literal (Odoo's `[(6, 0, [tax_ids])]`) must never carry the
    `MISSING` sentinel through to the built value when a nested rule has no data — the
    parent key should simply be omitted, not sent as `[[6, 0, <object MISSING>]]`."""
    scope = Scope([{}])
    spec = [6, 0, {"from": "resolved_tax_ids"}]
    assert build(spec, scope) is MISSING

    # Nested inside a sibling key, the empty "tax_id" is itself omitted — and since that
    # leaves the whole wrapper with nothing in it, the wrapper is omitted too (NetSuite's
    # `units`/`taxCode: {"id": ...}` shape: never sent as an empty object).
    wrapped = {"other": "x", "tax_id": [6, 0, {"from": "resolved_tax_ids"}]}
    assert build(wrapped, scope) == {"other": "x"}
    assert build({"tax_id": [6, 0, {"from": "resolved_tax_ids"}]}, scope) is MISSING


def test_each_map_drops_only_the_missing_item() -> None:
    scope = Scope([{"ids": [{"id": 1}, {}, {"id": 3}]}])
    spec = {"each": "ids", "map": {"from": "id"}}
    assert build(spec, scope) == [1, 3]


def test_per_item_read_join() -> None:
    sender = _RecordingSender(
        {
            "/orders": RawResponse(
                200, {}, {"orders": [{"erp_order_id": "1"}, {"erp_order_id": "2"}]}
            ),
            "/orders/1/lines": RawResponse(200, {}, {"lines": [{"sku": "A"}]}),
            "/orders/2/lines": RawResponse(200, {}, {"lines": [{"sku": "B"}]}),
        }
    )
    profile = Profile(
        erp_type="TESTERP",
        name="Test",
        api_style="REST_JSON",
        auth=AuthConfig(allowed_methods=["NONE"], default="NONE"),
        operations={
            "fetch_partner_orders": [
                Step(
                    name="list",
                    path="/orders",
                    save_as="primary",
                    extract={
                        "records": ListExtract(
                            list_path="orders", fields={"erp_order_id": "erp_order_id"}
                        )
                    },
                ),
                Step(
                    name="lines",
                    path="/orders/{erp_order_id}/lines",
                    each="primary.records",
                    save_as="lines",
                    extract={"records": ListExtract(list_path="lines", fields={"sku": "sku"})},
                ),
            ],
            "submit": [Step(name="noop")],
        },
        unsupported={"fetch_status": "n/a"},
        list_join="per_item",
        errors=ErrorRules(),
    )

    scope = Scope([{}, {"settings": {}, "today": "2026-01-01"}])
    rows = run_list_operation(
        profile,
        "fetch_partner_orders",
        scope,
        sender=sender,
        jsonrpc=_NoRpc(),
        target=_TARGET,
        timeout=5.0,
    )
    assert [r["erp_order_id"] for r in rows] == ["1", "2"]
    assert rows[0]["lines"] == [{"sku": "A"}]
    assert rows[1]["lines"] == [{"sku": "B"}]


def test_grouped_read_join() -> None:
    sender = _RecordingSender(
        {
            "/orders": RawResponse(
                200, {}, {"orders": [{"erp_order_id": "1"}, {"erp_order_id": "2"}]}
            ),
            "/lines": RawResponse(
                200,
                {},
                {
                    "lines": [
                        {"erp_order_id": "1", "sku": "A"},
                        {"erp_order_id": "2", "sku": "B"},
                    ]
                },
            ),
        }
    )
    profile = Profile(
        erp_type="TESTERP",
        name="Test",
        api_style="REST_JSON",
        auth=AuthConfig(allowed_methods=["NONE"], default="NONE"),
        operations={
            "fetch_partner_orders": [
                Step(
                    name="list",
                    path="/orders",
                    save_as="primary",
                    extract={
                        "records": ListExtract(
                            list_path="orders",
                            fields={"erp_order_id": "erp_order_id", "_join_key": "erp_order_id"},
                        )
                    },
                ),
                Step(
                    name="lines",
                    path="/lines",
                    save_as="lines",
                    extract={
                        "records": ListExtract(
                            list_path="lines",
                            fields={"_join_key": "erp_order_id", "sku": "sku"},
                            group_by="_join_key",
                        )
                    },
                ),
            ],
            "submit": [Step(name="noop")],
        },
        unsupported={"fetch_status": "n/a"},
        list_join="grouped",
        errors=ErrorRules(),
    )
    scope = Scope([{}, {"settings": {}, "today": "2026-01-01"}])
    rows = run_list_operation(
        profile,
        "fetch_partner_orders",
        scope,
        sender=sender,
        jsonrpc=_NoRpc(),
        target=_TARGET,
        timeout=5.0,
    )
    assert rows[0]["lines"] == [{"sku": "A"}]
    assert rows[1]["lines"] == [{"sku": "B"}]


def test_network_failure_is_always_transient() -> None:
    """Every hand-written adapter treats a timeout/connection failure as transient
    unconditionally — there is no profile knob for it (unlike an HTTP status)."""
    sender = _RecordingSender({"/orders": TransportError("timed out", kind="TIMEOUT")})
    profile = Profile(
        erp_type="TESTERP",
        name="Test",
        api_style="REST_JSON",
        auth=AuthConfig(allowed_methods=["NONE"], default="NONE"),
        operations={"submit": [Step(name="create", path="/orders", method="POST")]},
        unsupported={"fetch_status": "n/a"},
        errors=ErrorRules(transient=[]),  # even an empty transient list doesn't matter
    )
    adapter = ConfigEngineAdapter(
        "TESTERP",
        profiles=type("Repo", (), {"get": staticmethod(lambda t: profile)})(),
        sender=sender,
        jsonrpc=_NoRpc(),
    )
    result = adapter.submit(_TARGET, {"lines": []})
    assert result.success is False
    assert result.terminal is False


def test_required_field_checked_before_line_resolution() -> None:
    """A missing/invalid customer id must be reported before a line's `Resolution` query
    even runs — matching every hand-written adapter's own submit() order."""
    sender = _RecordingSender({})
    profile = Profile(
        erp_type="TESTERP",
        name="Test",
        api_style="REST_JSON",
        auth=AuthConfig(allowed_methods=["NONE"], default="NONE"),
        operations={"submit": [Step(name="create", path="/orders", method="POST")]},
        unsupported={"fetch_status": "n/a"},
        require_before_submit=[
            RequiredField(
                name="erp_customer_id",
                format="integer",
                missing_message="no erp_customer_id on the order",
                invalid_message="erp_customer_id is not valid",
            )
        ],
        line_resolutions=[],
        errors=ErrorRules(),
    )
    adapter = ConfigEngineAdapter(
        "TESTERP",
        profiles=type("Repo", (), {"get": staticmethod(lambda t: profile)})(),
        sender=sender,
        jsonrpc=_NoRpc(),
    )
    missing = adapter.submit(_TARGET, {"lines": [{"product_key": "X", "quantity": 1}]})
    assert missing.success is False
    assert missing.error == "no erp_customer_id on the order"
    invalid = adapter.submit(_TARGET, {"erp_customer_id": "abc", "lines": []})
    assert invalid.error == "erp_customer_id is not valid"
    assert sender.calls == []  # never reached the create step either time


def test_pick_where_filters_rows_a_non_filtering_server_returned() -> None:
    """A server that ignores its own filter (SAP's mock) returns every row regardless —
    `pick_where` must still pick only the one matching the scope value."""
    scope = Scope([{"erp_order_id": "2"}])
    spec = ListExtract(
        list_path="rows",
        fields={"status": "status"},
        pick_where={"id": "erp_order_id"},
    )
    body = {"rows": [{"id": "1", "status": "A"}, {"id": "2", "status": "B"}]}
    assert run_extract({"records": spec}, body=body, headers={}, scope=scope) == {
        "records": [{"status": "B"}]
    }


def test_bad_jmespath_function_call_is_skipped_not_raised() -> None:
    """`abs()` on a null/string quantity raises inside jmespath — that must drop just the
    one field, not crash the whole extraction (every hand-written adapter tolerates a bad
    row the same way)."""
    spec = ListExtract(list_path="rows", fields={"quantity": "abs(quantity)"})
    body = {"rows": [{"quantity": None}, {"quantity": -2}]}
    result = run_extract({"records": spec}, body=body, headers={}, scope=None)
    assert result == {"records": [{"quantity": None}, {"quantity": 2}]}


def test_optional_methods_bound_only_when_profile_defines_them() -> None:
    with_tc = Profile(
        erp_type="A",
        name="A",
        api_style="REST_JSON",
        auth=AuthConfig(allowed_methods=["NONE"], default="NONE"),
        operations={
            "test_connection": [Step(name="ping", path="/ping")],
            "submit": [Step(name="noop")],
        },
        unsupported={"fetch_status": "n/a"},
        errors=ErrorRules(),
    )
    without_tc = with_tc.model_copy(update={"operations": {"submit": [Step(name="noop")]}})

    a = ConfigEngineAdapter(
        "A",
        profiles=type("R", (), {"get": staticmethod(lambda t: with_tc)})(),
        sender=_RecordingSender({}),
        jsonrpc=_NoRpc(),
    )
    b = ConfigEngineAdapter(
        "B",
        profiles=type("R", (), {"get": staticmethod(lambda t: without_tc)})(),
        sender=_RecordingSender({}),
        jsonrpc=_NoRpc(),
    )
    assert getattr(a, "test_connection", None) is not None
    assert getattr(b, "test_connection", None) is None
    assert getattr(a, "fetch_order", None) is None


def test_connection_timeout_override_reaches_the_sender() -> None:
    """BE-18: `ErpInstance.timeout_seconds`, threaded onto `ErpTarget` by the resolver,
    must reach the real per-request call — not just sit stored and unused."""
    sender = _RecordingSender({"/ping": RawResponse(200, {}, {})})
    profile = Profile(
        erp_type="TESTERP",
        name="Test",
        api_style="REST_JSON",
        auth=AuthConfig(allowed_methods=["NONE"], default="NONE"),
        operations={"submit": [Step(name="create", path="/ping", extract={"erp_order_id": "id"})]},
        unsupported={"fetch_status": "n/a"},
        errors=ErrorRules(),
    )
    adapter = ConfigEngineAdapter(
        "TESTERP",
        profiles=type("Repo", (), {"get": staticmethod(lambda t: profile)})(),
        sender=sender,
        jsonrpc=_NoRpc(),
        timeout_seconds=10.0,
    )
    default_target = ErpTarget(
        erp_type="TESTERP", base_url="http://fake", credentials={}, secret=""
    )
    overridden_target = ErpTarget(
        erp_type="TESTERP",
        base_url="http://fake",
        credentials={},
        secret="",
        timeout_seconds=45.0,
    )
    adapter.submit(default_target, {"lines": []})
    adapter.submit(overridden_target, {"lines": []})
    assert sender.timeouts == [10.0, 45.0]


def test_json_rpc_connection_timeout_override_reaches_the_sender() -> None:
    """Same guarantee as `test_connection_timeout_override_reaches_the_sender` above, for
    a JSON-RPC profile, via `run_request_live` (BE-18's Request Tester call path, as
    opposed to `submit`) — the override must reach `JsonRpcSender.call` too, not just the
    REST `HttpSender.send`."""
    rpc = _RecordingRpc({"records": []})
    profile = Profile(
        erp_type="TESTERP",
        name="Test",
        api_style="JSON_RPC",
        auth=AuthConfig(allowed_methods=["NONE"], default="NONE"),
        operations={
            "submit": [Step(name="create", rpc_model="test.model", rpc_action="create", args=[{}])],
            "find_existing": [
                Step(name="find", rpc_model="test.model", rpc_action="search_read", args=[[], {}])
            ],
        },
        unsupported={"fetch_status": "n/a"},
        errors=ErrorRules(),
    )
    adapter = ConfigEngineAdapter(
        "TESTERP",
        profiles=type("Repo", (), {"get": staticmethod(lambda t: profile)})(),
        sender=_RecordingSender({}),
        jsonrpc=rpc,
        timeout_seconds=10.0,
    )
    overridden_target = ErpTarget(
        erp_type="TESTERP",
        base_url="http://fake",
        credentials={},
        secret="",
        timeout_seconds=45.0,
    )
    adapter.run_request_live(
        overridden_target,
        "find_existing",
        {"order_id": "x"},
        sender=_RecordingSender({}),
        jsonrpc=rpc,
    )
    assert rpc.timeouts == [45.0]


if __name__ == "__main__":
    test_find_existing_short_circuits_before_resolution()
    test_missing_list_item_omits_the_whole_list()
    test_each_map_drops_only_the_missing_item()
    test_per_item_read_join()
    test_grouped_read_join()
    test_network_failure_is_always_transient()
    test_required_field_checked_before_line_resolution()
    test_pick_where_filters_rows_a_non_filtering_server_returned()
    test_bad_jmespath_function_call_is_skipped_not_raised()
    test_optional_methods_bound_only_when_profile_defines_them()
    test_connection_timeout_override_reaches_the_sender()
    print("ok")
