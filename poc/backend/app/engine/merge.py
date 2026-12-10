"""Combines an ERP profile with one instance's differences (its override)."""

from __future__ import annotations

import copy
from typing import Any

from .mapping import is_rule
from .models import Instance, Profile, StatusRule

# Merge note: a rule in an override is merged key by key too, so overriding
# {"from": "a", "max_length": 35} with {"from": "b"} keeps max_length. Use null to drop a key.

# What an instance may change. Everything else (paths, login, error rules) belongs to the
# ERP profile, so a change there is visible to, and tested for, every instance.
_OVERRIDABLE_OPERATION_KEYS = frozenset({"body", "query", "extract"})


class ConfigError(ValueError):
    def __init__(self, issues: list[str]) -> None:
        super().__init__("; ".join(issues))
        self.issues = issues


def merge_patch(target: Any, patch: Any) -> Any:
    """JSON Merge Patch (RFC 7386): objects merge key by key, ``null`` removes a key."""
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)
    result = copy.deepcopy(target) if isinstance(target, dict) else {}
    for key, value in patch.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = merge_patch(result.get(key), value)
    return result


def override_issues(profile: Profile, override: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    for key, value in override.items():
        if key == "status_rules_extra":
            if not isinstance(value, list):
                issues.append("status_rules_extra must be a list of rules")
            continue
        if key != "operations":
            issues.append(f"'{key}' cannot be changed per instance; change it on the ERP profile")
            continue
        if not isinstance(value, dict):
            issues.append("'operations' in an override must be an object")
            continue
        for op_name, op_patch in value.items():
            if op_name not in profile.operations:
                issues.append(f"operations.{op_name}: the ERP profile has no such operation")
                continue
            if not isinstance(op_patch, dict):
                issues.append(f"operations.{op_name} in an override must be an object")
                continue
            for op_key in op_patch:
                if op_key not in _OVERRIDABLE_OPERATION_KEYS:
                    issues.append(
                        f"operations.{op_name}.{op_key} cannot be changed per instance; "
                        "only body, query and extract can"
                    )
    return issues


def effective_profile(profile: Profile, instance: Instance) -> Profile:
    """The profile an order for this instance actually uses."""
    issues: list[str] = []
    if instance.erp_type != profile.erp_type:
        issues.append(
            f"instance is for '{instance.erp_type}' but the profile is '{profile.erp_type}'"
        )
    if instance.auth_method not in profile.auth.allowed_methods:
        issues.append(
            f"login method '{instance.auth_method}' is not allowed by the profile; "
            f"allowed: {', '.join(profile.auth.allowed_methods)}"
        )
    for key, spec in profile.instance_settings.items():
        if spec.required and instance.settings.get(key) in (None, "") and spec.default is None:
            issues.append(f"setting '{spec.label}' ({key}) is required for this ERP type")
    issues += override_issues(profile, instance.override)
    if issues:
        raise ConfigError(issues)

    merged = merge_patch(
        profile.model_dump(), {"operations": instance.override.get("operations", {})}
    )
    extra = [
        StatusRule.model_validate({**rule, "origin": "instance"})
        for rule in instance.override.get("status_rules_extra", [])
    ]
    result = Profile.model_validate(merged)
    result.status_rules = [*extra, *result.status_rules]
    return result


def describe_differences(override: dict[str, Any]) -> list[str]:
    """One readable line per thing this instance changes, for display."""
    lines: list[str] = []

    def walk(value: Any, path: str) -> None:
        if isinstance(value, dict) and value and not is_rule(value):
            for key, child in value.items():
                walk(child, f"{path}.{key}" if path else key)
        elif value is None:
            lines.append(f"{path} (removed)")
        else:
            lines.append(path)

    walk(override.get("operations", {}), "operations" if override.get("operations") else "")
    rules = override.get("status_rules_extra") or []
    if rules:
        lines.append(f"status_rules_extra ({len(rules)} rule{'s' if len(rules) != 1 else ''})")
    return [line for line in lines if line]
