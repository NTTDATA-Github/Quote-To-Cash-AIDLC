"""ErpInstanceService — register and read ERP erp_instances (operator-facing)."""

from __future__ import annotations

import time
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal
from urllib.parse import urlparse

from src.shared.erp_auth import AuthConfig, AuthType
from src.shared.erp_probe import SampleRequestSpec
from src.shared.messaging.facts import FactPublisher, make_fact
from src.shared.types import ErpInstanceId, generate_id

from ..domain.errors import ErpInstanceNotFound
from ..domain.events import (
    ERP_INSTANCE_PAUSED,
    ERP_INSTANCE_REGISTERED,
    ERP_INSTANCE_REMOVED,
    ERP_INSTANCE_RENAMED,
    ERP_INSTANCE_RESUMED,
    ERP_INSTANCE_UPDATED,
)
from ..domain.models import (
    CheckKind,
    ConnectionCheck,
    ErpInstance,
    ErpInstanceStatus,
    SecretInfo,
    normalize_erp_type,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from src.shared.erp_probe import ErpProbe, ProbeSample
    from src.shared.secrets import SecretStore

    from .ports import ErpInstanceRepository, NativeConnectionProbe

_SIGN_IN_STATUSES = (401, 403)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _secret_info(secret: str, *, saved_by: str) -> SecretInfo:
    return SecretInfo(
        saved_at=_now_iso(), saved_by=saved_by, last4=secret[-4:] if len(secret) >= 4 else None
    )


class ErpInstanceService:
    def __init__(
        self,
        repository: ErpInstanceRepository,
        facts: FactPublisher,
        secrets: SecretStore,
        probe: ErpProbe,
        native_probe: NativeConnectionProbe | None = None,
    ) -> None:
        self._repository = repository
        self._facts = facts
        self._secrets = secrets
        self._probe = probe
        self._native_probe = native_probe

    def register(
        self,
        *,
        erp_type: str,
        label: str,
        base_url: str,
        credentials: dict[str, str],
        secret: str | None,
        auth_type: str = "NONE",
        webhook_secret_ref: str | None = None,
        environment: Literal["production", "sandbox"] = "production",
        timeout_seconds: float | None = None,
        saved_by: str = "",
    ) -> ErpInstance:
        """`secret` is the raw credential (password/API key/token) — generated into a
        secret store reference here, same discipline as `WebhookEndpointService`
        (ADR-0021); the operator never hand-pastes a `secret_ref`. `auth_type="NONE"`
        (the only case with nothing to protect) skips the secret store entirely rather
        than writing an empty value it would reject.

        Validates the free-typed fields a typo most often lands in: a erp_instance with a
        blank label, a blank erp_type, or a base_url that isn't actually a URL would
        otherwise sit silently until the first probe or delivery fails against it.

        `since` (BE-12) is set only once this erp_instance is actually live (`is_live`) —
        `None` for one that needs a secret and doesn't have one yet (the "in-progress
        connection" Slice 3's sign-in invite targets), set the moment `update()` supplies
        one."""
        _check_label_and_url(label, base_url)
        if not normalize_erp_type(erp_type):
            raise ValueError("erp_type must not be blank")
        if auth_type not in AuthType.__members__:
            raise ValueError(f"unknown auth_type {auth_type!r}")
        erp_instance_id = ErpInstanceId(generate_id("inst"))
        secret_ref = ""
        secret_info = None
        if secret:
            secret_ref = f"erp-erp_instance/{erp_instance_id}"
            self._secrets.put_secret(secret_ref, secret)
            secret_info = _secret_info(secret, saved_by=saved_by)
        erp_instance = ErpInstance(
            erp_instance_id=erp_instance_id,
            erp_type=normalize_erp_type(erp_type),
            label=label,
            base_url=base_url,
            credentials=credentials,
            secret_ref=secret_ref,
            status=ErpInstanceStatus.ACTIVE,
            webhook_secret_ref=webhook_secret_ref,
            auth_type=auth_type,
            environment=environment,
            timeout_seconds=timeout_seconds,
            secret_info=secret_info,
        )
        erp_instance.since = _now_iso() if erp_instance.is_live else None
        self._repository.add(erp_instance)
        self._publish(erp_instance, ERP_INSTANCE_REGISTERED)
        return erp_instance

    def get(self, erp_instance_id: ErpInstanceId) -> ErpInstance | None:
        return self._repository.get(erp_instance_id)

    def test_endpoint(self, erp_instance_id: ErpInstanceId, *, path: str = "") -> ProbeSample:
        """A single reachability+auth check against this erp_instance's `base_url`, using
        its stored `auth_type`/`credentials`/`secret_ref` (ADR-0021) — nothing retyped.

        Unlike `MappingService.probe_samples` (which gates on mapping *eligibility*), this
        works for any erp_instance regardless of whether its `erp_type` already has an
        adapter — it answers only "can we reach it, does the auth work", so the operator
        can confirm a erp_instance before (or after) it is used anywhere. The result is a
        `ProbeSample` with `error` set on failure, never an exception, so the caller
        renders the ERP's own message instead of a 500."""
        erp_instance = self._repository.get(erp_instance_id)
        if erp_instance is None:
            raise ErpInstanceNotFound(str(erp_instance_id))
        return self._probe_now(erp_instance, path=path)

    def _probe_now(self, erp_instance: ErpInstance, *, path: str = "") -> ProbeSample:
        if self._native_probe is not None:
            secret = (
                self._secrets.get_secret(erp_instance.secret_ref) if erp_instance.secret_ref else ""
            )
            native = self._native_probe(
                erp_instance.erp_type,
                erp_instance.base_url,
                dict(erp_instance.credentials),
                secret,
            )
            if native is not None:
                return native
        auth = AuthConfig(
            auth_type=AuthType(erp_instance.auth_type), params=dict(erp_instance.credentials)
        )
        [sample] = self._probe.fetch_samples(
            base_url=erp_instance.base_url,
            auth=auth,
            secret_ref=erp_instance.secret_ref or None,
            requests=[SampleRequestSpec(label="test", path=path)],
        )
        return sample

    def run_checks(self, erp_instance_id: ErpInstanceId) -> list[ConnectionCheck]:
        """Runs `sign_in`/`reachable` now (a live probe); reads back whatever `sending`/
        `reading` were last pushed in by a real delivery/reconcile (`record_check`) — never
        fires a real order submission just to answer a health question (BE-12 report).

        Classification (no string-parsing of the probe's own error message): an HTTP
        401/403 is "reached the ERP, it rejected our credentials" (`sign_in` fails,
        `reachable` passes); anything else that fails is `reachable` failing and `sign_in`
        staying unproven (`not_run`) rather than guessed at."""
        erp_instance = self._repository.get(erp_instance_id)
        if erp_instance is None:
            raise ErpInstanceNotFound(str(erp_instance_id))
        now = _now_iso()
        if not erp_instance.is_live:
            sign_in = ConnectionCheck("sign_in", "not_run", note="No secret saved yet")
            reachable = ConnectionCheck("reachable", "not_run", note="No secret saved yet")
        else:
            t0 = time.monotonic()
            sample = self._probe_now(erp_instance)
            answer_ms = round((time.monotonic() - t0) * 1000)
            if sample.error is None:
                sign_in = ConnectionCheck("sign_in", "passed", at=now, answer_ms=answer_ms)
                reachable = ConnectionCheck("reachable", "passed", at=now, answer_ms=answer_ms)
            elif sample.status_code in _SIGN_IN_STATUSES:
                sign_in = ConnectionCheck(
                    "sign_in", "failed", at=now, note=sample.error, answer_ms=answer_ms
                )
                reachable = ConnectionCheck("reachable", "passed", at=now, answer_ms=answer_ms)
            else:
                reachable = ConnectionCheck(
                    "reachable", "failed", at=now, note=sample.error, answer_ms=answer_ms
                )
                sign_in = ConnectionCheck(
                    "sign_in", "not_run", note="Couldn't test sign-in — the ERP didn't respond"
                )
        # A `checks`-only *patch* (BE-12): merged onto whatever is stored right now, by the
        # repository, never a full read-modify-write of the whole `checks` dict from this
        # now-possibly-stale snapshot — that would lose a `sending`/`reading` outcome a
        # real delivery/reconcile recorded while this probe (which can take seconds) ran.
        self._repository.update_checks(
            erp_instance_id, {"sign_in": sign_in, "reachable": reachable}
        )
        erp_instance = self._repository.get(erp_instance_id)
        assert erp_instance is not None  # just written above
        return erp_instance.all_checks

    def record_check(
        self,
        erp_instance_id: ErpInstanceId,
        kind: CheckKind,
        outcome: Literal["passed", "failed"],
        *,
        note: str | None = None,
    ) -> None:
        """Pushed in by a real delivery (`sending`) or reconcile/webhook status read
        (`reading`) — `DeliveryHandler`/`ReconcileSweeper` call this after a real attempt,
        never the other way around (`run_checks` never fires one). A patch, not a full
        `checks` replace (see `run_checks`) — and the repository itself silently does
        nothing for an erp_instance that no longer exists, since a late-arriving report
        about a removed erp_instance is not worth failing the delivery/reconcile call over."""
        check = ConnectionCheck(kind, outcome, at=_now_iso(), note=note)
        self._repository.update_checks(erp_instance_id, {kind: check})

    def pause(self, erp_instance_id: ErpInstanceId) -> ErpInstance:
        """Stops new deliveries being routed here (`ErpInstancesResolver.resolve` only
        returns active erp_instances) without deleting anything it's referenced by."""
        erp_instance = self._repository.get(erp_instance_id)
        if erp_instance is None:
            raise ErpInstanceNotFound(str(erp_instance_id))
        erp_instance.status = ErpInstanceStatus.PAUSED
        self._repository.update(erp_instance)
        self._publish(erp_instance, ERP_INSTANCE_PAUSED)
        return erp_instance

    def resume(self, erp_instance_id: ErpInstanceId) -> ErpInstance:
        erp_instance = self._repository.get(erp_instance_id)
        if erp_instance is None:
            raise ErpInstanceNotFound(str(erp_instance_id))
        erp_instance.status = ErpInstanceStatus.ACTIVE
        self._repository.update(erp_instance)
        self._publish(erp_instance, ERP_INSTANCE_RESUMED)
        return erp_instance

    def set_request_limit(self, erp_instance_id: ErpInstanceId, max_concurrent: int) -> ErpInstance:
        """Operator-settable max concurrent requests (BE-20's `setRequestLimit`
        mutation) — same 1-20 range the UI itself validates, enforced again here since a
        GraphQL caller never has to go through the UI's own form."""
        if not 1 <= max_concurrent <= 20:
            raise ValueError("max_concurrent must be between 1 and 20")
        erp_instance = self._repository.get(erp_instance_id)
        if erp_instance is None:
            raise ErpInstanceNotFound(str(erp_instance_id))
        erp_instance.request_limit = max_concurrent
        self._repository.update(erp_instance)
        self._publish(erp_instance, ERP_INSTANCE_UPDATED)
        return erp_instance

    @contextmanager
    def track_request(self, erp_instance_id: ErpInstanceId) -> Iterator[None]:
        """Wraps one real request to this connection (BE-20) — `DeliveryHandler`/
        `ReconcileSweeper` hold this for exactly the duration of one real adapter call, so
        `ErpInstance.in_use_requests` is always an honest count of what's in flight right
        now, never a value derived any other way. Decrements even if the call raises."""
        self._repository.increment_in_use(erp_instance_id)
        try:
            yield
        finally:
            self._repository.decrement_in_use(erp_instance_id)

    def rename(self, erp_instance_id: ErpInstanceId, label: str) -> ErpInstance:
        """Cosmetic only — nothing keys off `label` (routing/mapping/webhooks all
        use `erp_instance_id`), so this never touches anything downstream."""
        if not label.strip():
            raise ValueError("label must not be blank")
        erp_instance = self._repository.get(erp_instance_id)
        if erp_instance is None:
            raise ErpInstanceNotFound(str(erp_instance_id))
        erp_instance.label = label
        self._repository.update(erp_instance)
        self._publish(erp_instance, ERP_INSTANCE_RENAMED)
        return erp_instance

    def update(
        self,
        erp_instance_id: ErpInstanceId,
        *,
        label: str,
        base_url: str,
        credentials: dict[str, str],
        secret: str | None,
        environment: Literal["production", "sandbox"] | None = None,
        timeout_seconds: float | None = None,
        saved_by: str = "",
    ) -> ErpInstance:
        """Edit what the operator typed at registration. `erp_type` and `auth_type` are
        fixed: changing them would silently change which adapter handles the erp_instance.
        A `None` or blank `secret` keeps the stored one, so an edit never needs the
        password re-typed. `environment`/`timeout_seconds` default to "no change" (`None`)
        — omitting them from an edit must not silently reset either to a default."""
        _check_label_and_url(label, base_url)
        erp_instance = self._repository.get(erp_instance_id)
        if erp_instance is None:
            raise ErpInstanceNotFound(str(erp_instance_id))
        # A fixed password, a moved base_url, or changed credentials (a corrected
        # username/database) invalidates whatever `sign_in`/`reachable` last reported —
        # without this, a just-corrected secret still shows last check's `cant_sign_in`
        # until the next `run_checks` (BE-12 advisor review).
        stale_checks = (
            bool(secret)
            or erp_instance.base_url != base_url
            or erp_instance.credentials != credentials
        )
        if secret:
            if not erp_instance.secret_ref:
                erp_instance.secret_ref = f"erp-erp_instance/{erp_instance_id}"
            self._secrets.put_secret(erp_instance.secret_ref, secret)
            erp_instance.secret_info = _secret_info(secret, saved_by=saved_by)
        erp_instance.label = label
        erp_instance.base_url = base_url
        erp_instance.credentials = credentials
        if environment is not None:
            erp_instance.environment = environment
        if timeout_seconds is not None:
            erp_instance.timeout_seconds = timeout_seconds
        if stale_checks:
            # Also drops a failed `sending`/`reading` (not just `sign_in`/`reachable`):
            # a 401 during delivery stays recorded as `sending: failed` — without this, a
            # just-corrected secret would leave health stuck on `unreachable` until the
            # next real delivery happened to succeed (BE-12 advisor review).
            erp_instance.checks = {
                kind: check
                for kind, check in erp_instance.checks.items()
                if kind not in ("sign_in", "reachable") and check.outcome != "failed"
            }
        if erp_instance.since is None and erp_instance.is_live:
            erp_instance.since = _now_iso()
        self._repository.update(erp_instance)
        self._publish(erp_instance, ERP_INSTANCE_UPDATED)
        return erp_instance

    def complete_sign_in(
        self, erp_instance_id: ErpInstanceId, secret: str, *, saved_by: str = ""
    ) -> ErpInstance:
        """BE-19: sets the secret for a connection still waiting on one — the same effect
        `update`'s own `secret` handling has, without the whole label/base_url/credentials
        form resubmitted. The one field a sign-in invite's redeemer actually supplies."""
        erp_instance = self._repository.get(erp_instance_id)
        if erp_instance is None:
            raise ErpInstanceNotFound(str(erp_instance_id))
        if not erp_instance.secret_ref:
            erp_instance.secret_ref = f"erp-erp_instance/{erp_instance_id}"
        self._secrets.put_secret(erp_instance.secret_ref, secret)
        erp_instance.secret_info = _secret_info(secret, saved_by=saved_by)
        # Same "a fixed secret invalidates the last sign_in/reachable/sending/reading
        # result" reasoning as `update`'s own `stale_checks` branch.
        erp_instance.checks = {
            kind: check
            for kind, check in erp_instance.checks.items()
            if kind not in ("sign_in", "reachable") and check.outcome != "failed"
        }
        if erp_instance.since is None and erp_instance.is_live:
            erp_instance.since = _now_iso()
        self._repository.update(erp_instance)
        self._publish(erp_instance, ERP_INSTANCE_UPDATED)
        return erp_instance

    def delete(self, erp_instance_id: ErpInstanceId) -> None:
        """Hard-removes a erp_instance. Callers (the GraphQL resolver) must check first
        that nothing still points at it — a binding or a subsidiary's ERP route — since
        a subsidiary's route lives in `sales.quoting`, and `reference` (a leaf subdomain,
        import-linter-enforced) can't depend on `sales` to check that here itself."""
        erp_instance = self._repository.get(erp_instance_id)
        if erp_instance is None:
            raise ErpInstanceNotFound(str(erp_instance_id))
        self._repository.remove(erp_instance_id)
        self._publish(erp_instance, ERP_INSTANCE_REMOVED)

    def _publish(self, erp_instance: ErpInstance, event_type: str) -> None:
        # Never the secret refs — a fact is a notification other domains may log/inspect,
        # not a place to leak credential pointers.
        self._facts.publish(
            make_fact(
                stream_id=str(erp_instance.erp_instance_id),
                aggregate_type="ErpInstance",
                event_type=event_type,
                payload={
                    "erp_instance_id": str(erp_instance.erp_instance_id),
                    "erp_type": erp_instance.erp_type,
                    "label": erp_instance.label,
                    "status": erp_instance.status.value,
                },
            )
        )


def _check_label_and_url(label: str, base_url: str) -> None:
    """Validates the free-typed fields a typo most often lands in: a blank label or a
    base_url that isn't a URL would otherwise sit silently until the first probe or
    delivery fails against it."""
    if not label.strip():
        raise ValueError("label must not be blank")
    parsed = urlparse(base_url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"base_url must be a full http(s) URL, got {base_url!r}")
