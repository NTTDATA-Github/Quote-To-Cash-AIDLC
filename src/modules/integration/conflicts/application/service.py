"""ConflictService: records order conflicts, reads them for the operator queue, and lets
an operator resolve or dismiss one.

Nothing here changes an order or an ERP record directly - resolving a conflict is an
operator's record of their decision (and, for ACCEPT_ERP/ACCEPT_RESELLER, a signal that
whatever fix they made elsewhere - in the ERP, in the order - should now let the next
delivery attempt through), not an action that itself touches the order or the ERP. The
other closing path stays separate and automatic: `close_for_order`, when a later delivery
of the same order succeeds on its own.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from src.shared.types import generate_id

from ..domain.categories import ConflictCategory, classify
from ..domain.models import (
    OPEN_STATUSES,
    ConflictClosed,
    ConflictNotFound,
    ConflictSource,
    ConflictStatus,
    OpenConflictExists,
    OrderConflict,
    Resolution,
    Severity,
    SeverityRule,
)
from ..infrastructure.llm_classifier import UnavailableCauseClassifier
from ..infrastructure.memory import InMemorySeverityRules
from .causes import cause_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from .ports import CauseClassifier, ConflictRepository, SeverityRuleRepository

# How long an operator has to look at a conflict before it counts as overdue.
SLA = timedelta(hours=8)

# A conflict closed by the system, not by an operator.
DELIVERED_ON_RETRY = "Delivered to the ERP on a later attempt."


class ConflictService:
    def __init__(
        self,
        repo: ConflictRepository,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        rules: SeverityRuleRepository | None = None,
        classifier: CauseClassifier | None = None,
    ) -> None:
        self._repo = repo
        self._clock = clock
        self._rules = rules if rules is not None else InMemorySeverityRules()
        self._classifier = classifier if classifier is not None else UnavailableCauseClassifier()

    def severity_rules(self) -> list[SeverityRule]:
        return self._rules.list()

    def set_severity_rule(
        self, category: str, *, when_rejected: str, when_retrying: str
    ) -> SeverityRule:
        """Changes how urgent one cause is. Applies to conflicts opened from now on."""
        if self._rules.get(category) is None:
            raise ValueError(f"unknown cause '{category}'")
        rule = SeverityRule(
            category=category,
            when_rejected=_severity(when_rejected),
            when_retrying=_severity(when_retrying),
        )
        self._rules.update(rule)
        return rule

    def record_failure(
        self,
        *,
        tenant_id: str,
        order_id: str,
        reason_code: str,
        reason: str,
        terminal: bool,
        source: str = ConflictSource.DELIVERY.value,
        conflicting_fields: list[dict[str, str]] | None = None,
    ) -> OrderConflict:
        """Opens a conflict for this order, or updates the open one of the same `source`. A
        rejected delivery is high severity; a transient one, still being retried, is medium.
        `conflicting_fields` carries the two-sided value diffs for a value mismatch (ADR-0027)."""
        rule = self._rules.get(classify(reason_code, reason).value)
        severity = (
            (rule.when_rejected if terminal else rule.when_retrying) if rule else Severity.HIGH
        )
        # Computed once, here, not on every later read (see ADR history / 0022's migration
        # note): a rule-recognised message never touches the classifier at all; only a
        # message the rule puts in OTHER asks it, and only once per failure, not once per
        # GraphQL read.
        category, category_source = cause_of(reason_code, reason, self._classifier)
        existing = self._repo.find_open_for_order(order_id, source=source)
        if existing is None:
            now = self._clock()
            conflict = OrderConflict(
                conflict_id=generate_id("cnf"),
                tenant_id=tenant_id,
                order_id=order_id,
                reason_code=reason_code,
                reason=reason,
                severity=severity,
                status=ConflictStatus.OPEN,
                attempts=1,
                resolution=None,
                resolution_note="",
                opened_at=now,
                sla_due_at=now + SLA,
                resolved_at=None,
                category=category.value,
                category_source=category_source,
                source=source,
                conflicting_fields=conflicting_fields or [],
            )
            try:
                self._repo.add(conflict)
                return conflict
            except OpenConflictExists:
                # A concurrent failure opened it first. Fall through and update that one.
                existing = self._repo.find_open_for_order(order_id, source=source)
                if existing is None:
                    raise
        existing.reason_code = reason_code
        existing.reason = reason
        existing.severity = severity
        existing.category = category.value
        existing.category_source = category_source
        existing.attempts += 1
        if conflicting_fields is not None:
            existing.conflicting_fields = conflicting_fields
        self._repo.update(existing)
        return existing

    def note_divergence(
        self, *, tenant_id: str, order_id: str, reason_code: str, reason: str
    ) -> OrderConflict | None:
        """Open a conflict for an inbound divergence — e.g. the ERP reported a status the
        order's (terminal) state forbids (ADR-0026). Opened only when the order has no open
        conflict already: we don't yet stack multiple open conflicts of different kinds on
        one order (that needs a per-kind discriminator), so when one is open the divergence
        is left until it closes. Returns the conflict, or None when one was already open."""
        reconcile = ConflictSource.RECONCILE.value
        if self._repo.find_open_for_order(order_id, source=reconcile) is not None:
            return None
        return self.record_failure(
            tenant_id=tenant_id,
            order_id=order_id,
            reason_code=reason_code,
            reason=reason,
            terminal=True,
            source=ConflictSource.RECONCILE.value,
        )

    def note_value_conflict(
        self, *, tenant_id: str, order_id: str, fields: list[dict[str, str]]
    ) -> OrderConflict | None:
        """Open or refresh a RECONCILE value-mismatch conflict carrying the two-sided field
        diffs (ADR-0027 step 2). If a *different* reconcile divergence already holds the single
        open-RECONCILE slot for this order, skip (no stacking yet); an existing value mismatch
        is refreshed with the current diffs."""
        if not fields:
            return None
        existing = self._repo.find_open_for_order(order_id, source=ConflictSource.RECONCILE.value)
        if existing is not None and existing.reason_code != "value_mismatch":
            return None
        plural = "field" if len(fields) == 1 else "fields"
        return self.record_failure(
            tenant_id=tenant_id,
            order_id=order_id,
            reason_code="value_mismatch",
            reason=f"{len(fields)} {plural} differ between the platform and the ERP.",
            terminal=True,
            source=ConflictSource.RECONCILE.value,
            conflicting_fields=fields,
        )

    def close_for_order(self, order_id: str) -> OrderConflict | None:
        """Closes the open DELIVERY conflict for an order whose delivery has now succeeded.
        Returns None when there was nothing open, which is the usual case. A RECONCILE
        divergence is left alone — delivery succeeding doesn't resolve a data divergence."""
        existing = self._repo.find_open_for_order(order_id, source=ConflictSource.DELIVERY.value)
        if existing is None:
            return None
        existing.status = ConflictStatus.RESOLVED
        existing.resolution_note = DELIVERED_ON_RETRY
        existing.resolved_at = self._clock()
        self._repo.update(existing)
        return existing

    def resolve(
        self, conflict_id: str, *, resolution: Resolution, note: str, performed_by: str
    ) -> OrderConflict:
        """An operator's manual decision - accept the ERP's rejection (ACCEPT_ERP), accept
        the reseller's order was right (ACCEPT_RESELLER), or dismiss it outright (DISMISS,
        which lands on DISMISSED rather than RESOLVED). Distinct from `close_for_order`'s
        automatic path (a later delivery succeeding), which this never touches and never
        races with - that path only fires from the delivery handler, this only from an
        explicit operator action."""
        conflict = self.get(conflict_id)
        if not self.is_open(conflict):
            raise ConflictClosed(conflict_id)
        is_dismiss = resolution is Resolution.DISMISS
        conflict.status = ConflictStatus.DISMISSED if is_dismiss else ConflictStatus.RESOLVED
        conflict.resolution = resolution
        conflict.resolution_note = note
        conflict.resolved_by = performed_by
        conflict.resolved_at = self._clock()
        self._repo.update(conflict)
        return conflict

    def resolution_needs_approval(self, conflict: OrderConflict, resolution: Resolution) -> bool:
        """A resolution that overrides the ERP with the reseller's own claim, on a cause
        where the two actually disagree about a value (not just availability), needs a
        second person's sign-off before it takes effect (BE-06) — the one case the UI
        design's own fixtures model as an approval choice ("Honour the quote, 19.99").
        Checked here so every caller (the single and bulk resolve mutations) applies the
        same rule — never a client-supplied flag."""
        if resolution is not Resolution.ACCEPT_RESELLER:
            return False
        category = conflict.category or classify(conflict.reason_code, conflict.reason).value
        return (
            category == ConflictCategory.PRICE_MISMATCH.value
            or conflict.reason_code == "value_mismatch"
        )

    def assign(self, conflict_id: str, *, assignee: str) -> OrderConflict:
        """An operator claims a conflict (ADR-0027 step 3): records who is on it and moves an
        OPEN conflict to IN_REVIEW. Re-claiming an in-review one just changes the owner. A
        resolved or dismissed conflict cannot be claimed."""
        conflict = self.get(conflict_id)
        if not self.is_open(conflict):
            raise ConflictClosed(conflict_id)
        conflict.assigned_to = assignee
        if conflict.status is ConflictStatus.OPEN:
            conflict.status = ConflictStatus.IN_REVIEW
        self._repo.update(conflict)
        return conflict

    def list(self, status: ConflictStatus | None = None) -> list[OrderConflict]:
        return self._repo.list(status)

    def get(self, conflict_id: str) -> OrderConflict:
        conflict = self._repo.get(conflict_id)
        if conflict is None:
            raise ConflictNotFound(conflict_id)
        return conflict

    def is_open(self, conflict: OrderConflict) -> bool:
        return conflict.status in OPEN_STATUSES


def _severity(value: str) -> Severity:
    try:
        return Severity(value)
    except ValueError as e:
        raise ValueError(f"unknown severity '{value}'") from e
