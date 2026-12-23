"""Proves the per-line `Resolution` mechanism: one query per candidate value, fail-closed
for a required resolution (an unknown SKU), graceful-omit for an optional one (a tax code
that doesn't match), `collect: "first"` vs `"all"`, and that a resolved value flows into the
submit body via an ordinary `{"from": ...}` rule — including through a list index
(`lines.0.item_id`)."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

from src.modules.integration.erp.application.ports import ErpTarget
from src.modules.integration.erp.config_engine.application.engine_adapter import (
    ConfigEngineAdapter,
)
from src.modules.integration.erp.config_engine.application.ports import RawResponse
from src.modules.integration.erp.config_engine.domain.models import (
    AuthConfig,
    ErrorRules,
    Profile,
    Resolution,
    Step,
)

_ITEM_IDS = {"ANVIL": 42}
_TAX_IDS = {"TX1": 9}  # TX2 deliberately unresolved


class FakeSender:
    def send(self, *, method, url, headers, body, timeout, target, auth_method):
        path, query = urlsplit(url).path, parse_qs(urlsplit(url).query)
        if path == "/items":
            item_id = _ITEM_IDS.get(query["sku"][0])
            return RawResponse(200, {}, {"id": item_id}) if item_id else RawResponse(404, {}, None)
        if path == "/taxes":
            tax_id = _TAX_IDS.get(query["code"][0])
            return RawResponse(200, {}, {"id": tax_id}) if tax_id else RawResponse(404, {}, None)
        if path == "/orders" and method == "POST":
            self.last_order_body = body
            return RawResponse(201, {}, {"id": "SO-1"})
        raise AssertionError(f"unexpected request: {method} {path}")


class FakeJsonRpc:
    def call(self, **kwargs):
        raise AssertionError("JSON_RPC not used by this profile")


def _profile() -> Profile:
    return Profile(
        erp_type="TESTERP",
        name="Test ERP",
        api_style="REST_JSON",
        auth=AuthConfig(allowed_methods=["NONE"], default="NONE"),
        operations={
            "submit": [
                Step(
                    name="create",
                    method="POST",
                    path="/orders",
                    body={
                        "line_item_id": {"from": "lines.0.item_id"},
                        "line_tax_ids": {"from": "lines.0.tax_ids"},
                    },
                    extract={"erp_order_id": "id"},
                )
            ],
        },
        unsupported={"fetch_status": "not exercised by this test"},
        line_resolutions=[
            Resolution(
                name="item_id",
                values_from="product_key",
                collect="first",
                on_missing="fail",
                missing_message="unknown SKU '{value}'",
                operation=[
                    Step(
                        name="lookup_item",
                        path="/items",
                        query={"sku": "{value}"},
                        extract={"result": "id"},
                        not_found_ok=True,
                    )
                ],
            ),
            Resolution(
                name="tax_ids",
                values_from="tax_codes",
                collect="all",
                on_missing="omit",
                operation=[
                    Step(
                        name="lookup_tax",
                        path="/taxes",
                        query={"code": "{value}"},
                        extract={"result": "id"},
                        not_found_ok=True,
                    )
                ],
            ),
        ],
        errors=ErrorRules(),
    )


def _adapter() -> ConfigEngineAdapter:
    profile = _profile()
    return ConfigEngineAdapter(
        "TESTERP",
        profiles=type("Repo", (), {"get": staticmethod(lambda erp_type: profile)})(),
        sender=FakeSender(),
        jsonrpc=FakeJsonRpc(),
    )


def test_resolution_first_and_all_and_list_index() -> None:
    adapter = _adapter()
    order_payload = {
        "lines": [
            {
                "line_id": "L1",
                "product_key": "ANVIL",
                "quantity": 2,
                "tax_rates": [{"code": "TX1"}, {"code": "TX2"}],
            }
        ]
    }
    result = adapter.submit(
        ErpTarget(erp_type="TESTERP", base_url="http://fake", credentials={}, secret=""),
        order_payload,
    )
    assert result.success, result.error
    assert result.erp_order_id == "SO-1"
    assert adapter._sender.last_order_body == {"line_item_id": 42, "line_tax_ids": [9]}


def test_resolution_fail_closed_on_unknown_sku() -> None:
    adapter = _adapter()
    order_payload = {"lines": [{"line_id": "L1", "product_key": "UNKNOWN", "quantity": 1}]}
    result = adapter.submit(
        ErpTarget(erp_type="TESTERP", base_url="http://fake", credentials={}, secret=""),
        order_payload,
    )
    assert not result.success
    assert result.terminal
    assert "UNKNOWN" in result.error


if __name__ == "__main__":
    test_resolution_first_and_all_and_list_index()
    test_resolution_fail_closed_on_unknown_sku()
    print("ok")
