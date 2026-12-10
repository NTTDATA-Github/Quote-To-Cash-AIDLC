"""Configuration shapes: an ERP profile and one ERP instance. Both are validated on load."""

from __future__ import annotations

import re
from typing import Any, Literal

import jmespath
from jmespath.exceptions import JMESPathError
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

OperationName = Literal["find_existing", "submit", "fetch_status", "fetch_shipments"]
AuthMethod = Literal[
    "NONE", "BASIC", "BEARER_TOKEN", "OAUTH2_CLIENT_CREDENTIALS", "OAUTH1_HMAC_SHA256"
]
ApiStyle = Literal["REST_JSON", "SAP_ODATA_V2"]
CanonicalStatus = Literal["CONFIRMED", "CLOSED", "CANCELLED", "NO_CHANGE"]
NetworkFailure = Literal["TIMEOUT", "CONNECTION"]


class _Strict(BaseModel):
    """Unknown keys are an error, so a typo in a profile is caught instead of ignored."""

    model_config = ConfigDict(extra="forbid")


def _check_jmespath(expression: str, where: str) -> None:
    try:
        jmespath.compile(expression)
    except JMESPathError as exc:
        raise ValueError(f"{where}: '{expression}' is not a valid path ({exc})") from exc


class HeaderExtract(_Strict):
    """Read a value from a response header, optionally the first regex group of it."""

    header: str
    pattern: str | None = None

    @field_validator("pattern")
    @classmethod
    def _valid_regex(cls, value: str | None) -> str | None:
        if value is not None:
            re.compile(value)
        return value


class ListExtract(_Strict):
    """Read a list of records, each mapped to named fields.

    ``group_by`` collects rows into one record per value (e.g. one shipment per delivery
    number). ``reverse_lookup`` turns an ERP code back into ours, using an instance lookup
    list read backwards (e.g. SAP material ``TG11-LAP14`` back to ``NW-LAP-14``)."""

    list_path: str
    fields: dict[str, str] = Field(min_length=1)
    group_by: str | None = None
    reverse_lookup: dict[str, str] = Field(default_factory=dict)


Extract = str | HeaderExtract | ListExtract


class Operation(_Strict):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    path: str = Field(min_length=1)
    query: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    body: dict[str, Any] | None = None
    extract: dict[str, Extract] = Field(default_factory=dict)
    not_found_status: int | None = None

    @model_validator(mode="after")
    def _paths_compile(self) -> Operation:
        for name, spec in self.extract.items():
            if isinstance(spec, str):
                _check_jmespath(spec, f"extract.{name}")
            elif isinstance(spec, ListExtract):
                _check_jmespath(spec.list_path, f"extract.{name}.list_path")
                for field, path in spec.fields.items():
                    _check_jmespath(path, f"extract.{name}.fields.{field}")
        return self


class StatusRule(_Strict):
    when: dict[str, list[str]] = Field(min_length=1)
    then: CanonicalStatus
    origin: Literal["standard", "instance"] = "standard"


class BodyRule(_Strict):
    path: str
    equals: str | None = None
    contains: str | None = None
    then: Literal["terminal", "transient"]
    reseller_message: str | None = None

    @model_validator(mode="after")
    def _exactly_one_test(self) -> BodyRule:
        if (self.equals is None) == (self.contains is None):
            raise ValueError("give exactly one of 'equals' or 'contains'")
        _check_jmespath(self.path, "body_rules.path")
        return self


class ErrorRules(_Strict):
    transient: list[int | NetworkFailure] = Field(default_factory=list)
    terminal: list[int] = Field(default_factory=list)
    body_rules: list[BodyRule] = Field(default_factory=list)


class AuthConfig(_Strict):
    allowed_methods: list[AuthMethod] = Field(min_length=1)
    default: AuthMethod

    @model_validator(mode="after")
    def _default_is_allowed(self) -> AuthConfig:
        if self.default not in self.allowed_methods:
            raise ValueError("the default login method must be one of the allowed methods")
        return self


class InstanceSetting(_Strict):
    """A connection detail each instance may set, e.g. SAP's client number."""

    label: str
    default: str | int | None = None
    required: bool = False
    query_param: str | None = None


class SapODataOptions(_Strict):
    csrf_fetch_path: str


class Profile(_Strict):
    erp_type: str = Field(pattern=r"^[A-Z][A-Z0-9_]*$")
    name: str
    api_style: ApiStyle
    auth: AuthConfig
    instance_settings: dict[str, InstanceSetting] = Field(default_factory=dict)
    sap_odata: SapODataOptions | None = None
    operations: dict[OperationName, Operation]
    status_rules: list[StatusRule] = Field(default_factory=list)
    errors: ErrorRules = Field(default_factory=ErrorRules)

    @model_validator(mode="after")
    def _core_parts_present(self) -> Profile:
        submit = self.operations.get("submit")
        if submit is None:
            raise ValueError("every ERP profile needs a 'submit' operation")
        if "erp_order_id" not in submit.extract:
            raise ValueError(
                "Submit order must say where the ERP order ID is "
                "(operations.submit.extract.erp_order_id)"
            )
        status = self.operations.get("fetch_status")
        if status is None or not status.extract:
            raise ValueError(
                "every ERP profile needs a 'fetch_status' operation that extracts values"
            )
        if not self.status_rules:
            raise ValueError("at least one status rule is needed")
        if self.api_style == "SAP_ODATA_V2" and self.sap_odata is None:
            raise ValueError("the SAP OData V2 API style needs 'sap_odata.csrf_fetch_path'")
        return self


_SECRET_WORDS = ("secret", "password", "passwd", "private_key")

# The non-secret settings each built-in login method needs on an instance. The secret itself
# (password, client secret, token secrets) lives in the secret store, never in settings.
LOGIN_SETTINGS: dict[str, dict[str, str]] = {
    "NONE": {},
    "BASIC": {"username": "User name"},
    "BEARER_TOKEN": {},
    "OAUTH2_CLIENT_CREDENTIALS": {"token_url": "Token URL", "client_id": "Client ID"},
    "OAUTH1_HMAC_SHA256": {
        "account_id": "Account ID",
        "consumer_key": "Consumer key",
        "token_id": "Token ID",
    },
}
LOGIN_SECRET: dict[str, str | None] = {
    "NONE": None,
    "BASIC": "Password",
    "BEARER_TOKEN": "Token",
    "OAUTH2_CLIENT_CREDENTIALS": "Client secret",
    "OAUTH1_HMAC_SHA256": "Consumer secret and token secret",
}


class Instance(_Strict):
    instance_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    label: str
    erp_type: str
    base_url: str = Field(pattern=r"^https?://[^/]+")
    auth_method: AuthMethod
    settings: dict[str, Any] = Field(default_factory=dict)
    lookups: dict[str, dict[str, str]] = Field(default_factory=dict)
    override: dict[str, Any] = Field(default_factory=dict)

    @field_validator("settings")
    @classmethod
    def _no_secrets_in_settings(cls, value: dict[str, Any]) -> dict[str, Any]:
        bad = [key for key in value if any(word in key.lower() for word in _SECRET_WORDS)]
        if bad:
            raise ValueError(
                f"secrets do not belong in settings ({', '.join(bad)}); "
                "they are kept in the secret store"
            )
        return value
