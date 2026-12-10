"""Live preview: builds a request from a half-filled instance and says where each part came from."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.engine.live import live_request, settings_usage
from app.engine.models import Profile
from app.main import app

CONFIG = Path(__file__).resolve().parent.parent / "config"


def _json(*parts: str) -> dict[str, Any]:
    return json.loads(CONFIG.joinpath(*parts).read_text(encoding="utf-8"))


SAP = Profile.model_validate(_json("profiles", "sap_s4.json"))
ORDER = _json("samples", "order.json")


def _sources(result: dict[str, Any]) -> dict[str, str]:
    return {p["text"]: p["source"] for p in result["url_parts"]}


def test_url_parts_name_their_source() -> None:
    result = live_request(SAP, _json("instances", "sap-eu.json"), ORDER)
    assert result["url"] == (
        "https://my300456-api.s4hana.example.com/sap/opu/odata/sap/API_SALES_ORDER_SRV/"
        "A_SalesOrder?sap-client=100"
    )
    sources = _sources(result)
    assert sources["https://my300456-api.s4hana.example.com"] == "base_url"
    assert sources["sap-client="] == "settings.sap_client"
    assert sources["100"] == "settings.sap_client"
    assert result["issues"] == []


def test_typing_a_setting_changes_the_url() -> None:
    data = _json("instances", "sap-eu.json")
    data["settings"]["sap_client"] = "200"
    assert live_request(SAP, data, ORDER)["url"].endswith("?sap-client=200")
    del data["settings"]["sap_client"]  # optional and empty: parameter not sent
    assert "sap-client" not in live_request(SAP, data, ORDER)["url"]


def test_half_filled_instance_shows_markers_instead_of_failing() -> None:
    data = {"erp_type": "SAP_S4", "auth_method": "BASIC", "settings": {}, "lookups": {}}
    result = live_request(SAP, data, ORDER)
    assert result["url_parts"][0] == {
        "text": "‹missing: base URL›",
        "source": "base_url",
        "missing": "1",
    }
    assert result["body"]["SalesOrganization"] == "‹missing: settings.sales_org›"
    assert result["body"]["to_Item"][0]["Material"] == "‹no list: materials›"
    assert any("Sales organization" in i for i in result["issues"])
    assert any("Base URL is empty" in i for i in result["issues"])


def test_body_fields_name_their_source_and_lookup() -> None:
    fields = {
        f["target"]: f
        for f in live_request(SAP, _json("instances", "sap-us.json"), ORDER)["body_fields"]
    }
    assert fields["SalesOrganization"]["source"] == "settings.sales_org"
    assert fields["PurchaseOrderByCustomer"]["source"] == "order.client_reference"
    assert fields["to_Item[].Material"] == {
        "target": "to_Item[].Material",
        "source": "order.product_key",
        "lookup": "materials",
    }


def test_settings_usage_explains_why_each_setting_exists() -> None:
    usage = settings_usage(SAP)
    assert usage["sap_client"] == ["every URL: ?sap-client=…"]
    assert usage["sales_org"] == ["Create sales order: body SalesOrganization"]
    assert usage["timeout_seconds"] == ["request timeout"]


def test_read_status_uses_sample_erp_order_id() -> None:
    result = live_request(SAP, _json("instances", "sap-us.json"), ORDER, operation="fetch_status")
    assert "A_SalesOrder('1000123')" in result["url"]
    assert result["reads"]["process"] == "d.OverallSDProcessStatus"


def test_preview_endpoints() -> None:
    client = TestClient(app)
    data = _json("instances", "sap-eu.json")
    data["base_url"] = "https://typing.example.com"
    result = client.post("/api/preview/instance", json={"instance": data}).json()
    assert result["url"].startswith("https://typing.example.com/")

    profile = client.post(
        "/api/preview/profile", json={"profile": _json("profiles", "sap_s4.json")}
    ).json()
    assert profile["url"].startswith("https://erp.example.com/")
    assert profile["body"]["to_Item"][0]["Material"] == "‹materials code for NW-LAP-14›"

    broken = client.post("/api/preview/profile", json={"profile": {"erp_type": "X"}}).json()
    assert broken["available"] is False and broken["issues"]
