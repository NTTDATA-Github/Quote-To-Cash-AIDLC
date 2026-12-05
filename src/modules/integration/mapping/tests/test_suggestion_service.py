from __future__ import annotations

import pytest

from src.modules.integration.mapping.application.service import MappingService
from src.modules.integration.mapping.application.suggestion_service import (
    SampleRequestSuggestionService,
)
from src.modules.integration.mapping.domain.errors import ErpInstanceNotFound, ErpTypeNotEligible
from src.modules.integration.mapping.domain.request_suggestion import SuggestedSampleRequest
from src.modules.integration.mapping.infrastructure.memory import (
    InMemoryCanonicalSchemaRepository,
    InMemoryMappingJobRepository,
    StubAdapterRunLauncher,
    StubSampleRequestSuggester,
)
from src.modules.reference.erp_instances.domain.models import ErpInstance
from src.modules.reference.erp_instances.infrastructure.memory import InMemoryErpInstanceRepository
from src.shared.erp_probe import StubErpProbe
from src.shared.secrets import EnvSecretStore
from src.shared.types import ErpInstanceId

_CSV = "field,description\norder_id,The order id\ncustomer_name,Who placed it\n"


def _service_with_erp_instance(
    *,
    has_adapter=lambda _erp_type: False,
    erp_type="SHOPIFY",
) -> tuple[SampleRequestSuggestionService, str]:
    erp_instances = InMemoryErpInstanceRepository()
    erp_instance_id = ErpInstanceId("conn_shopify_1")
    erp_instances.add(
        ErpInstance(
            erp_instance_id=erp_instance_id,
            erp_type=erp_type,
            label="Shopify store",
            base_url="http://erp.example.invalid",
            credentials={},
            secret_ref="env:UNUSED",
            auth_type="NONE",
        )
    )
    mapping_service = MappingService(
        InMemoryMappingJobRepository(),
        InMemoryCanonicalSchemaRepository(),
        StubAdapterRunLauncher(),
        StubErpProbe(),
        EnvSecretStore(),
        erp_instances,
        has_adapter,
    )
    service = SampleRequestSuggestionService(mapping_service, StubSampleRequestSuggester())
    return service, str(erp_instance_id)


def test_suggest_returns_the_offline_stub_suggestions_grounded_in_the_csv() -> None:
    service, erp_instance_id = _service_with_erp_instance()
    suggestions = service.suggest(erp_instance_id=erp_instance_id, canonical_fields_csv=_CSV)
    assert suggestions == [
        SuggestedSampleRequest(label="orders", method="GET", path="/orders?limit=5"),
        SuggestedSampleRequest(label="customers", method="GET", path="/customers?limit=5"),
    ]


def test_suggest_rejects_a_erp_instance_whose_erp_type_already_has_an_adapter() -> None:
    service, erp_instance_id = _service_with_erp_instance(has_adapter=lambda _t: True)
    with pytest.raises(ErpTypeNotEligible):
        service.suggest(erp_instance_id=erp_instance_id, canonical_fields_csv=_CSV)


def test_suggest_rejects_an_unknown_erp_instance() -> None:
    service, _ = _service_with_erp_instance()
    with pytest.raises(ErpInstanceNotFound):
        service.suggest(erp_instance_id="conn_nope", canonical_fields_csv=_CSV)
