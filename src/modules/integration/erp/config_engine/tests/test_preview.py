"""`preview_build`'s `template`-rule handling (BE-18): it must match `build()` exactly
when nothing is missing, and only fall back to a per-placeholder substitution — keeping
the template's own literal text — for the field(s) that actually fail."""

from __future__ import annotations

from src.modules.integration.erp.config_engine.application.preview import (
    _url_segments,
    preview_build,
)
from src.modules.integration.erp.config_engine.domain.mapping import Scope, build
from src.modules.integration.erp.config_engine.domain.models import Step
from src.modules.integration.erp.config_engine.infrastructure.builtin_profiles import (
    BuiltinProfileRepository,
)

# NetSuite's real `fetch_shipments` "q" spec: `SELECT ... WHERE ... = {erp_order_id|int}`.
_Q_SPEC = BuiltinProfileRepository().get("NETSUITE").operations["fetch_shipments"][0].body["q"]


def test_preview_build_matches_build_when_nothing_is_missing() -> None:
    scope = Scope([{"erp_order_id": "12345"}])
    assert preview_build(_Q_SPEC, scope, "q", []) == build(_Q_SPEC, scope, "q")


def test_preview_build_keeps_the_sql_text_around_a_missing_placeholder() -> None:
    scope = Scope([{}])  # the sample order: no erp_order_id at all
    value = preview_build(_Q_SPEC, scope, "q", [])
    assert "SELECT id, tranid FROM transaction" in value
    assert "missing: erp_order_id" in value


def test_url_segments_keeps_a_query_placeholder_s_own_filter() -> None:
    # "O'Brien" through the |odata filter must come out with the quote doubled
    # ("O''Brien") — a dropped filter would render it unescaped instead.
    step = Step(name="search", query={"q": "{customer_name|odata}"})
    scope = Scope([{"customer_name": "O'Brien"}])
    _, url = _url_segments(step, scope, "https://example.com", [])
    assert url.endswith("?q=O''Brien")
