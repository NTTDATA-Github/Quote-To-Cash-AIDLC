"""Configuration logic against the sample SAP and NetSuite configurations."""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import store
from app.engine.mapping import MappingError
from app.engine.merge import ConfigError, describe_differences, effective_profile, merge_patch
from app.engine.models import Instance, Profile
from app.engine.preview import build_request, map_status, mapping_rows

CONFIG = Path(__file__).resolve().parent.parent / "config"


def _json(*parts: str) -> dict[str, Any]:
    return json.loads(CONFIG.joinpath(*parts).read_text(encoding="utf-8"))


@pytest.fixture
def sap() -> Profile:
    return Profile.model_validate(_json("profiles", "sap_s4.json"))


@pytest.fixture
def netsuite() -> Profile:
    return Profile.model_validate(_json("profiles", "netsuite.json"))


@pytest.fixture
def order() -> dict[str, Any]:
    return _json("samples", "order.json")


def _instance(name: str, **changes: Any) -> Instance:
    data = _json("instances", f"{name}.json")
    data.update(changes)
    return Instance.model_validate(data)


# ---- merge ---------------------------------------------------------------------------------


def test_merge_patch_merges_objects_and_null_removes() -> None:
    base = {"a": 1, "b": {"c": 2, "d": 3}}
    assert merge_patch(base, {"b": {"c": 9, "d": None}, "e": 5}) == {"a": 1, "b": {"c": 9}, "e": 5}
    assert base == {"a": 1, "b": {"c": 2, "d": 3}}  # the profile itself is never changed


def test_eu_differences_are_listed(sap: Profile) -> None:
    assert describe_differences(_instance("sap-eu").override) == [
        "operations.submit.body.YY1_EndCustomer_SDH",
        "operations.fetch_status.query.$select",
        "operations.fetch_status.extract.delivery_block",
        "status_rules_extra (1 rule)",
    ]
    assert describe_differences(_instance("sap-us").override) == []


def test_instance_cannot_change_paths_or_login_rules(sap: Profile) -> None:
    bad = _instance(
        "sap-us",
        override={"operations": {"submit": {"path": "/z"}}, "errors": {"terminal": [418]}},
    )
    with pytest.raises(ConfigError) as exc:
        effective_profile(sap, bad)
    assert sorted(exc.value.issues) == [
        "'errors' cannot be changed per instance; change it on the ERP profile",
        "operations.submit.path cannot be changed per instance; only body, query and extract can",
    ]


def test_login_method_must_be_allowed_by_profile(sap: Profile) -> None:
    with pytest.raises(ConfigError, match="BEARER_TOKEN' is not allowed"):
        effective_profile(sap, _instance("sap-us", auth_method="BEARER_TOKEN"))


def test_required_setting_is_enforced(sap: Profile) -> None:
    data = _json("instances", "sap-us.json")
    del data["settings"]["sales_org"]
    with pytest.raises(ConfigError, match="Sales organization"):
        effective_profile(sap, Instance.model_validate(data))


# ---- validation of the configuration itself ----------------------------------------------------


def test_profile_without_order_id_extract_is_rejected() -> None:
    data = _json("profiles", "sap_s4.json")
    data["operations"]["submit"]["extract"] = {}
    with pytest.raises(store.Invalid) as exc:
        store.parse_profile(data)
    assert "Submit order must say where the ERP order ID is" in exc.value.issues[0]


def test_typo_in_profile_is_an_error_not_ignored() -> None:
    data = _json("profiles", "netsuite.json")
    data["operations"]["submit"]["bodyy"] = {}
    with pytest.raises(store.Invalid) as exc:
        store.parse_profile(data)
    assert any("bodyy" in issue for issue in exc.value.issues)


def test_bad_extract_path_is_rejected() -> None:
    data = _json("profiles", "sap_s4.json")
    data["operations"]["submit"]["extract"]["erp_order_id"] = "d.[["
    with pytest.raises(store.Invalid, match="not a valid path"):
        store.parse_profile(data)


def test_secrets_are_refused_in_settings() -> None:
    data = _json("instances", "sap-us.json")
    data["settings"]["password"] = "hunter2"
    with pytest.raises(store.Invalid, match="secrets do not belong in settings"):
        store.parse_instance(data)


# ---- dry run: SAP ------------------------------------------------------------------------------


def test_sap_us_request(sap: Profile, order: dict[str, Any]) -> None:
    request = build_request(sap, _instance("sap-us"), order)
    assert request["method"] == "POST"
    assert request["url"] == (
        "https://my300123-api.s4hana.example.com/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder"
    )
    assert request["body"] == {
        "SalesOrderType": "OR",
        "SalesOrganization": "1710",
        "DistributionChannel": "10",
        "OrganizationDivision": "00",
        "SoldToParty": "10100007",
        "PurchaseOrderByCustomer": "CDW-PO-10422",
        "CustomerPurchaseOrderDate": "/Date(1741046400000)/",
        "to_Item": [
            {
                "SalesOrderItem": "10",
                "Material": "TG11-LAP14",
                "RequestedQuantity": "25",
                "RequestedQuantityUnit": "PC",
            },
            {
                "SalesOrderItem": "20",
                "Material": "TG12-DOCKU4",
                "RequestedQuantity": "25",
                "RequestedQuantityUnit": "PC",
            },
        ],
    }
    assert request["headers"]["Authorization"].startswith("Basic ••••")
    assert request["steps_before"][0].startswith("Fetch a CSRF token")
    assert request["erp_order_id_from"] == "d.SalesOrder"


def test_sap_eu_differs_only_where_configured(sap: Profile, order: dict[str, Any]) -> None:
    us = build_request(sap, _instance("sap-us"), order)["body"]
    eu_request = build_request(sap, _instance("sap-eu"), order)
    eu = eu_request["body"]
    assert eu["SalesOrganization"] == "1010"
    assert eu["DistributionChannel"] == "20"
    assert eu["YY1_EndCustomer_SDH"] == "Lakeside Medical Group"
    assert eu_request["url"].endswith("A_SalesOrder?sap-client=100")
    assert eu_request["headers"]["Authorization"].startswith("Bearer ••••")
    changed = {k for k in eu.keys() | us.keys() if eu.get(k) != us.get(k)}
    assert changed == {"SalesOrganization", "DistributionChannel", "YY1_EndCustomer_SDH"}


def test_unknown_product_stops_the_order(sap: Profile, order: dict[str, Any]) -> None:
    order["lines"][1]["product_key"] = "NW-MON-27"
    with pytest.raises(MappingError, match="'NW-MON-27' is not in the 'materials' lookup list"):
        build_request(sap, _instance("sap-us"), order)


def test_too_long_po_number_is_caught(sap: Profile, order: dict[str, Any]) -> None:
    order["client_reference"] = "CDW-PO-" + "9" * 40
    with pytest.raises(MappingError, match="the ERP accepts at most 35"):
        build_request(sap, _instance("sap-us"), order)


def test_unmapped_unit_is_caught(sap: Profile, order: dict[str, Any]) -> None:
    order["lines"][0]["unit_of_measure"] = "Pallet"
    with pytest.raises(MappingError, match="no value mapping for 'Pallet'"):
        build_request(sap, _instance("sap-us"), order)


def test_odata_filter_escapes_quotes(sap: Profile, order: dict[str, Any]) -> None:
    order["client_reference"] = "PO-1' or '1' eq '1"
    request = build_request(sap, _instance("sap-us"), order, operation="find_existing")
    # Each ' is doubled, so the value cannot end the OData string early; then URL-encoded.
    assert "%27PO-1%27%27%20or%20%27%271%27%27%20eq%20%27%271%27%20and" in request["url"]


def test_mapping_rows_mark_overridden_fields(sap: Profile, order: dict[str, Any]) -> None:
    instance = _instance("sap-eu")
    rows = mapping_rows(sap, instance, build_request(sap, instance, order)["body"])
    by_target = {row["target"]: row for row in rows}
    assert by_target["YY1_EndCustomer_SDH"]["origin"] == "Overridden"
    assert by_target["to_Item[].Material"] == {
        "target": "to_Item[].Material",
        "source": "product_key",
        "how": ["required", "look up in 'materials'"],
        "values": ["TG11-LAP14", "TG12-DOCKU4"],
        "origin": "Standard",
    }


# ---- dry run: NetSuite -------------------------------------------------------------------------


def test_netsuite_request(netsuite: Profile, order: dict[str, Any]) -> None:
    request = build_request(netsuite, _instance("netsuite-prod"), order)
    assert request["url"] == (
        "https://1234567.suitetalk.api.netsuite.example.com/services/rest/record/v1/salesOrder"
    )
    assert request["body"] == {
        "externalId": "ord_91c2",
        "entity": {"id": "10100007"},
        "otherRefNum": "CDW-PO-10422",
        "shipAddress": "200 Harbor Way, 1011 AB Amsterdam",
        "item": {
            "items": [
                {"item": {"id": "201"}, "quantity": 25, "rate": 1180},
                {"item": {"id": "202"}, "quantity": 25, "rate": 189},
            ]
        },
    }
    assert request["headers"]["Authorization"].startswith("OAuth realm=")
    assert request["erp_order_id_from"] == {"header": "location", "pattern": r"/salesOrder/(\d+)$"}
    assert request["steps_before"] == ["Run the duplicate check (find_existing) before creating"]


def test_netsuite_override_can_remove_a_field(netsuite: Profile, order: dict[str, Any]) -> None:
    instance = _instance(
        "netsuite-prod",
        override={"operations": {"submit": {"body": {"shipAddress": None}}}},
    )
    body = build_request(netsuite, instance, order)["body"]
    assert "shipAddress" not in body
    rows = mapping_rows(netsuite, instance, body)
    assert {"target": "shipAddress", "origin": "Removed"}.items() <= rows[-1].items()


# ---- status rules ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fields", "status", "rule"),
    [
        ({"process": "A", "billing": "A", "rejection": "A", "credit": "A"}, "CONFIRMED", 4),
        ({"process": "C", "billing": "C", "rejection": "A", "credit": "A"}, "CLOSED", 2),
        ({"process": "C", "billing": "A", "rejection": "C", "credit": "A"}, "CANCELLED", 1),
        ({"process": "A", "billing": "A", "rejection": "A", "credit": "B"}, "NO_CHANGE", 3),
        ({"process": "", "billing": "", "rejection": "", "credit": ""}, "NO_CHANGE", None),
    ],
)
def test_sap_status_rules(
    sap: Profile, fields: dict[str, str], status: str, rule: int | None
) -> None:
    result = map_status(sap, _instance("sap-us"), fields)
    assert (result["status"], result["rule_number"]) == (status, rule)


def test_eu_delivery_block_rule_is_checked_first(sap: Profile) -> None:
    fields = {
        "process": "A",
        "billing": "A",
        "rejection": "A",
        "credit": "A",
        "delivery_block": "01",
    }
    eu = map_status(sap, _instance("sap-eu"), fields)
    assert (eu["status"], eu["origin"], eu["rule_number"]) == ("NO_CHANGE", "instance", 1)
    assert map_status(sap, _instance("sap-us"), fields)["status"] == "CONFIRMED"


def test_netsuite_status_ignores_case_and_spaces(netsuite: Profile) -> None:
    result = map_status(netsuite, _instance("netsuite-prod"), {"status": "  pending fulfillment "})
    assert result["status"] == "CONFIRMED"


# ---- storage and API ---------------------------------------------------------------------------


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    shutil.copytree(CONFIG, tmp_path / "config")
    monkeypatch.setattr(store, "CONFIG_DIR", tmp_path / "config")
    from app.main import app

    return TestClient(app)


def test_profile_change_that_breaks_an_instance_is_refused(api: TestClient) -> None:
    profile = api.get("/api/profiles/SAP_S4").json()
    profile["auth"] = {"allowed_methods": ["BASIC"], "default": "BASIC"}
    response = api.put("/api/profiles/SAP_S4", json=profile)
    assert response.status_code == 422
    assert response.json()["issues"][0] == "this change would break existing instances"
    assert "sap-eu" in response.json()["issues"][1]


def test_instance_round_trip_and_dry_run(api: TestClient) -> None:
    instance = api.get("/api/instances/sap-us").json()["instance"]
    instance["settings"]["dist_channel"] = "30"
    assert api.put("/api/instances/sap-us", json=instance).status_code == 200
    saved = api.get("/api/instances/sap-us").json()["instance"]
    assert saved["settings"]["dist_channel"] == "30"

    order = api.get("/api/sample-order").json()
    result = api.post("/api/dry-run", json={"instance": saved, "order": order}).json()
    assert result["ok"] is True
    assert result["request"]["body"]["DistributionChannel"] == "30"


def test_dry_run_reports_mapping_errors(api: TestClient) -> None:
    instance = api.get("/api/instances/netsuite-prod").json()["instance"]
    order = api.get("/api/sample-order").json()
    order = copy.deepcopy(order)
    order["lines"][0]["product_key"] = "UNKNOWN"
    result = api.post("/api/dry-run", json={"instance": instance, "order": order}).json()
    assert result["ok"] is False
    assert "'UNKNOWN' is not in the 'items' lookup list" in result["error"]


def test_status_test_endpoint(api: TestClient) -> None:
    instance = api.get("/api/instances/sap-eu").json()["instance"]
    result = api.post(
        "/api/status-test",
        json={"instance": instance, "fields": {"process": "A", "delivery_block": "01"}},
    ).json()
    assert result["result"]["status"] == "NO_CHANGE"
    assert result["inputs"] == ["process", "billing", "rejection", "credit", "delivery_block"]


def test_all_sample_configurations_are_valid() -> None:
    for profile in store.list_profiles():
        assert profile.erp_type in {"SAP_S4", "NETSUITE"}
    for instance in store.list_instances():
        store.parse_instance(instance.model_dump())


# ---- operator journeys: add, copy, delete -------------------------------------------------------


def test_login_settings_are_required_for_the_chosen_method(sap: Profile) -> None:
    data = _json("instances", "sap-eu.json")
    del data["settings"]["client_id"]
    with pytest.raises(ConfigError, match=r"'Client ID' \(client_id\) is needed"):
        effective_profile(sap, Instance.model_validate(data))


def test_lookup_list_used_by_profile_must_exist_on_instance(sap: Profile) -> None:
    with pytest.raises(ConfigError, match="lookup list 'materials' is used by the ERP profile"):
        effective_profile(sap, _instance("sap-us", lookups={}))


def test_new_erp_type_from_blank_then_first_instance(api: TestClient) -> None:
    draft = api.post("/api/profiles/draft", json={"erp_type": "acme_erp", "name": "Acme ERP"})
    assert draft.status_code == 200
    profile = draft.json()
    assert profile["erp_type"] == "ACME_ERP"
    assert api.post("/api/profiles", json=profile).status_code == 201
    assert api.post("/api/profiles", json=profile).status_code == 409  # code already used

    form = api.get("/api/profiles/ACME_ERP/instance-form").json()
    assert form["allowed_methods"] == ["BEARER_TOKEN"]
    assert form["login_secret"] == {"BEARER_TOKEN": "Token"}
    assert form["lookups"] == []

    instance = {
        "instance_id": "acme-test",
        "label": "Acme ERP, test",
        "erp_type": "ACME_ERP",
        "base_url": "https://acme.example.com",
        "auth_method": "BEARER_TOKEN",
    }
    assert api.post("/api/instances", json=instance).status_code == 201
    order = api.get("/api/sample-order").json()
    result = api.post("/api/dry-run", json={"instance": instance, "order": order}).json()
    assert result["ok"] is True
    assert result["request"]["url"] == "https://acme.example.com/api/sales-orders"
    assert result["request"]["body"]["poNumber"] == "CDW-PO-10422"


def test_copy_from_existing_erp_type(api: TestClient) -> None:
    draft = api.post(
        "/api/profiles/draft",
        json={"erp_type": "SAP_S4_PCE", "name": "SAP S/4HANA, private", "copy_from": "SAP_S4"},
    ).json()
    assert draft["erp_type"] == "SAP_S4_PCE"
    assert draft["operations"]["submit"]["path"].endswith("/A_SalesOrder")
    assert api.post("/api/profiles", json=draft).status_code == 201
    form = api.get("/api/profiles/SAP_S4_PCE/instance-form").json()
    assert form["lookups"] == ["materials"]
    assert form["settings"]["sales_org"]["required"] is True
    assert form["login_settings"]["OAUTH2_CLIENT_CREDENTIALS"] == {
        "token_url": "Token URL",
        "client_id": "Client ID",
    }


def test_new_instance_is_validated_against_its_erp_type(api: TestClient) -> None:
    instance = {
        "instance_id": "sap-apac",
        "label": "Northwind SAP, APAC",
        "erp_type": "SAP_S4",
        "base_url": "https://apac.example.com",
        "auth_method": "BASIC",
        "settings": {"username": "PORTAL"},
    }
    response = api.post("/api/instances", json=instance)
    assert response.status_code == 422
    issues = response.json()["issues"]
    assert any("Sales organization" in i for i in issues)
    assert any("lookup list 'materials'" in i for i in issues)

    instance["settings"]["sales_org"] = "2010"
    instance["lookups"] = {"materials": {"NW-LAP-14": "TG11-LAP14"}}
    assert api.post("/api/instances", json=instance).status_code == 201
    assert api.post("/api/instances", json=instance).status_code == 409


def test_delete_instance_and_erp_type(api: TestClient) -> None:
    refused = api.delete("/api/profiles/NETSUITE")
    assert refused.status_code == 422
    assert "still has instances (netsuite-prod)" in refused.json()["issues"][0]
    assert api.delete("/api/instances/netsuite-prod").status_code == 204
    assert api.delete("/api/profiles/NETSUITE").status_code == 204
    assert [p["erp_type"] for p in api.get("/api/profiles").json()] == ["SAP_S4"]


def test_starting_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(store, "CONFIG_DIR", tmp_path / "empty")
    from app.main import app

    client = TestClient(app)
    assert client.get("/api/profiles").json() == []
    assert client.get("/api/instances").json() == []
    assert client.get("/api/sample-order").json()["order_id"] == "ord_0001"
