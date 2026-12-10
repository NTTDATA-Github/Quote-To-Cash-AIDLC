"""Configuration storage for the POC: one JSON file per profile and per instance.

A real product would keep these in a database with versions. Files keep the POC small and
let you read and diff every configuration in the repo.

Set ``POC_CONFIG_DIR`` to an empty folder to start with no configuration at all.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .engine.merge import ConfigError, effective_profile, lookups_used
from .engine.models import LOGIN_SECRET, LOGIN_SETTINGS, Instance, Profile

CONFIG_DIR = Path(
    os.environ.get("POC_CONFIG_DIR", Path(__file__).resolve().parent.parent / "config")
)

# Used when the config folder has no sample order, e.g. when starting empty.
_DEFAULT_ORDER: dict[str, Any] = {
    "order_id": "ord_0001",
    "client_reference": "PO-0001",
    "erp_customer_id": "C-100",
    "ship_to": "1 Example Street, 1000 AA Example City",
    "parties": {"end_customer_name": "Example Customer"},
    "lines": [
        {
            "line_id": "1",
            "product_key": "SKU-1",
            "quantity": "2",
            "unit_of_measure": "Unit",
            "unit_price": {"amount": "10.00", "currency": "EUR"},
        }
    ],
}


class NotFound(LookupError):
    pass


class Conflict(ValueError):
    pass


class Invalid(ValueError):
    def __init__(self, issues: list[str]) -> None:
        super().__init__("; ".join(issues))
        self.issues = issues


def _dir(kind: str) -> Path:
    return CONFIG_DIR / kind


def _file(kind: str, key: str) -> Path:
    # Keys are validated by the models (upper-case codes, lower-case ids), so no path tricks.
    return _dir(kind) / f"{key.lower()}.json"


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def pydantic_issues(exc: ValidationError) -> list[str]:
    issues = []
    for err in exc.errors():
        where = ".".join(str(part) for part in err["loc"])
        message = err["msg"].removeprefix("Value error, ")
        issues.append(f"{where}: {message}" if where else message)
    return issues


# ---- profiles ----------------------------------------------------------------------------------


def parse_profile(data: Any) -> Profile:
    try:
        return Profile.model_validate(data)
    except ValidationError as exc:
        raise Invalid(pydantic_issues(exc)) from exc


def list_profiles() -> list[Profile]:
    return [Profile.model_validate(_read(p)) for p in sorted(_dir("profiles").glob("*.json"))]


def get_profile(code: str) -> Profile:
    path = _file("profiles", code)
    if not path.exists():
        raise NotFound(code)
    return Profile.model_validate(_read(path))


def _check_instances_still_valid(profile: Profile) -> None:
    problems = []
    for instance in list_instances():
        if instance.erp_type != profile.erp_type:
            continue
        try:
            effective_profile(profile, instance)
        except ConfigError as exc:
            problems += [f"instance '{instance.instance_id}': {issue}" for issue in exc.issues]
    if problems:
        raise Invalid(["this change would break existing instances", *problems])


def save_profile(data: Any) -> Profile:
    profile = parse_profile(data)
    if not _file("profiles", profile.erp_type).exists():
        raise NotFound(profile.erp_type)
    _check_instances_still_valid(profile)
    _write(_file("profiles", profile.erp_type), profile.model_dump(exclude_defaults=True))
    return profile


def create_profile(data: Any) -> Profile:
    profile = parse_profile(data)
    if _file("profiles", profile.erp_type).exists():
        raise Conflict(f"an ERP type with code '{profile.erp_type}' already exists")
    _write(_file("profiles", profile.erp_type), profile.model_dump(exclude_defaults=True))
    return profile


def delete_profile(code: str) -> None:
    profile = get_profile(code)
    used_by = [i.instance_id for i in list_instances() if i.erp_type == profile.erp_type]
    if used_by:
        raise Invalid(
            [f"'{profile.name}' still has instances ({', '.join(used_by)}); delete them first"]
        )
    _file("profiles", profile.erp_type).unlink()


def profile_template(erp_type: str, name: str) -> dict[str, Any]:
    """The smallest valid profile: create an order, read its status, one status rule."""
    return {
        "erp_type": erp_type,
        "name": name,
        "api_style": "REST_JSON",
        "auth": {"allowed_methods": ["BEARER_TOKEN"], "default": "BEARER_TOKEN"},
        "instance_settings": {"timeout_seconds": {"label": "Timeout (seconds)", "default": 20}},
        "operations": {
            "submit": {
                "method": "POST",
                "path": "/api/sales-orders",
                "body": {
                    "reference": {"from": "order_id", "required": True},
                    "customer": {"from": "erp_customer_id", "required": True},
                    "poNumber": {"from": "client_reference"},
                    "lines": {
                        "each": "lines",
                        "map": {
                            "sku": {"from": "product_key", "required": True},
                            "qty": {"from": "quantity", "format": "number", "required": True},
                        },
                    },
                },
                "extract": {"erp_order_id": "id"},
            },
            "fetch_status": {
                "method": "GET",
                "path": "/api/sales-orders/{erp_order_id}",
                "extract": {"status": "status"},
                "not_found_status": 404,
            },
        },
        "status_rules": [
            {"when": {"status": ["cancelled"]}, "then": "CANCELLED"},
            {"when": {"status": ["closed", "invoiced"]}, "then": "CLOSED"},
            {"when": {"status": ["confirmed"]}, "then": "CONFIRMED"},
        ],
        "errors": {"transient": [429, 500, 502, 503, 504, "TIMEOUT"], "terminal": [400, 404, 422]},
    }


def copy_profile(source_code: str, erp_type: str, name: str) -> dict[str, Any]:
    data = get_profile(source_code).model_dump(exclude_defaults=True)
    data = copy.deepcopy(data)
    data["erp_type"], data["name"] = erp_type, name
    return data


# ---- instances ---------------------------------------------------------------------------------


def parse_instance(data: Any) -> Instance:
    try:
        instance = Instance.model_validate(data)
    except ValidationError as exc:
        raise Invalid(pydantic_issues(exc)) from exc
    try:
        effective_profile(get_profile(instance.erp_type), instance)
    except NotFound as exc:
        raise Invalid([f"erp_type: no ERP type called '{instance.erp_type}'"]) from exc
    except ConfigError as exc:
        raise Invalid(exc.issues) from exc
    except ValidationError as exc:
        raise Invalid(pydantic_issues(exc)) from exc
    return instance


def list_instances() -> list[Instance]:
    return [Instance.model_validate(_read(p)) for p in sorted(_dir("instances").glob("*.json"))]


def get_instance(instance_id: str) -> Instance:
    path = _file("instances", instance_id)
    if not path.exists():
        raise NotFound(instance_id)
    return Instance.model_validate(_read(path))


def save_instance(data: Any) -> Instance:
    instance = parse_instance(data)
    if not _file("instances", instance.instance_id).exists():
        raise NotFound(instance.instance_id)
    _write(_file("instances", instance.instance_id), instance.model_dump(exclude_defaults=True))
    return instance


def create_instance(data: Any) -> Instance:
    instance = parse_instance(data)
    if _file("instances", instance.instance_id).exists():
        raise Conflict(f"an instance with ID '{instance.instance_id}' already exists")
    _write(_file("instances", instance.instance_id), instance.model_dump(exclude_defaults=True))
    return instance


def delete_instance(instance_id: str) -> None:
    get_instance(instance_id)
    _file("instances", instance_id).unlink()


def instance_form(code: str) -> dict[str, Any]:
    """Everything the UI needs to draw the Add instance form for one ERP type."""
    profile = get_profile(code)
    return {
        "erp_type": profile.erp_type,
        "name": profile.name,
        "allowed_methods": profile.auth.allowed_methods,
        "default_method": profile.auth.default,
        "login_settings": {m: LOGIN_SETTINGS[m] for m in profile.auth.allowed_methods},
        "login_secret": {m: LOGIN_SECRET[m] for m in profile.auth.allowed_methods},
        "settings": {
            key: spec.model_dump(exclude_none=True)
            for key, spec in profile.instance_settings.items()
        },
        "lookups": sorted(lookups_used(profile)),
    }


def sample_order() -> dict[str, Any]:
    path = CONFIG_DIR / "samples" / "order.json"
    return _read(path) if path.exists() else copy.deepcopy(_DEFAULT_ORDER)
