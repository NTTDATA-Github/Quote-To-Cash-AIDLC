"""`OdooJsonRpcSender` auth-failure classification (BE-12): Odoo answers a bad login
inside a plain HTTP 200, so `_authenticate`/`_jsonrpc` must attach a synthetic
`status_code=401` themselves — nothing else in the executor can read HTTP status off an
Odoo failure."""

from __future__ import annotations

import pytest

from src.modules.integration.erp.application.ports import ErpTarget
from src.modules.integration.erp.config_engine.domain.errors import ProfileHttpError
from src.modules.integration.erp.config_engine.infrastructure.http_executor import (
    OdooJsonRpcSender,
)


def _target() -> ErpTarget:
    return ErpTarget(
        erp_type="ODOO",
        base_url="http://odoo:8069",
        credentials={"database": "odoo", "username": "admin"},
        secret="wrong-password",
    )


def test_a_falsy_uid_raises_with_a_synthetic_401() -> None:
    sender = OdooJsonRpcSender()
    sender._jsonrpc = lambda *a, **k: False  # type: ignore[method-assign]
    with pytest.raises(ProfileHttpError) as excinfo:
        sender._authenticate(_target(), "http://odoo:8069", 10.0, fresh=True)
    assert excinfo.value.status_code == 401
    assert excinfo.value.terminal is True
