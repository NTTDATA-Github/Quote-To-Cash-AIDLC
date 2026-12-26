"""Worker entrypoint (postgres/Azure deployment).

Builds the postgres-profile container (same composition root as the API), then starts:
- one `ServiceBusConsumerRunner` per subscription (order-processing / order-delivery /
  projections / webhook-dispatch), each handler wrapped so it dedupes on `event_id` via
  `processed_events` BEFORE calling into the module handler — the handler itself only has
  to be correct, not idempotent (item A's carried-forward note: the projection store's
  own conflict-handling is a second line of defense, not a substitute for this).
- the outbox `RelayRunner` (Postgres outbox -> Service Bus topic).
- the `ReconcileScheduler` (periodic fallback sweep for missed webhooks).

`webhook-dispatch` now has a consumer (`container.webhook_dispatcher.handle`) —
outbound webhooks are still secondary to GraphQL as the primary read path, but the queue
is no longer just provisioned-and-idle: a reseller-registered endpoint actually gets
called. `WebhookDispatchService` raises for redrive itself (mirroring `DeliveryHandler`),
so this consumer needs no special handling beyond the same dedupe wrapper as the others.

Not built: per-erp_instance circuit breaker (plan item C mentions it; deferred — a
transient ERP failure today just raises `DeliveryRetry`, which the Service Bus redelivery/
backoff already turns into bounded retries. A breaker that trips PER ERP_INSTANCE and
short-circuits without hitting the ERP is real, separable follow-up work, not needed to
get the async pipeline running end-to-end).
"""

from __future__ import annotations

import logging
import signal
import threading
from typing import TYPE_CHECKING

from sqlalchemy import Column, MetaData, String, Table, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from src.composition import build_container
from src.modules.integration.erp.application.retry_sweep import RetrySweeper
from src.modules.integration.mapping.application.processing import process_pending_jobs
from src.shared.config import get_settings
from src.shared.messaging.azure import ServiceBusConsumerRunner, ServiceBusPublisher
from src.shared.persistence.engine import get_session_factory
from src.shared.persistence.relay import OutboxRelay

from .instance_lock import PostgresErpInstanceLock
from .relay_runner import RelayRunner
from .retry_scheduler import RetryScheduler
from .scheduler import ReconcileScheduler

if TYPE_CHECKING:
    from datetime import datetime
    from types import FrameType

    from sqlalchemy.orm import Session, sessionmaker

    from src.shared.eventsourcing import StoredEvent
    from src.shared.types import ErpInstanceId

log = logging.getLogger("worker")

_TERMINAL_STATES = ("CLOSED", "CANCELLED", "REJECTED")
_MAPPING_POLL_SECONDS = 5.0
# BE-28: a schedule's own fastest interval can be minute-level (`schedule_minutes`), so
# this ticks much more often than `RECONCILE_INTERVAL_SECONDS` (default 900s) — that
# default would flatten a minute-scale schedule into an hour-scale one.
_RETRY_POLL_SECONDS = 30.0

_processed_events = Table(
    "processed_events",
    MetaData(),
    Column("consumer", String, primary_key=True),
    Column("event_id", String, primary_key=True),
)


def _dedupe(consumer: str, session_factory: sessionmaker[Session], handler):
    """Wrap a handler so at-least-once redelivery of the same `event_id` to THIS consumer
    is a no-op. Marks processed only after `handler` returns without raising, so a failed
    attempt is still retried (and eventually redriven to the DLQ) rather than silently
    swallowed."""

    def wrapped(event: StoredEvent) -> None:
        session = session_factory()
        try:
            already_seen = (
                session.execute(
                    select(_processed_events.c.event_id).where(
                        _processed_events.c.consumer == consumer,
                        _processed_events.c.event_id == event.event_id,
                    )
                ).first()
                is not None
            )
        finally:
            session.close()
        if already_seen:
            log.info("skip duplicate event_id=%s consumer=%s", event.event_id, consumer)
            return

        handler(event)

        session = session_factory()
        try:
            stmt = pg_insert(_processed_events).values(consumer=consumer, event_id=event.event_id)
            stmt = stmt.on_conflict_do_nothing(index_elements=["consumer", "event_id"])
            session.execute(stmt)
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    return wrapped


def _open_orders_provider(session_factory: sessionmaker[Session]):
    """`created_at` (BE-20) is what `ReconcileScheduler` splits an erp_instance's open
    orders into the fresh/stale polling tiers by — not itself new state, just a column
    this query didn't need before."""
    placeholders = ", ".join(f"'{s}'" for s in _TERMINAL_STATES)

    def provider(erp_instance_id: ErpInstanceId) -> list[tuple[str, datetime]]:
        session = session_factory()
        try:
            rows = session.execute(
                text(
                    f"SELECT erp_order_id, created_at FROM orders "
                    f"WHERE owning_erp_instance_id = :cid AND erp_order_id IS NOT NULL "
                    f"AND state NOT IN ({placeholders})"
                ),
                {"cid": str(erp_instance_id)},
            ).all()
        finally:
            session.close()
        return [(row[0], row[1]) for row in rows]

    return provider


def _due_retry_order_ids_provider(session_factory: sessionmaker[Session]):
    """BE-28: order ids a live `RetryPolicySpec` schedule has made due — `RetrySweeper`
    re-checks each on the real aggregate before redriving it, so this is a cheap, possibly
    slightly-stale candidate scan, not the source of truth. `LIMIT` keeps one slow tick
    bounded; a backlog beyond it just waits for the next tick.
    ponytail: no lock across worker replicas (unlike `ReconcileScheduler`'s own
    `PostgresErpInstanceLock`) — two replicas could both pick up the same order_id in the
    same tick. Harmless today: `RetrySweeper.save` catches the loser's `ConcurrencyError`.
    Add a lock only if that log noise or the wasted work ever actually matters."""

    def provider() -> list[str]:
        session = session_factory()
        try:
            rows = session.execute(
                text(
                    "SELECT order_id FROM orders "
                    "WHERE state = 'RETRYING' AND next_retry_at IS NOT NULL "
                    "AND next_retry_at <= now() LIMIT 200"
                )
            ).all()
        finally:
            session.close()
        return [row[0] for row in rows]

    return provider


def _run_mapping_poll(container, stop: threading.Event) -> None:  # type: ignore[no-untyped-def]
    """Poll the `mapping_jobs` table for PENDING proposal jobs and run them through the
    LLM (`container.mapping_proposer`). A polling loop, not a message consumer: these are
    manual, low-volume, per-new-ERP runs. Sleeps only when it finds nothing, so a backlog
    drains promptly."""
    while not stop.is_set():
        try:
            processed = process_pending_jobs(container.mapping_jobs, container.mapping_proposer)
        except Exception:
            log.exception("mapping poll iteration failed")
            processed = 0
        if processed == 0:
            stop.wait(_MAPPING_POLL_SECONDS)


def main() -> None:  # pragma: no cover - process entrypoint
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    settings = get_settings()
    if settings.profile != "postgres":
        raise SystemExit(f"worker requires APP_PROFILE=postgres (got {settings.profile!r})")

    roles = settings.worker_roles
    if not roles:
        raise SystemExit("WORKER_ROLE resolved to no roles — nothing for this process to do")

    container = build_container(settings)
    session_factory = get_session_factory(settings.database_url)
    assert container.reconcile_sweeper is not None  # guaranteed by the postgres profile

    threads: list[threading.Thread] = []

    # (role, handler) — only the ones this process's roles include are built at all: no
    # queue/subscription lookup, no thread, for a role this process doesn't run.
    consumer_specs = [
        ("order-processing", container.order_processor.handle),
        ("order-delivery", container.delivery_handler.handle),
        ("order-fulfillment", container.order_fulfillment_consumer.handle),
        ("projections", container.order_projector.handle),
        ("webhook-dispatch", container.webhook_dispatcher.handle),
    ]

    # ADR-0023: Service Bus subscription names match the role name exactly (infra/azure/
    # modules/messaging).
    assert settings.azure_servicebus_namespace, "AZURE_SERVICEBUS_NAMESPACE required"
    if "relay" in roles:
        publisher = ServiceBusPublisher(
            settings.azure_servicebus_namespace,
            settings.azure_servicebus_topic,
            connection_string=settings.azure_servicebus_connection_string,
            managed_identity_client_id=settings.azure_managed_identity_client_id,
        )
        relay = RelayRunner(OutboxRelay(session_factory, publisher))
        threads.append(threading.Thread(target=relay.run_forever, name="outbox-relay", daemon=True))

    for role, handler in consumer_specs:
        if role not in roles:
            continue
        consumer = ServiceBusConsumerRunner(
            settings.azure_servicebus_namespace,
            settings.azure_servicebus_topic,
            role,
            _dedupe(role, session_factory, handler),
            settings.azure_servicebus_max_delivery_count,
            connection_string=settings.azure_servicebus_connection_string,
            managed_identity_client_id=settings.azure_managed_identity_client_id,
        )
        threads.append(
            threading.Thread(target=consumer.run_forever, name=f"consumer-{role}", daemon=True)
        )
    if "reconcile" in roles:
        scheduler = ReconcileScheduler(
            container.reconcile_sweeper,
            # BE-20: the full `ErpInstance`, not just its id — `ReconcileScheduler` reads
            # each connection's own `polling` config off it to decide whether it's due.
            erp_instances_provider=container.erp_instances.list_active,
            open_orders_provider=_open_orders_provider(session_factory),
            interval_seconds=settings.reconcile_interval_seconds,
            lock=PostgresErpInstanceLock(session_factory),
        )
        threads.append(
            threading.Thread(target=scheduler.run_forever, name="reconcile-scheduler", daemon=True)
        )

    if "retry" in roles:
        retry_scheduler = RetryScheduler(
            RetrySweeper(container.orders),
            due_order_ids_provider=_due_retry_order_ids_provider(session_factory),
            interval_seconds=_RETRY_POLL_SECONDS,
        )
        threads.append(
            threading.Thread(
                target=retry_scheduler.run_forever, name="retry-scheduler", daemon=True
            )
        )

    stop = threading.Event()

    def _shutdown(signum: int, _frame: FrameType | None) -> None:
        log.info("received signal %s, shutting down", signum)
        stop.set()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    if "mapping" in roles:
        threads.append(
            threading.Thread(
                target=_run_mapping_poll, args=(container, stop), name="mapping-poll", daemon=True
            )
        )

    log.info("worker starting: roles=%s, %d thread(s)", sorted(roles), len(threads))
    for thread in threads:
        thread.start()

    # Threads are daemons (run_forever loops never return); block here so the process
    # stays up, and exit promptly once a shutdown signal flips `stop`.
    stop.wait()
    log.info("worker stopped")


if __name__ == "__main__":
    main()
