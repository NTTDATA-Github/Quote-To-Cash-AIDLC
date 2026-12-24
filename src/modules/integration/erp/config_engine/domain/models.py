"""Configuration shapes for the config-driven ERP engine: a `Profile` (one per `erp_type`)
describes how to build and read every ERP request declaratively, as an ordered list of
`Step`s per operation.

Ported from `poc/backend/app/engine/models.py` and extended to express what the hand-written
adapters actually did (see ADR for the engine promotion): multi-step operations (idempotency
check, then live id resolution, then create), a `JSON_RPC` api_style for Odoo, and a
per-line `Resolution` with an `on_missing` policy (`fail` for a SKU — catalog drift is worth
a human looking at; `omit` for UoM/tax — a naming mismatch shouldn't block the order).

No per-instance override model here: a `Profile` stays the static, erp_type-level shape this
module declares. Connection-level overrides (BE-17) live one layer up, in `type_document`'s
`DocumentBackedProfileRepository`, which patches a live Field Mapping document's rows onto a
`Profile` fetched from here before `ConfigEngineAdapter` runs it — see `ErpTarget.erp_instance_id`
for how the connection id reaches that resolution.
"""

from __future__ import annotations

import re
from typing import Any, Literal

import jmespath
from jmespath.exceptions import JMESPathError
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

OperationName = Literal[
    "find_existing",
    "submit",
    "fetch_status",
    "fetch_shipments",
    "fetch_invoices",
    "fetch_partner_orders",
    "cancel",
    # Both optional, capability-gated the same way the hand-written adapters were (plain
    # `getattr(adapter, name, None)` at the call site — see composition.py/reconcile.py):
    # a profile that omits either one simply doesn't offer it, no `unsupported` entry needed.
    "test_connection",
    "fetch_order",
    # MCP-only (BE-15): self-serve SKU/customer lookups so `scripts/mcp_erp.py`'s tools can
    # find a valid id instead of being handed one, same capability-gated pattern as above —
    # never on the `ErpAdapter` Protocol, since no production delivery/reconcile code calls
    # them.
    "list_items",
    "list_customers",
]
# The only operations that create or change a real order — used to gate the Request
# Tester's live-write refusal (BE-18) and its "Fields sent" vs "Fields read" display.
# Not derivable from a step's HTTP method/JSON-RPC action: a read can be a real POST
# (NetSuite's SuiteQL search, Odoo's `search_read`).
WRITE_OPERATIONS: frozenset[str] = frozenset({"submit", "cancel"})
AuthMethod = Literal[
    "NONE", "BASIC", "BEARER_TOKEN", "OAUTH2_CLIENT_CREDENTIALS", "OAUTH1_HMAC_SHA256"
]
# REST_JSON/SAP_ODATA_V2: method+path+query+body over HTTP. JSON_RPC: one endpoint
# (POST {base_url}/jsonrpc), dispatch by {"service","method","args"} — see Step.rpc_*.
ApiStyle = Literal["REST_JSON", "SAP_ODATA_V2", "JSON_RPC"]
CanonicalStatus = Literal["CONFIRMED", "CLOSED", "CANCELLED", "NO_CHANGE"]
# "5XX" stands for the whole 500-599 band (every adapter's own classification is "any 5xx",
# not a fixed list of codes): NetSuite/SAP's `errors.transient` is `[429, "5XX"]`, Odoo's is
# just `["5XX"]` (its 429 is terminal, unlike the other two).
StatusToken = int | Literal["5XX"]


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

    ``group_by`` collects rows into one record per value, each carrying its group as
    ``_group`` (e.g. SAP's "every order item, grouped by order" read in one query instead
    of one query per order).

    ``pick_where`` keeps only rows matching a scope value, applied client-side after the
    read — a server that ignores (or only loosely honors) its own `$filter`/`WHERE` is a
    real risk worth defending against regardless of the engine, not a workaround for one
    profile: maps a row's own field (JMESPath, e.g. ``"SalesOrder"``) to the name of the
    scope value it must equal (e.g. ``"erp_order_id"``)."""

    list_path: str
    fields: dict[str, str] = Field(min_length=1)
    group_by: str | None = None
    pick_where: dict[str, str] = Field(default_factory=dict)


# A plain list is a fallback chain of scalar extracts, tried in order until one is
# non-null — NetSuite's create response gives its new id via the `Location` header on a
# real create, but some recorded fixtures/tests put it straight in the body instead.
Extract = str | HeaderExtract | ListExtract | list[str | HeaderExtract]


class Step(_Strict):
    """One request in an operation's ordered sequence.

    REST/OData styles use ``method``/``path``/``query``/``body``. ``JSON_RPC`` style ignores
    those and uses ``rpc_model``/``rpc_action``/``args`` instead — the executor wraps them in
    the JSON-RPC envelope and threads the session id Odoo-style auth returns into every call,
    the same way request signing is a wire concern for the other api styles, not something a
    profile author writes out by hand.

    ``save_as`` makes this step's extracted result available to later steps (and to the
    operation's final result) under that name in the data scope — e.g. a step named
    ``resolve_item`` with ``save_as: "resolved_item"`` lets a later step's body reference
    ``{"from": "resolved_item.item_id"}``.

    ``not_found_ok``: an HTTP 404 (or an empty JSON-RPC search result) is a normal, meaningful
    "no such record" answer for this request, not a transport error — e.g. the idempotency
    check 404'ing just means "no existing order yet".
    """

    name: str
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] = "GET"
    path: str = ""
    query: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    body: Any = None
    rpc_model: str | None = None
    rpc_action: str | None = None
    args: Any = None
    each: str | None = None
    extract: dict[str, Extract] = Field(default_factory=dict)
    save_as: str | None = None
    not_found_ok: bool = False
    when: str | None = None  # a scope path that must resolve to a truthy value, else skip
    lookup: ReadLookup | None = None
    # A key in THIS step's own extracted result that must be truthy, else a terminal
    # `MappingError` — e.g. cancel's "find by name, fail if it doesn't exist" step, where a
    # later step just being skipped (via `when`) would otherwise leave the operation's
    # result looking like nothing went wrong.
    require: str | None = None
    require_message: str | None = None

    @model_validator(mode="after")
    def _paths_compile(self) -> Step:
        for name, spec in self.extract.items():
            self._check_one_extract(spec, f"{self.name}.extract.{name}")
        return self

    @staticmethod
    def _check_one_extract(spec: Extract, where: str) -> None:
        if isinstance(spec, str):
            _check_jmespath(spec, where)
        elif isinstance(spec, ListExtract):
            _check_jmespath(spec.list_path, f"{where}.list_path")
            for field, path in spec.fields.items():
                _check_jmespath(path, f"{where}.fields.{field}")
            for row_path in spec.pick_where:
                _check_jmespath(row_path, f"{where}.pick_where.{row_path}")
        elif isinstance(spec, list):
            for index, item in enumerate(spec):
                Step._check_one_extract(item, f"{where}[{index}]")


class ReadLookup(_Strict):
    """After this step produces its own ``"records"``, batch-resolves one id-valued field
    across *every* record in a single extra query — a read's equivalent of a SQL join, for
    an ERP (Odoo) whose RPC only ever reads one model's own flat fields: every hand-written
    read method does its own second pass over `product.product` the same way (distinct ids
    collected, one `read` call, a dict to zip back), never one query per record.

    Unlike `Resolution` (used by `submit`, one query per order line — a handful, not worth
    batching), a *read* naturally returns many records, so this always batches every
    distinct value into one query, exposed to ``operation`` as the scope value ``"ids"``.
    ``operation``'s own last step must extract ``{"records": ListExtract(fields={"key":
    ..., "value": ...})}`` — the lookup table, zipped back onto each record under ``into``.
    """

    values_from: str  # a field already on every record this step just produced (its ref id)
    into: str  # the field to set on each record (its resolved value)
    operation: list[Step] = Field(min_length=1)


class Resolution(_Strict):
    """Resolves one or more order-line candidate values (e.g. a SKU, a unit-of-measure
    name, a tax code) against the live ERP before the line is built, attaching the result(s)
    onto the line under ``name`` — a plain ``{"from": name}`` in the line body then reads it,
    no special mapping-rule support needed.

    Ported from what every hand-written adapter actually did per line: `_resolve_item`/
    `_resolve_product` (fail-closed: an unknown SKU is catalog drift worth a human looking
    at), `_resolve_unit`/`_resolve_uom` and `_resolve_taxcode`/`_resolve_tax` (graceful: an
    unmatched name just means the line goes out without it, never blocking the order).

    ``values_from`` is a line field — a single value (SKU, UoM name) or a list of candidate
    values (tax codes, since a line can have more than one). ``collect: "first"`` keeps only
    the first candidate that resolves (NetSuite's tax code — see its docstring); ``"all"``
    keeps every one that resolves (Odoo's). ``on_missing: "omit"`` with nothing resolved
    simply leaves ``name`` unset on the line (so the line body's mapping rule for it is
    "optional value with no data", the ordinary case `mapping.py` already handles);
    ``"fail"`` raises a terminal `MappingError` naming the candidate, via ``missing_message``
    (``{value}`` is the unresolved candidate)."""

    name: str
    values_from: str
    operation: list[Step] = Field(min_length=1)
    collect: Literal["first", "all"] = "first"
    on_missing: Literal["fail", "omit"] = "fail"
    missing_message: str | None = None


class RequiredField(_Strict):
    """Validates one top-level order-payload field before any line resolution runs — every
    hand-written adapter checks its customer id (`_customer_id`/`_partner_id`) first thing
    in `submit`, before resolving a single line, so a bad customer id is reported instead of
    a SKU-resolution error that happens to come first."""

    name: str
    format: Literal["integer"] | None = None
    missing_message: str
    invalid_message: str | None = None


class StatusRule(_Strict):
    when: dict[str, list[str]] = Field(min_length=1)
    then: CanonicalStatus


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
    """Runtime rule: a status is transient if it's in `transient`, else terminal — the same
    binary split every hand-written adapter made (no "unknown" bucket). `terminal` is kept
    for documentation/validation (every status appearing somewhere), not read at runtime.
    `body_rules` can override the classification using the response body (e.g. a 200 that is
    actually a business error, or a specific message that should show a reseller a plain
    explanation instead of a generic failure).

    A network-level failure (timeout, connection refused) is always transient — every
    hand-written adapter treats it that way unconditionally, so there's no profile knob
    for it."""

    transient: list[StatusToken] = Field(default_factory=list)
    terminal: list[StatusToken] = Field(default_factory=list)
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
    """A connection detail each erp_instance may set, e.g. SAP's sales organization. Read
    from `ErpTarget.credentials` at runtime (never a secret — those stay in `ErpTarget.secret`,
    resolved via the secret store)."""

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
    operations: dict[OperationName, list[Step]] = Field(default_factory=dict)
    # An operation this ERP genuinely cannot do (e.g. SAP: no write surface — ADR-0026),
    # mapped to the fixed terminal message `submit`/`cancel` should return instead of being
    # attempted. Declaring it here, not by simply omitting the operation, makes the gap a
    # reviewable fact of the profile rather than something that looks like an oversight.
    unsupported: dict[OperationName, str] = Field(default_factory=dict)
    # How a list-returning read operation's lines are joined onto each record (`reads.py`):
    # "none" (the operation's steps already produce the final shape, e.g. no lines needed),
    # "per_item" (a second step, `each`-over the first step's list, queries one order's lines
    # at a time — NetSuite's shape), "grouped" (a second step reads every line in one query
    # and groups them by `erp_order_id` — SAP's shape, one query instead of N).
    list_join: Literal["none", "per_item", "grouped"] = "none"
    # NetSuite's own quantity-as-text drops a redundant trailing ".0" (`2.0` -> `"2"`); Odoo's
    # does not (`2.0` stays `"2.0"`). `"%g"` also mangles a large value (`1234567.0` becomes
    # `"1.23457e+06"`), so this is opt-in per profile, never a blanket default.
    quantity_text: Literal["plain", "drop_trailing_zero"] = "plain"
    # Checked, in order, right after the idempotency check and before any line resolution —
    # matches every hand-written adapter's own submit() order (customer id first).
    require_before_submit: list[RequiredField] = Field(default_factory=list)
    line_resolutions: list[Resolution] = Field(default_factory=list)
    status_rules: list[StatusRule] = Field(default_factory=list)
    errors: ErrorRules = Field(default_factory=ErrorRules)

    @model_validator(mode="after")
    def _core_parts_present(self) -> Profile:
        overlap = set(self.operations) & set(self.unsupported)
        if overlap:
            raise ValueError(f"declared both implemented and unsupported: {sorted(overlap)}")
        for required in ("submit", "fetch_status"):
            if required not in self.operations and required not in self.unsupported:
                raise ValueError(f"every ERP profile needs a '{required}' operation")
        if self.api_style == "SAP_ODATA_V2" and self.sap_odata is None:
            raise ValueError("the SAP OData V2 API style needs 'sap_odata.csrf_fetch_path'")
        return self
