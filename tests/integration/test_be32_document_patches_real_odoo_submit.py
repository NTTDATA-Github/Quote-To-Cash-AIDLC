"""BE-32: a `TypeDocument` saved under the UI's lowercase `erpType` key must actually patch
a real order submitted through the real, uppercase-keyed adapter (`registry.py`'s "ODOO") -
not just be readable back through `fieldMappings`. This is the wire-level proof the ticket's
own AC3 asks for; `type_document/tests/test_document_backed_profiles.py` already proves the
overlay mechanism in isolation, and `test_odoo_engine_against_fake_rpc.py` already proves the
engine's own request-building in isolation - this is the one place both are exercised
together, the same way a real delivery does.

Field/rule copied from `scripts/seed_demo.py`'s real "odoo-po-ref" seed (BE-30): maps the
order's `client_reference` onto `origin`, a real, otherwise-unused `sale.order` field - a
visible, realistic patch to assert on, not a synthetic field name invented for this test.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import patch

from src.modules.integration.erp.application.ports import ErpTarget
from src.modules.integration.erp.config_engine.application.engine_adapter import (
    ConfigEngineAdapter,
)
from src.modules.integration.erp.config_engine.infrastructure.builtin_profiles import (
    BuiltinProfileRepository,
)
from src.modules.integration.erp.config_engine.infrastructure.http_executor import (
    OdooJsonRpcSender,
    RestHttpSender,
)
from src.modules.integration.erp.type_document.application.service import TypeDocumentService
from src.modules.integration.erp.type_document.infrastructure.document_backed_profiles import (
    DocumentBackedProfileRepository,
)
from src.modules.integration.erp.type_document.infrastructure.memory import (
    MemoryInstanceOverrideRepository,
    MemoryTypeDocumentRepository,
)

_TARGET = ErpTarget(
    erp_type="ODOO",
    base_url="http://odoo",
    credentials={"database": "odoo", "username": "admin"},
    secret="x",
)


class _FakeOdoo:
    """Just enough of real Odoo's JSON-RPC surface for one `submit` to complete: login,
    `search_read` (idempotency check, empty - no existing order), `create` (captured), and
    `read` (the id back). Mirrors `test_odoo_engine_against_fake_rpc.py`'s own fake at the
    same depth, trimmed to only what this one scenario calls."""

    def __init__(self) -> None:
        self.create_args: dict[str, Any] = {}

    def __call__(self, request: Any, timeout: float | None = None) -> _FakeResponse:
        payload = json.loads(request.data)
        params = payload["params"]
        if params["service"] == "common":
            return _FakeResponse({"jsonrpc": "2.0", "id": 1, "result": 1})  # uid
        _db, _uid, _secret, model, action, *rest = params["args"]
        positional = rest[0] if rest else []
        if model == "sale.order" and action == "search_read":
            result: Any = []
        elif model == "sale.order" and action == "create":
            self.create_args.update(positional[0])
            result = 42
        elif model == "sale.order" and action == "read":
            result = [{"name": "S00001"}]
        else:
            raise AssertionError(f"unexpected call: {model}.{action} {positional}")
        return _FakeResponse({"jsonrpc": "2.0", "id": 1, "result": result})


class _FakeResponse:
    def __init__(self, body: dict[str, Any]) -> None:
        self._body = json.dumps(body).encode("utf-8")

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def read(self) -> bytes:
        return self._body


def test_a_document_saved_under_the_lowercase_ui_key_patches_a_real_submitted_odoo_order() -> None:
    documents = TypeDocumentService(
        MemoryTypeDocumentRepository(), MemoryInstanceOverrideRepository()
    )
    content = {
        "fields": [
            {
                "id": "odoo-po-ref",
                "direction": "send",
                "target": "Customer PO reference",
                "technical_name": "submit.args.0.0.origin",
                "transform": "copy",
                "rule": {"from": "client_reference"},
                "missing": None,
                "examples": [],
            }
        ],
        "status_rules": [],
        "error_rules": [],
        "retry": {},
    }
    # The UI/chat always saves under the lowercase `typeId` (BE-32's own finding) - never
    # the adapter's uppercase "ODOO".
    documents.save_draft("odoo", json.dumps(content), base_version=0, author="alice")
    documents.approve_version("odoo", 1, approver="bob")

    # Exactly how `registry.py`'s `build_adapter_registry` wires the real "ODOO" adapter.
    profiles = DocumentBackedProfileRepository(BuiltinProfileRepository(), documents)
    adapter = ConfigEngineAdapter(
        "ODOO",
        profiles=profiles,
        sender=RestHttpSender(),
        jsonrpc=OdooJsonRpcSender(),
        timeout_seconds=5.0,
    )

    fake = _FakeOdoo()
    with patch("urllib.request.urlopen", fake):
        result = adapter.submit(
            _TARGET,
            {
                "order_id": "ord_1",
                "erp_customer_id": "5",
                "client_reference": "PO-48213",
                "lines": [],
            },
        )

    assert result.success
    assert fake.create_args["origin"] == "PO-48213"
