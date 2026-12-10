"""ErpInstanceService — register and read ERP erp_instances (operator-facing)."""

from __future__ import annotations

from typing import TYPE_CHECKING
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
from ..domain.models import ErpInstance, ErpInstanceStatus, normalize_erp_type

if TYPE_CHECKING:
    from src.shared.erp_probe import ErpProbe, ProbeSample
    from src.shared.secrets import SecretStore

    from .ports import ErpInstanceRepository, NativeConnectionProbe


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
    ) -> ErpInstance:
        """`secret` is the raw credential (password/API key/token) — generated into a
        secret store reference here, same discipline as `WebhookEndpointService`
        (ADR-0021); the operator never hand-pastes a `secret_ref`. `auth_type="NONE"`
        (the only case with nothing to protect) skips the secret store entirely rather
        than writing an empty value it would reject.

        Validates the free-typed fields a typo most often lands in: a erp_instance with a
        blank label, a blank erp_type, or a base_url that isn't actually a URL would
        otherwise sit silently until the first probe or delivery fails against it."""
        _check_label_and_url(label, base_url)
        if not normalize_erp_type(erp_type):
            raise ValueError("erp_type must not be blank")
        if auth_type not in AuthType.__members__:
            raise ValueError(f"unknown auth_type {auth_type!r}")
        erp_instance_id = ErpInstanceId(generate_id("inst"))
        secret_ref = ""
        if secret:
            secret_ref = f"erp-erp_instance/{erp_instance_id}"
            self._secrets.put_secret(secret_ref, secret)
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
        )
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
    ) -> ErpInstance:
        """Edit what the operator typed at registration. `erp_type` and `auth_type` are
        fixed: changing them would silently change which adapter handles the erp_instance.
        A `None` or blank `secret` keeps the stored one, so an edit never needs the
        password re-typed."""
        _check_label_and_url(label, base_url)
        erp_instance = self._repository.get(erp_instance_id)
        if erp_instance is None:
            raise ErpInstanceNotFound(str(erp_instance_id))
        if secret:
            if not erp_instance.secret_ref:
                erp_instance.secret_ref = f"erp-erp_instance/{erp_instance_id}"
            self._secrets.put_secret(erp_instance.secret_ref, secret)
        erp_instance.label = label
        erp_instance.base_url = base_url
        erp_instance.credentials = credentials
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
