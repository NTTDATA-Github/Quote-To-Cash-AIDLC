"""`classify_status`'s body-shape message extraction. NetSuite's `o:errorDetails` path has a
colon, which must be quoted in JMESPath or the whole classification call raises a parse
error instead of returning a `ProfileHttpError` (caught once, while writing the NetSuite
profile: this bug turned every terminal rejection into an unhandled exception)."""

from __future__ import annotations

from src.modules.integration.erp.config_engine.domain.errors import classify_status
from src.modules.integration.erp.config_engine.domain.models import ErrorRules


def test_netsuite_error_detail_is_extracted() -> None:
    body = {"o:errorDetails": [{"detail": "Invalid customer reference '999'"}]}
    exc = classify_status(ErrorRules(transient=[429, "5XX"]), 400, body)
    assert "Invalid customer reference" in str(exc)
    assert exc.terminal


def test_sap_error_message_is_extracted() -> None:
    body = {"error": {"message": {"value": "Sales organization is missing"}}}
    exc = classify_status(ErrorRules(), 400, body)
    assert "Sales organization is missing" in str(exc)


def test_rfc7807_title_is_extracted() -> None:
    exc = classify_status(ErrorRules(), 422, {"title": "Unprocessable"})
    assert "Unprocessable" in str(exc)


def test_falls_back_to_bare_status_with_no_recognised_shape() -> None:
    exc = classify_status(ErrorRules(), 500, {"whatever": "shape"})
    assert str(exc) == "HTTP 500"


if __name__ == "__main__":
    test_netsuite_error_detail_is_extracted()
    test_sap_error_message_is_extracted()
    test_rfc7807_title_is_extracted()
    test_falls_back_to_bare_status_with_no_recognised_shape()
    print("ok")
