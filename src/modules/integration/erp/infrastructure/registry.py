"""ERP adapter registry — the one place a new ERP integration is wired in.

NetSuite and Odoo are now served by `ConfigEngineAdapter`, reading their behavior from
the declarative `Profile`s under `config_engine/infrastructure/builtin_profiles/`
instead of the hand-written `NetSuiteAdapter`/`OdooAdapter` classes (kept only for
`scripts/mcp_erp.py`'s own, separate adapter map and for differential tests proving the
engine reproduces them exactly — see `tests/integration/test_netsuite_differential.py`
and `test_odoo_differential.py`).

To add a new ERP:
  1. Write a declarative `Profile` (JSON) under `config_engine/infrastructure/
     builtin_profiles/`, following `netsuite.json`'s shape.
  2. Register its native-status mapping in `domain/status_mapping.py` (`STATUS_MAPPERS`).
  3. Add one line to `build_adapter_registry` below.
  4. Add the ERP type to `ErpType` (`erp_instances/domain/models.py`).
No other file needs to change — `composition.py` resolves adapters through this
registry regardless of how many ERP types are registered.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..config_engine.application.engine_adapter import ConfigEngineAdapter
from ..config_engine.infrastructure.builtin_profiles import BuiltinProfileRepository
from ..config_engine.infrastructure.http_executor import OdooJsonRpcSender, RestHttpSender
from ..type_document.infrastructure.document_backed_profiles import (
    DocumentBackedProfileRepository,
)

if TYPE_CHECKING:
    from src.modules.integration.erp.type_document.application.service import (
        TypeDocumentService,
    )
    from src.shared.config import Settings

    from ..application.ports import ErpAdapter
    from ..config_engine.application.ports import ProfileRepository

# ADR-0015: both old hand-written adapters declared this same set — carried over
# unchanged so a capability check sees no difference after the registry swap.
_LEGACY_CAPABILITIES = frozenset(
    {"tax", "uom", "idempotency", "fail_closed_product", "partial_fulfillment"}
)


def build_adapter_registry(
    settings: Settings, type_document_service: TypeDocumentService | None = None
) -> dict[str, ErpAdapter]:
    """One real adapter instance per known ERP type, built once at composition time
    (not per-call — adapters are stateless enough to share, and this avoids
    reconstructing an HTTP-client-equivalent on every delivery/reconcile call).

    `type_document_service`, when given, overlays each erp_type's live Field Mapping
    document (BE-17) onto the static profile — omit it (as every direct
    `ConfigEngineAdapter(...)` construction in the test suite still does) to get the
    static-profile-only behavior unchanged.

    SAP has a real `SapAdapter` (read-only, used by the MCP server — ADR-0026) but is
    deliberately NOT registered here: that would flip it from "mapping-eligible via
    generic onboarding" to "has adapter" and change platform routing semantics
    (ADR-0021/0022), which is a separate decision this registry doesn't get to make."""
    builtin = BuiltinProfileRepository()
    profiles: ProfileRepository = (
        DocumentBackedProfileRepository(builtin, type_document_service)
        if type_document_service is not None
        else builtin
    )
    sender = RestHttpSender()
    jsonrpc = OdooJsonRpcSender()
    return {
        "ODOO": ConfigEngineAdapter(
            "ODOO",
            profiles=profiles,
            sender=sender,
            jsonrpc=jsonrpc,
            timeout_seconds=settings.erp_odoo_timeout_seconds,
            capabilities=_LEGACY_CAPABILITIES,
        ),
        "NETSUITE": ConfigEngineAdapter(
            "NETSUITE",
            profiles=profiles,
            sender=sender,
            jsonrpc=jsonrpc,
            timeout_seconds=settings.erp_netsuite_timeout_seconds,
            capabilities=_LEGACY_CAPABILITIES,
        ),
    }
