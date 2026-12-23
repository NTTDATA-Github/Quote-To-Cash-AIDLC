"""BE-08's additions to `mapping.py`: the `condition` transform (`cases`) and the
`missing` policy (`leave_empty` is the pre-existing default, `hold`, `use_connection_setting`).
"""

from __future__ import annotations

import pytest

from src.modules.integration.erp.config_engine.domain.mapping import (
    MISSING,
    HoldForReview,
    MappingError,
    Scope,
    build,
)


def _scope(**root: object) -> Scope:
    return Scope([root, {"settings": {"default_warehouse": "WH-1"}}])


def test_cases_first_match_wins() -> None:
    spec = {
        "cases": [
            {"when": {"status": ["pending"]}, "then": {"const": "WAITING"}},
            {"when": {"status": ["done"]}, "then": {"const": "DONE"}},
        ],
        "otherwise": {"const": "UNKNOWN"},
    }
    assert build(spec, _scope(status="Done")) == "DONE"  # case matching is case-insensitive
    assert build(spec, _scope(status="pending")) == "WAITING"
    assert build(spec, _scope(status="other")) == "UNKNOWN"


def test_cases_no_match_no_otherwise_is_missing() -> None:
    spec = {"cases": [{"when": {"status": ["pending"]}, "then": {"const": "WAITING"}}]}
    assert build(spec, _scope(status="done")) is MISSING


def test_unset_is_always_missing() -> None:
    assert build({"unset": True}, _scope(x="anything")) is MISSING


def test_missing_leave_empty_is_the_default() -> None:
    assert build({"from": "nope"}, _scope()) is MISSING


def test_missing_hold_raises_non_terminal() -> None:
    with pytest.raises(HoldForReview) as exc_info:
        build({"from": "nope", "missing": "hold"}, _scope())
    assert exc_info.value.terminal is False


def test_missing_use_connection_setting() -> None:
    spec = {
        "from": "nope",
        "missing": "use_connection_setting",
        "missing_setting": "default_warehouse",
    }
    assert build(spec, _scope()) == "WH-1"


def test_missing_use_connection_setting_unconfigured_is_terminal() -> None:
    spec = {"from": "nope", "missing": "use_connection_setting", "missing_setting": "no_such_key"}
    with pytest.raises(MappingError):
        build(spec, _scope())
