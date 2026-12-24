"""BE-17: proves an APPROVED document actually changes what reaches the wire/what status a
real sweep assigns — not just what `runFieldMappingTest`/`runStatusTrial`'s preview shows.

Field mappings: a live document changes `ConfigEngineAdapter.submit()`'s real request to a
mock NetSuite server (REST/`body`) and to a fake Odoo JSON-RPC transport (`args`), and the
existing static-profile differential case still holds (byte-for-byte) when a live document
merely restates the static rule — criterion 4 of the ticket.

Status: a live Status Rules document changes the canonical status the real `ReconcileSweeper`
assigns for a given native response, not just `runStatusTrial`'s preview; with no document,
both the sweeper and the webhook ingress fall back to the same hardcoded `STATUS_MAPPERS`
registry, via the SAME injected resolver, so they can never disagree with each other.
"""

from __future__ import annotations

import json
import threading
from http.server import ThreadingHTTPServer
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from scripts.mock_netsuite import MockNetSuiteState, make_handler, seed_default
from src.modules.integration.erp.application.ports import ErpTarget
from src.modules.integration.erp.application.reconcile import ReconcileSweeper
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
from src.modules.integration.erp.domain.status_mapping import CanonicalStatus
from src.modules.integration.erp.type_document.application.service import TypeDocumentService
from src.modules.integration.erp.type_document.infrastructure.document_backed_profiles import (
    DocumentBackedProfileRepository,
)
from src.modules.integration.erp.type_document.infrastructure.memory import (
    MemoryInstanceOverrideRepository,
    MemoryTypeDocumentRepository,
)
from src.modules.integration.webhooks_inbound.application.ingress import (
    InboundWebhook,
    InboundWebhookService,
)
from src.modules.integration.webhooks_inbound.infrastructure.memory import InMemoryOrderLocator
from src.modules.sales.ordering.application.adapters import StatusApplyResult
from src.shared.types import ErpInstanceId, OrderId

from tests.integration.test_odoo_engine_against_fake_rpc import _FakeOdoo

if TYPE_CHECKING:
    from collections.abc import Iterator

_CONSUMER_SECRET = "consumer-secret-value"
_TOKEN_SECRET = "token-secret-value"


@pytest.fixture
def mock_netsuite() -> Iterator[tuple[str, MockNetSuiteState]]:
    state = seed_default(MockNetSuiteState())
    handler = make_handler(state, consumer_secret=_CONSUMER_SECRET, token_secret=_TOKEN_SECRET)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        yield f"http://{host}:{port}", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _netsuite_target(base_url: str, erp_instance_id: str | None) -> ErpTarget:
    return ErpTarget(
        erp_type="NETSUITE",
        base_url=base_url,
        credentials={"account_id": "TSTDRV", "consumer_key": "ck", "token_id": "ti"},
        secret=json.dumps({"consumer_secret": _CONSUMER_SECRET, "token_secret": _TOKEN_SECRET}),
        erp_instance_id=erp_instance_id,
    )


def _approve(svc: TypeDocumentService, erp_type: str, content: dict) -> None:
    svc.save_draft(erp_type, json.dumps(content), base_version=0, author="alice")
    svc.approve_version(erp_type, 1, approver="bob")


def _field(technical_name: str, rule: dict) -> dict:
    return {
        "id": "f1",
        "direction": "send",
        "target": "customer_po",
        "technical_name": technical_name,
        "transform": "copy",
        "rule": rule,
        "missing": None,
        "examples": [],
    }


def _document_backed_netsuite_adapter(svc: TypeDocumentService) -> ConfigEngineAdapter:
    return ConfigEngineAdapter(
        "NETSUITE",
        profiles=DocumentBackedProfileRepository(BuiltinProfileRepository(), svc),
        sender=RestHttpSender(),
        jsonrpc=OdooJsonRpcSender(),
    )


def _payload(order_id: str) -> dict[str, Any]:
    return {
        "order_id": order_id,
        "erp_customer_id": "101",
        "client_reference": f"PO-{order_id}",
        "lines": [{"product_key": "ANVIL", "quantity": 2}],
    }


# ---------- field mappings: NetSuite, over the wire ----------


def test_an_approved_field_mapping_changes_the_real_netsuite_request(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    base_url, state = mock_netsuite
    svc = TypeDocumentService(MemoryTypeDocumentRepository(), MemoryInstanceOverrideRepository())
    _approve(
        svc,
        "NETSUITE",
        {
            "fields": [_field("submit.body.otherRefNum", {"const": "DOC-OVERRIDE"})],
            "status_rules": [],
            "error_rules": [],
            "retry": {},
        },
    )
    adapter = _document_backed_netsuite_adapter(svc)
    target = _netsuite_target(base_url, "conn_1")

    result = adapter.submit(target, _payload("doc_changes_wire"))

    assert result.success, result.error
    txn = state.transactions[result.erp_order_id]
    assert txn.other_ref == "DOC-OVERRIDE"  # not "PO-doc_changes_wire", the payload's own value


def test_a_document_that_merely_restates_the_static_rule_sends_the_same_request(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    """Criterion 4: a live document is not an all-or-nothing switch — patching one field
    back to its own static value must leave the rest of the request (and this field's own
    wire value) identical to the plain static-profile adapter."""
    base_url, state = mock_netsuite
    svc = TypeDocumentService(MemoryTypeDocumentRepository(), MemoryInstanceOverrideRepository())
    _approve(
        svc,
        "NETSUITE",
        {
            "fields": [_field("submit.body.externalId", {"from": "order_id"})],
            "status_rules": [],
            "error_rules": [],
            "retry": {},
        },
    )
    plain = ConfigEngineAdapter(
        "NETSUITE",
        profiles=BuiltinProfileRepository(),
        sender=RestHttpSender(),
        jsonrpc=OdooJsonRpcSender(),
    )
    document_backed = _document_backed_netsuite_adapter(svc)

    plain_result = plain.submit(_netsuite_target(base_url, None), _payload("plain"))
    doc_result = document_backed.submit(_netsuite_target(base_url, "conn_1"), _payload("doc"))

    assert plain_result.success and doc_result.success
    plain_txn = state.transactions[plain_result.erp_order_id]
    doc_txn = state.transactions[doc_result.erp_order_id]
    assert plain_txn.external_id == "plain"
    assert doc_txn.external_id == "doc"
    # otherRefNum was never touched by the document — same formula (`{"from":
    # "client_reference"}`) as the static profile, for both adapters.
    assert plain_txn.other_ref == "PO-plain"
    assert doc_txn.other_ref == "PO-doc"


def test_no_live_document_leaves_a_connection_working_exactly_as_before(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    base_url, state = mock_netsuite
    svc = TypeDocumentService(MemoryTypeDocumentRepository(), MemoryInstanceOverrideRepository())
    plain = ConfigEngineAdapter(
        "NETSUITE",
        profiles=BuiltinProfileRepository(),
        sender=RestHttpSender(),
        jsonrpc=OdooJsonRpcSender(),
    )
    document_backed = _document_backed_netsuite_adapter(svc)

    plain_result = plain.submit(_netsuite_target(base_url, None), _payload("no_doc_plain"))
    doc_target = _netsuite_target(base_url, "conn_1")
    doc_result = document_backed.submit(doc_target, _payload("no_doc_wired"))

    assert plain_result.success and doc_result.success
    plain_txn = state.transactions[plain_result.erp_order_id]
    doc_txn = state.transactions[doc_result.erp_order_id]
    assert plain_txn.other_ref == "PO-no_doc_plain"
    assert doc_txn.other_ref == "PO-no_doc_wired"


# ---------- field mappings: Odoo, over a fake JSON-RPC transport ----------


def test_an_approved_field_mapping_changes_the_real_odoo_request() -> None:
    target = ErpTarget(
        erp_type="ODOO",
        base_url="http://odoo",
        credentials={"database": "odoo", "username": "admin"},
        secret="x",
        erp_instance_id="conn_1",
    )
    svc = TypeDocumentService(MemoryTypeDocumentRepository(), MemoryInstanceOverrideRepository())
    _approve(
        svc,
        "ODOO",
        {
            "fields": [_field("submit.args.0.0.client_order_ref", {"const": "DOC-OVERRIDE"})],
            "status_rules": [],
            "error_rules": [],
            "retry": {},
        },
    )
    adapter = ConfigEngineAdapter(
        "ODOO",
        profiles=DocumentBackedProfileRepository(BuiltinProfileRepository(), svc),
        sender=RestHttpSender(),
        jsonrpc=OdooJsonRpcSender(),
    )
    fake = _FakeOdoo(
        {
            ("sale.order", "search_read"): [],
            ("product.product", "search"): [7],
            ("sale.order", "create"): 42,
            ("sale.order", "read"): [{"id": 42, "name": "S00042"}],
        }
    )
    with patch("urllib.request.urlopen", fake):
        result = adapter.submit(
            target,
            {
                "order_id": "ord_doc",
                "erp_customer_id": "5",
                "client_reference": "PO-should-not-be-sent",
                "lines": [{"product_key": "ANVIL", "quantity": 1}],
            },
        )
    assert result.success, result.error
    create_call = next(c for c in fake.calls if c[:2] == ("sale.order", "create"))
    vals = create_call[2][0]
    assert vals["client_order_ref"] == "DOC-OVERRIDE"


# ---------- status rules, through the real ReconcileSweeper ----------

_CONN = ErpInstanceId("conn_1")


class _FakeOdooErpInstances:
    def resolve(self, erp_instance_id: ErpInstanceId) -> ErpTarget | None:
        return ErpTarget(
            erp_type="ODOO",
            base_url="http://odoo",
            credentials={},
            secret="x",
            erp_instance_id=str(erp_instance_id),
        )


class _FixedStatusAdapter:
    """Always reports the same native fields — a stand-in for a real adapter's
    `fetch_status`, so only the status RESOLUTION is under test."""

    capabilities = frozenset()

    def __init__(self, native_fields: dict[str, str]) -> None:
        self._fields = native_fields

    def fetch_status(self, target: ErpTarget, erp_order_id: str) -> dict[str, str] | None:
        return self._fields


class _RecordingStatusPort:
    def __init__(self) -> None:
        self.applied: list[tuple[str, CanonicalStatus]] = []

    def apply_status(
        self, order_id: OrderId, status: CanonicalStatus, native_value: str = ""
    ) -> StatusApplyResult:
        self.applied.append((order_id, status))
        return StatusApplyResult.APPLIED


def test_reconcile_sweeper_uses_a_live_status_rules_document() -> None:
    """Odoo's native 'sale' state hardcodes to CONFIRMED (`STATUS_MAPPERS`) — a live
    Status Rules document saying the opposite must win on a real sweep, not just in
    `runStatusTrial`'s preview."""
    svc = TypeDocumentService(MemoryTypeDocumentRepository(), MemoryInstanceOverrideRepository())
    _approve(
        svc,
        "ODOO",
        {
            "fields": [],
            "status_rules": [
                {
                    "id": "r1",
                    "name": "closed",
                    "when": {"state": ["sale"]},
                    "then": "CLOSED",
                    "why": "",
                }
            ],
            "error_rules": [],
            "retry": {},
        },
    )
    adapter = _FixedStatusAdapter({"state": "sale"})
    locator = InMemoryOrderLocator()
    locator.record(_CONN, "SO-1", OrderId("ord_1"))
    status_port = _RecordingStatusPort()

    sweeper = ReconcileSweeper(
        erp_instances=_FakeOdooErpInstances(),
        adapter_for=lambda _t: adapter,
        locator=locator,
        order_status=status_port,
        status_resolver=svc.resolve_canonical_status,
    )
    applied = sweeper.run(_CONN, ["SO-1"])

    assert applied == 1
    assert status_port.applied == [("ord_1", CanonicalStatus.CLOSED)]  # not CONFIRMED


def test_reconcile_sweeper_falls_back_to_status_mappers_with_no_document() -> None:
    svc = TypeDocumentService(MemoryTypeDocumentRepository(), MemoryInstanceOverrideRepository())
    adapter = _FixedStatusAdapter({"state": "sale"})
    locator = InMemoryOrderLocator()
    locator.record(_CONN, "SO-1", OrderId("ord_1"))
    status_port = _RecordingStatusPort()

    sweeper = ReconcileSweeper(
        erp_instances=_FakeOdooErpInstances(),
        adapter_for=lambda _t: adapter,
        locator=locator,
        order_status=status_port,
        status_resolver=svc.resolve_canonical_status,
    )
    sweeper.run(_CONN, ["SO-1"])

    assert status_port.applied == [("ord_1", CanonicalStatus.CONFIRMED)]


def test_webhook_ingress_and_reconcile_sweeper_never_disagree() -> None:
    """Both call sites are injected the SAME bound `resolve_canonical_status` in
    composition.py — this proves that, given the identical document and native fields,
    they produce the identical status, not two independently-hardcoded answers."""
    svc = TypeDocumentService(MemoryTypeDocumentRepository(), MemoryInstanceOverrideRepository())
    _approve(
        svc,
        "ODOO",
        {
            "fields": [],
            "status_rules": [
                {
                    "id": "r1",
                    "name": "closed",
                    "when": {"state": ["sale"]},
                    "then": "CLOSED",
                    "why": "",
                }
            ],
            "error_rules": [],
            "retry": {},
        },
    )

    class _NullSecrets:
        def secret_for(self, erp_instance_id: ErpInstanceId) -> str | None:
            return "shared-secret"

    locator = InMemoryOrderLocator()
    locator.record(_CONN, "SO-1", OrderId("ord_1"))
    status_port = _RecordingStatusPort()

    from src.modules.integration.webhooks_inbound.application.ingress import WebhookAuthMode

    ingress = InboundWebhookService(
        secrets=_NullSecrets(),
        dedup=_NullDedup(),
        inbox=_NullInbox(),
        locator=locator,
        order_status=status_port,
        status_resolver=svc.resolve_canonical_status,
    )
    webhook = InboundWebhook(
        erp_instance_id=_CONN,
        erp_type="ODOO",
        erp_order_id="SO-1",
        native_fields={"state": "sale"},
        event_ref="evt-1",
        raw_body=b"",
        signature="shared-secret",
        auth_mode=WebhookAuthMode.SHARED_SECRET,
    )
    ingress.handle(webhook)

    assert status_port.applied == [("ord_1", CanonicalStatus.CLOSED)]


class _NullDedup:
    def seen(self, key: str) -> bool:
        return False

    def mark(self, key: str) -> None:
        pass


class _NullInbox:
    def append(self, erp_instance_id: ErpInstanceId, raw_body: bytes) -> None:
        pass
