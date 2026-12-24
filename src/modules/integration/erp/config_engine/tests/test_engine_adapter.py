"""BE-12: `_is_connection_problem` is the one place that decides whether a failure counts
against a connection's health (`sending`/`reading`) or just against one order — advisor
flagged it as the thing that had the actual bug (Odoo's own validation errors arriving as
`ProfileHttpError`), so it needs its own direct test, not only indirect coverage via
`DeliveryHandler`'s tests.
"""

from __future__ import annotations

import pytest

from src.modules.integration.erp.config_engine.application.engine_adapter import (
    _is_connection_problem,
)
from src.modules.integration.erp.config_engine.domain.errors import ProfileHttpError
from src.modules.integration.erp.config_engine.domain.mapping import MappingError


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (ProfileHttpError("bad request", terminal=True, status_code=400), False),
        (ProfileHttpError("unauthorized", terminal=True, status_code=401), True),
        (ProfileHttpError("forbidden", terminal=True, status_code=403), True),
        (ProfileHttpError("service unavailable", terminal=False, status_code=503), True),
        (ProfileHttpError("network bounce", terminal=False, status_code=None), True),
        (MappingError("bad SKU"), False),
    ],
)
def test_is_connection_problem_classifies_each_case(exc: Exception, expected: bool) -> None:
    assert _is_connection_problem(exc) is expected
