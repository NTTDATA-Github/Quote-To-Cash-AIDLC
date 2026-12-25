"""ErpInstance domain model."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Literal

from .erp_catalog import TARGET_SECRET, find_erp

if TYPE_CHECKING:
    from src.shared.types import ErpInstanceId


def normalize_erp_type(value: str) -> str:
    """The one place `erp_type` is canonicalized (ADR-0021) — same input always compares
    equal regardless of how an operator typed it, so "Shopify" and "shopify" are the same
    ERP for the dedupe check in `MappingService` (ADR-0022), not two accidental ones."""
    return value.strip().upper()


class ErpInstanceStatus(str, Enum):
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"


# BE-12's four named checks (`ConnectionCheck` in the UI). `sign_in`/`reachable` are run on
# demand (`ErpInstanceService.run_checks`, a live probe against the ERP); `sending`/`reading`
# are never fired on demand — they're a passive readout of the most recent real delivery/
# reconcile outcome, pushed in by `DeliveryHandler`/`ReconcileSweeper` via `record_check`
# (BE-12 report: firing a real `submit` just to answer a health question would create orders).
CheckKind = Literal["sign_in", "reachable", "sending", "reading"]
CheckOutcome = Literal["passed", "failed", "not_run"]
_CHECK_KINDS: tuple[CheckKind, ...] = ("sign_in", "reachable", "sending", "reading")
_NOT_RUN_NOTES: dict[CheckKind, str] = {
    "sign_in": "Not checked yet",
    "reachable": "Not checked yet",
    "sending": "Not sent yet",
    "reading": "Not read yet",
}


@dataclass
class ConnectionCheck:
    kind: CheckKind
    outcome: CheckOutcome
    at: str | None = None  # ISO 8601, when it last happened
    note: str | None = None
    answer_ms: int | None = None


# BE-12: `SecretInfo` — never the secret itself, only what was captured the moment it was
# written (`ErpInstanceService.register`/`update`). Not backfilled for a erp_instance whose
# secret predates this field (Key Vault has no "saved by/when" metadata to recover it from).
@dataclass
class SecretInfo:
    saved_at: str
    saved_by: str
    # `None` for a secret shorter than 4 characters — showing it in full would defeat the
    # point of only ever exposing "the last 4 characters".
    last4: str | None


# BE-20: config for `ReconcileSweeper`'s existing status-polling loop — a genuinely
# separate concern from `RetryPolicy`/`ErrorSettings` (BE-08's error-retry config), not a
# new polling mechanism. Defaults match the UI's own fixtures (`connections/fixtures.ts
# .standardPolling`): fresh open orders are read `batch_size` at a time, every
# `every_minutes`; an order still open past `older_than_days` is read on the slower
# `older_every_hours` cadence instead (closed orders are never read).
@dataclass
class PollingConfig:
    batch_size: int = 50
    every_minutes: int = 15
    older_than_days: int = 14
    older_every_hours: int = 2


@dataclass
class ErpInstance:
    """One ERP instance (e.g. one Odoo database). Operator-only identity.

    `erp_type` is a normalized string, not a closed enum (ADR-0021) — a erp_instance can
    exist for a brand-new ERP before any code has been written for it. Whether delivery
    actually works for this type is a separate, derived fact (`hasAdapter`, read from the
    adapter registry at query time — see `composition.py`'s `has_adapter`), never stored
    here.

    `secret_ref` is a secret store reference — never the raw credential (SECURITY-12).
    `label` is operator-only and must never reach a reseller surface (FR-19).

    `webhook_secret_ref` is a SEPARATE secret store reference from `secret_ref`: the
    former is our credential for logging into the ERP, the latter is the credential the
    ERP uses to prove a webhook call came from it. Reusing one secret for both would mean
    a leaked webhook URL (which, for Odoo's shared-secret-in-path scheme, is the ERP admin
    UI's Automation Rule config — not a secret store) also leaks ERP login access. `None`
    until a erp_instance's webhook is onboarded (target-architecture.md 5a: until then it
    silently relies on the reconciliation sweeper).

    `credentials` is a generic, adapter-interpreted bag of *non-secret* erp_instance
    parameters — e.g. Odoo needs `{"database": ..., "username": ...}`; a token-auth ERP
    (NetSuite, ERPNext) might need an account id, or nothing at all here (everything in
    `secret_ref`). This replaced fixed `database`/`username` fields, which forced Odoo's
    login shape onto every future ERP regardless of whether it fit (ADR-0012).

    `auth_type` (ADR-0021) is read only by the generic onboarding probe for a erp_instance
    that has no adapter yet — one of `src.shared.erp_auth.AuthType`'s values, interpreted
    against this same `credentials` bag plus the resolved secret. Once a real adapter
    exists for this `erp_type`, the adapter owns its own auth logic and this field is
    simply never read again; it defaults to `"NONE"` for every erp_instance that was never
    probed this way (including every erp_instance created before this field existed).
    """

    erp_instance_id: ErpInstanceId
    erp_type: str
    label: str
    base_url: str
    credentials: dict[str, str]
    secret_ref: str
    status: ErpInstanceStatus = ErpInstanceStatus.ACTIVE
    webhook_secret_ref: str | None = None
    auth_type: str = "NONE"
    # BE-12 additions, all straightforward exposure with no new lifecycle:
    environment: Literal["production", "sandbox"] = "production"
    since: str | None = None  # ISO 8601, set once at `register()` time
    timeout_seconds: float | None = None  # None = use this erp_type's configured default
    secret_info: SecretInfo | None = None
    checks: dict[CheckKind, ConnectionCheck] = field(default_factory=dict)
    # BE-20: max concurrent requests this connection allows, and a real (never fabricated)
    # count of requests actually in flight right now — see `ErpInstanceRepository
    # .increment_in_use`/`decrement_in_use`, called from `DeliveryHandler`/`ReconcileSweeper`
    # around every real adapter call, never just incremented on a timer.
    request_limit: int = 4
    in_use_requests: int = 0
    polling: PollingConfig = field(default_factory=PollingConfig)

    @property
    def is_active(self) -> bool:
        return self.status is ErpInstanceStatus.ACTIVE

    @property
    def needs_secret(self) -> bool:
        """Whether this erp_instance can't go live without a secret (BE-12). Checked
        against the real catalog (`erp_catalog.py`), not `auth_type` alone: NetSuite's
        catalog entry is honestly `auth_type="NONE"` (it signs every request itself via
        OAuth1, bypassing the generic `AuthConfig` probe entirely — see the catalog's own
        comment) but still needs a secret. An erp_type with no catalog entry (the "Other"
        onboarding path, ADR-0021) falls back to `auth_type`, since that's exactly what the
        generic onboarding probe reads."""
        spec = find_erp(self.erp_type)
        if spec is not None:
            return any(f.target == TARGET_SECRET for f in spec.fields)
        return self.auth_type != "NONE"

    @property
    def is_live(self) -> bool:
        """Has what it needs to actually be used — a secret, if `needs_secret`. `since`
        (set once, the moment this first becomes true) and the `not_live` health state are
        both derived from this, not from a separate draft/lifecycle status (advisor
        review, BE-12 report): an in-progress connection (the one Slice 3's sign-in
        invite targets) is simply one that isn't live yet by this same rule."""
        return bool(self.secret_ref) or not self.needs_secret

    @property
    def all_checks(self) -> list[ConnectionCheck]:
        """All four named checks, in a fixed order, a kind that's never been run defaulting
        to `not_run` — the single place that fills in the gaps in `self.checks` (which only
        ever holds the kinds actually run/recorded so far), so both `run_checks`'s return
        value and the GraphQL `checks` list always show all four, not just whichever
        happen to be stored (BE-12 advisor review: a never-checked connection was
        returning an empty list)."""
        return [
            self.checks.get(kind) or ConnectionCheck(kind, "not_run", note=_NOT_RUN_NOTES[kind])
            for kind in _CHECK_KINDS
        ]

    @property
    def health(self) -> Literal["working", "cant_sign_in", "unreachable", "not_live", "paused"]:
        """Same precedence as the UI's own fixture rules (`connections/rules.ts
        .deriveHealth`): paused beats every check; `not_live` beats everything but paused;
        a failed `sign_in` beats a failed `reachable`/`sending`/`reading`."""
        if self.status is ErpInstanceStatus.PAUSED:
            return "paused"
        if not self.is_live:
            return "not_live"
        if self.checks.get("sign_in") and self.checks["sign_in"].outcome == "failed":
            return "cant_sign_in"
        if any(
            self.checks.get(kind) and self.checks[kind].outcome == "failed"
            for kind in ("reachable", "sending", "reading")
        ):
            return "unreachable"
        return "working"
