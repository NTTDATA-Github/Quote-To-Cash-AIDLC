"""Configuration storage for the POC: one JSON file per profile and per instance.

A real product would keep these in a database with versions. Files keep the POC small and
let you read and diff every configuration in the repo.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .engine.merge import ConfigError, effective_profile
from .engine.models import Instance, Profile

CONFIG_DIR = Path(
    os.environ.get("POC_CONFIG_DIR", Path(__file__).resolve().parent.parent / "config")
)


class NotFound(LookupError):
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


def parse_profile(data: Any) -> Profile:
    try:
        return Profile.model_validate(data)
    except ValidationError as exc:
        raise Invalid(pydantic_issues(exc)) from exc


def parse_instance(data: Any) -> Instance:
    try:
        instance = Instance.model_validate(data)
    except ValidationError as exc:
        raise Invalid(pydantic_issues(exc)) from exc
    try:
        effective_profile(get_profile(instance.erp_type), instance)
    except NotFound as exc:
        raise Invalid([f"erp_type: no ERP profile called '{instance.erp_type}'"]) from exc
    except ConfigError as exc:
        raise Invalid(exc.issues) from exc
    except ValidationError as exc:
        raise Invalid(pydantic_issues(exc)) from exc
    return instance


def list_profiles() -> list[Profile]:
    return [Profile.model_validate(_read(p)) for p in sorted(_dir("profiles").glob("*.json"))]


def get_profile(code: str) -> Profile:
    path = _file("profiles", code)
    if not path.exists():
        raise NotFound(code)
    return Profile.model_validate(_read(path))


def save_profile(data: Any) -> Profile:
    profile = parse_profile(data)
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
    _write(_file("profiles", profile.erp_type), profile.model_dump(exclude_defaults=True))
    return profile


def list_instances() -> list[Instance]:
    return [Instance.model_validate(_read(p)) for p in sorted(_dir("instances").glob("*.json"))]


def get_instance(instance_id: str) -> Instance:
    path = _file("instances", instance_id)
    if not path.exists():
        raise NotFound(instance_id)
    return Instance.model_validate(_read(path))


def save_instance(data: Any) -> Instance:
    instance = parse_instance(data)
    _write(_file("instances", instance.instance_id), instance.model_dump(exclude_defaults=True))
    return instance


def sample_order() -> dict[str, Any]:
    return _read(CONFIG_DIR / "samples" / "order.json")
