"""Terminal/transient classification, ported from how every hand-written adapter actually
decided it: a response is transient only if its status is on the profile's `transient` list
(network-level TIMEOUT/CONNECTION included); anything else is terminal. There is no third
"unknown" bucket — that binary split is what `SubmissionResult.terminal` already is.

This is deliberately not list-membership-in-either-list: Odoo's real adapter treats *every*
non-5xx HTTP error as terminal (429 included), while NetSuite/SAP treat 429 as transient
alongside the whole 5xx band — encoding that as "terminal = status not in transient" (with
"5XX" standing for the whole band, not a fixed code list) lets one profile say
"transient: [429, '5XX']" and another "transient: ['5XX']" and get the right default for
every other status, with no second list to keep in sync.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from .models import ErrorRules

Classification = Literal["terminal", "transient"]


class ProfileHttpError(Exception):
    """Raised by the executor for any non-2xx response not otherwise handled (e.g. by a
    step's `not_found_ok`). `message`/`terminal` map directly onto `SubmissionResult`.

    `status_code` (BE-12) is the raw HTTP status, kept alongside `message` so a caller that
    needs to classify the failure (401/403 vs. anything else — see `ConnectionCheck`) can
    read it directly instead of parsing `message`'s text."""

    def __init__(
        self,
        message: str,
        *,
        terminal: bool,
        reseller_message: str | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.terminal = terminal
        self.reseller_message = reseller_message
        self.status_code = status_code


# A handful of REST error-body shapes real ERPs actually use, tried in order — not a
# generic "any ERP's error shape" solver, just enough that a rejected request's message
# reaches the reseller/operator instead of a bare "HTTP 400". Falls back to the bare status.
_MESSAGE_PATHS = (
    '"o:errorDetails"[0].detail',  # NetSuite SuiteTalk REST (colon needs quoting in JMESPath)
    "error.message.value",  # SAP OData v2
    "title",  # RFC 7807 problem+json
)


def classify_status(errors: ErrorRules, status: int, body: Any) -> ProfileHttpError:
    for rule in errors.body_rules:
        if _body_rule_matches(rule, body):
            return ProfileHttpError(
                rule.reseller_message or f"HTTP {status}: the ERP rejected the request",
                terminal=rule.then == "terminal",
                reseller_message=rule.reseller_message,
                status_code=status,
            )
    terminal = not (
        status in errors.transient or (500 <= status < 600 and "5XX" in errors.transient)
    )
    message = _message(body)
    return ProfileHttpError(
        message if message else f"HTTP {status}", terminal=terminal, status_code=status
    )


def _message(body: Any) -> str | None:
    if not isinstance(body, dict):
        return None
    for path in _MESSAGE_PATHS:
        value = _safe_search(path, body)
        if isinstance(value, str) and value:
            return value
    return None


def _safe_search(expression: str, data: Any) -> Any:
    import jmespath
    from jmespath.exceptions import JMESPathError

    try:
        return jmespath.search(expression, data)
    except JMESPathError:
        return None


def _body_rule_matches(rule, body: Any) -> bool:
    if not isinstance(body, dict):
        return False
    value = _safe_search(rule.path, body)
    if value is None:
        return False
    text = str(value)
    if rule.equals is not None:
        return text == rule.equals
    return rule.contains is not None and rule.contains in text
