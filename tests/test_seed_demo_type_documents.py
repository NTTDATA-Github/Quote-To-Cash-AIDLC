"""BE-30: validates scripts/seed_demo.py's TYPE_DOCUMENTS against the real domain model
and rule engine, so a typo or a broken example fails fast here instead of only against a
live server."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import seed_demo
from src.modules.integration.erp.config_engine.application.order_lines import (
    normalize_order_lines,
)
from src.modules.integration.erp.config_engine.domain.mapping import Scope, build
from src.modules.integration.erp.config_engine.infrastructure.builtin_profiles import (
    BuiltinProfileRepository,
)
from src.modules.integration.erp.type_document.application.service import TypeDocumentService
from src.modules.integration.erp.type_document.domain.evaluate import run_example
from src.modules.integration.erp.type_document.domain.models import (
    TypeDocumentContent,
    TypeDocumentVersion,
)
from src.modules.integration.erp.type_document.infrastructure.document_backed_profiles import (
    DocumentBackedProfileRepository,
)
from src.modules.integration.erp.type_document.infrastructure.memory import (
    MemoryInstanceOverrideRepository,
    MemoryTypeDocumentRepository,
)
from src.shared.canonical_status import CanonicalStatus


def _documents() -> dict[str, TypeDocumentContent]:
    return {
        erp_type: TypeDocumentContent.model_validate(content)
        for erp_type, content in seed_demo.TYPE_DOCUMENTS.items()
    }


def test_type_documents_match_the_real_schema() -> None:
    docs = _documents()
    assert docs  # the dict itself isn't empty


def test_type_documents_saved_examples_pass() -> None:
    for erp_type, doc in _documents().items():
        for field in doc.fields:
            for example in field.examples:
                run = run_example(field, example)
                assert run.passed, (
                    f"{erp_type}/{field.id}/{example.id}: got {run.actual!r}, "
                    f"expected {example.expected!r}"
                )


def test_type_documents_cover_copy_calculate_condition_fixed() -> None:
    for erp_type, doc in _documents().items():
        transforms = {f.transform for f in doc.fields}
        missing = {"copy", "calculate", "condition", "fixed"} - transforms
        assert not missing, f"{erp_type} is missing transforms: {missing}"


# A payload where order_id and client_reference deliberately differ - the known-good
# cases above all pass even if a field were accidentally patched onto the wrong real key
# (e.g. the idempotency field), since a field's own synthetic example inputs can't catch
# that. This instead builds the REAL resolved request body/args through the real
# DocumentBackedProfileRepository + mapping engine, the same path real delivery uses.
_ORDER_PAYLOAD = {
    "order_id": "ord_000123",
    "client_reference": "PO-999",
    "erp_customer_id": "55",
    "partner_id": "55",
    "ship_to": "123 Main St",
    "lines": [
        {
            "line_id": "1",
            "product_key": "SKU-1",
            "quantity": 2,
            "unit_of_measure": "EACH",
            "unit_price": {"amount": "100.00", "currency": "USD"},
            "tax_rates": [],
        }
    ],
}


def _live_service(*erp_types: str) -> TypeDocumentService:
    docs = MemoryTypeDocumentRepository()
    overrides = MemoryInstanceOverrideRepository()
    svc = TypeDocumentService(docs, overrides)
    for erp_type in erp_types:
        content = TypeDocumentContent.model_validate(seed_demo.TYPE_DOCUMENTS[erp_type.lower()])
        docs.add(
            TypeDocumentVersion(
                erp_type=erp_type,
                version=1,
                status="live",
                content=content,
                created_at="2026-12-26T00:00:00Z",
                created_by="integration1",
                approved_at="2026-12-26T00:00:00Z",
                approved_by="operator1",
            )
        )
    return svc


def _patched_submit_request(erp_type: str) -> Any:
    """The real resolved submit body/args (not the raw rule tree) - what a real delivered
    request would actually contain - for the given erp_type's seeded document overlaid on
    its real builtin profile."""
    backed = DocumentBackedProfileRepository(BuiltinProfileRepository(), _live_service(erp_type))
    profile = backed.get(erp_type)
    step = profile.operations["submit"][0]
    root = dict(_ORDER_PAYLOAD)
    root["lines"] = normalize_order_lines(_ORDER_PAYLOAD)
    scope = Scope([root, {"settings": {}, "today": "2026-12-26"}])
    anchor = step.body if step.body is not None else step.args
    return build(anchor, scope)


def test_netsuite_submit_body_keeps_idempotency_and_customer_id_untouched() -> None:
    body = _patched_submit_request("NETSUITE")
    assert body["externalId"] == "ord_000123"  # idempotency key - must stay order_id
    assert body["entity"]["id"] == "55"  # real per-order customer id - must stay untouched
    assert body["item"]["items"][0]["rate"] == 95  # net_price (100) * 0.95
    # "priority" isn't a real order attribute (disclosed in the seed) - always "otherwise"
    assert body["customFieldList"]["priority"] == "NORMAL"
    assert body["customFieldList"]["channel"] == "WEB"


def test_odoo_submit_args_keeps_idempotency_and_customer_id_untouched() -> None:
    args = _patched_submit_request("ODOO")
    vals = args[0][0]
    assert vals["client_order_ref"] == "ord_000123"  # idempotency key - must stay order_id
    assert vals["origin"] == "PO-999"  # the PO reference, on a field that isn't the key
    assert vals["partner_id"] == 55  # real per-order customer id - must stay untouched
    # order_line's "map" is Odoo's own (0, 0, {vals}) one2many create tuple - a 3-element
    # list, not a dict - so the per-line fields are at position 2.
    assert vals["order_line"][0][2]["price_unit"] == 95  # net_price (100) * 0.95
    # "ship_to_country" isn't a real order attribute (disclosed in the seed) - "otherwise"
    assert vals["warehouse_id"] == 1
    assert isinstance(vals["warehouse_id"], int)
    assert vals["company_id"] == 1
    assert isinstance(vals["company_id"], int)


def test_netsuite_and_odoo_status_rules_resolve_real_mapper_values() -> None:
    svc = _live_service("NETSUITE", "ODOO")
    assert (
        svc.resolve_canonical_status("NETSUITE", None, {"status": "Pending Fulfillment"})
        == CanonicalStatus.CONFIRMED
    )
    assert (
        svc.resolve_canonical_status("NETSUITE", None, {"status": "Fully Billed"})
        == CanonicalStatus.CLOSED
    )
    assert (
        svc.resolve_canonical_status("NETSUITE", None, {"status": "Cancelled"})
        == CanonicalStatus.CANCELLED
    )
    assert (
        svc.resolve_canonical_status("ODOO", None, {"state": "sale"}) == CanonicalStatus.CONFIRMED
    )
    assert (
        svc.resolve_canonical_status("ODOO", None, {"state": "done"}) == CanonicalStatus.CONFIRMED
    )
    assert (
        svc.resolve_canonical_status("ODOO", None, {"invoice_status": "invoiced"})
        == CanonicalStatus.CLOSED
    )
    assert (
        svc.resolve_canonical_status("ODOO", None, {"state": "cancel"}) == CanonicalStatus.CANCELLED
    )
