"""Combines an ERP profile with one instance's differences (its override)."""

from __future__ import annotations

import copy
from typing import Any

from .mapping import is_rule
from .models import LOGIN_SETTINGS, Instance, Profile, StatusRule

# Merge note: a rule in an override is merged key by key too, so overriding
# {"from": "a", "max_length": 35} with {"from": "b"} keeps max_length. Use null to drop a key.

# What an instance may change. Everything else (paths, login, error rules) belongs to the
# ERP profile, so a change there is visible to, and tested for, every instance.
_OVERRIDABLE_OPERATION_KEYS = frozenset({"body", "query", "extract"})


class ConfigError(ValueError):
    def __init__(self, issues: list[str]) -> None:
        super().__init__("; ".join(issues))
        self.issues = issues


def lookups_used(profile: Profile) -> set[str]:
    """Names of the lookup lists the profile's mapping rules refer to, e.g. 'materials'."""
    found: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if isinstance(value.get("lookup"), str):
                found.add(value["lookup"])
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    for op in profile.operations.values():
        walk(op.body)
    return found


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
    """The profile an order for this instance actually uses. Raises ``ConfigError``."""
    issues = instance_issues(profile, instance)
    if issues:
        raise ConfigError(issues)
    return combine(profile, instance)


def combine(profile: Profile, instance: Instance) -> Profile:
    """Apply the instance's override to the profile, without the completeness checks.
    Only the parts of the override that are allowed are applied."""
    ops_patch = {
        name: {k: v for k, v in patch.items() if k in _OVERRIDABLE_OPERATION_KEYS}
        for name, patch in (instance.override.get("operations") or {}).items()
        if name in profile.operations and isinstance(patch, dict)
    }
    merged = merge_patch(profile.model_dump(), {"operations": ops_patch})
    extra_rules = instance.override.get("status_rules_extra") or []
    extra = [
        StatusRule.model_validate({**rule, "origin": "instance"})
        for rule in (extra_rules if isinstance(extra_rules, list) else [])
    ]
    result = Profile.model_validate(merged)
    result.status_rules = [*extra, *result.status_rules]
    return result


def instance_issues(profile: Profile, instance: Instance) -> list[str]:
    """Everything that stops this instance from being used with this profile."""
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
    for key, label in LOGIN_SETTINGS[instance.auth_method].items():
        declared = profile.instance_settings.get(key)
        missing = instance.settings.get(key) in (None, "")
        has_default = declared is not None and declared.default is not None
        already_reported = declared is not None and declared.required
        if missing and not has_default and not already_reported:
            issues.append(f"setting '{label}' ({key}) is needed for the chosen login method")
    for table in sorted(lookups_used(profile)):
        if table not in instance.lookups:
            issues.append(
                f"lookup list '{table}' is used by the ERP profile but missing on this instance"
            )
    issues += override_issues(profile, instance.override)
    return issues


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
