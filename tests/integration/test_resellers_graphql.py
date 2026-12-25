"""Operator GraphQL wiring for BE-10's remaining scope: reseller status/contact email,
webhook endpoint health beyond is_active, and registerResellerWebhook's event_types.

Lives under tests/ (not under src/) for the same reason as test_conflicts_graphql.py:
imports the api host layer, which the import-linter layered contract forbids module
code from doing.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

from src.api.graphql.context import GraphQLContext
from src.api.graphql.operator.schema import build_operator_schema
from src.composition import build_container
from src.modules.integration.webhooks_outbound.domain.models import DeliveryStatus, WebhookDelivery
from src.shared.config import Settings, get_settings
from src.shared.types import TenantId, WebhookEndpointId, generate_id

_SCHEMA = build_operator_schema()


def _settings() -> Settings:
    return replace(
        get_settings(),
        profile="memory",
        erp_adapter_mode="stub",
        worker_roles=frozenset(),
        mapping_llm_provider=None,
    )


def _context(container, username: str = "alice") -> GraphQLContext:
    return GraphQLContext(
        container=container,
        tenant_id="tnt_demo",
        roles=("INTEGRATION", "ADMIN"),
        username=username,
    )


def test_reseller_status_and_contact_email_are_settable_and_persist() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    container.resellers.upsert(TenantId("tnt_demo"), "Acme Resellers")

    set_email = _SCHEMA.execute_sync(
        """
        mutation {
            setResellerContactEmail(tenantId: "tnt_demo", contactEmail: "ops@acme.example.com") {
                tenantId name status contactEmail
            }
        }
        """,
        context_value=ctx,
    )
    assert not set_email.errors, set_email.errors
    assert set_email.data["setResellerContactEmail"]["status"] == "active"
    assert set_email.data["setResellerContactEmail"]["contactEmail"] == "ops@acme.example.com"

    paused = _SCHEMA.execute_sync(
        'mutation { pauseReseller(tenantId: "tnt_demo") { status contactEmail } }',
        context_value=ctx,
    )
    assert not paused.errors, paused.errors
    assert paused.data["pauseReseller"]["status"] == "paused"
    # Pausing must not drop the contact email set a moment ago.
    assert paused.data["pauseReseller"]["contactEmail"] == "ops@acme.example.com"

    resumed = _SCHEMA.execute_sync(
        'mutation { resumeReseller(tenantId: "tnt_demo") { status } }', context_value=ctx
    )
    assert resumed.data["resumeReseller"]["status"] == "active"


def test_renaming_a_reseller_does_not_reset_its_status_or_contact_email() -> None:
    """create_binding/rename_reseller both call ResellerRepository.upsert — regression
    guard for the upsert-resets-status bug this ticket's fix had to avoid."""
    container = build_container(_settings())
    ctx = _context(container)
    container.resellers.upsert(TenantId("tnt_demo"), "Acme Resellers")
    _SCHEMA.execute_sync(
        """
        mutation {
            setResellerContactEmail(tenantId: "tnt_demo", contactEmail: "ops@acme.example.com") {
                tenantId
            }
        }
        """,
        context_value=ctx,
    )
    _SCHEMA.execute_sync(
        'mutation { pauseReseller(tenantId: "tnt_demo") { status } }', context_value=ctx
    )

    renamed = _SCHEMA.execute_sync(
        """
        mutation {
            renameReseller(tenantId: "tnt_demo", name: "Acme Resellers Inc") {
                name status contactEmail
            }
        }
        """,
        context_value=ctx,
    )
    assert not renamed.errors, renamed.errors
    assert renamed.data["renameReseller"] == {
        "name": "Acme Resellers Inc",
        "status": "paused",
        "contactEmail": "ops@acme.example.com",
    }


def test_issue_quote_and_submit_order_refuse_a_paused_reseller() -> None:
    """BE-23: `Reseller.status` must measurably stop new business, not just flip a label
    — through the real GraphQL mutations an operator actually uses, full composition
    wiring included (not just the service-level unit test)."""
    container = build_container(_settings())
    ctx = _context(container)
    container.resellers.upsert(TenantId("tnt_demo"), "Acme Resellers")
    company = container.quote_service.create_subsidiary(name="Dist", country="US", language="en")
    container.quote_service.set_erp_route(company.subsidiary_id, "conn_odoo_us")

    # Issue one quote while still active, so submitOrder's own refusal (against an
    # already-issued quote) is tested independently of issueQuote's.
    issued = _SCHEMA.execute_sync(
        f"""
        mutation {{
            issueQuote(
                tenantId: "tnt_demo", subsidiaryId: "{company.subsidiary_id}",
                endCustomerName: "Downstream", shipTo: "1 Main St", currency: "USD",
                validFrom: "2026-01-01", validUntil: "2026-12-31",
                lines: [{{productKey: "ANVIL", name: "Anvil", unitPrice: 10.0}}]
            ) {{ quoteId }}
        }}
        """,
        context_value=ctx,
    )
    assert not issued.errors, issued.errors
    quote_id = issued.data["issueQuote"]["quoteId"]

    paused = _SCHEMA.execute_sync(
        'mutation { pauseReseller(tenantId: "tnt_demo") { status } }', context_value=ctx
    )
    assert paused.data["pauseReseller"]["status"] == "paused"

    refused_quote = _SCHEMA.execute_sync(
        f"""
        mutation {{
            issueQuote(
                tenantId: "tnt_demo", subsidiaryId: "{company.subsidiary_id}",
                endCustomerName: "Downstream", shipTo: "1 Main St", currency: "USD",
                validFrom: "2026-01-01", validUntil: "2026-12-31",
                lines: [{{productKey: "ANVIL", name: "Anvil", unitPrice: 10.0}}]
            ) {{ quoteId }}
        }}
        """,
        context_value=ctx,
    )
    assert refused_quote.errors, "issueQuote must refuse a paused reseller"
    assert "paused" in str(refused_quote.errors[0])

    refused_order = _SCHEMA.execute_sync(
        f"""
        mutation {{
            submitOrder(
                quoteId: "{quote_id}", clientReference: "PO-1",
                lines: [{{productKey: "ANVIL", quantity: 1}}]
            ) {{ orderId }}
        }}
        """,
        context_value=ctx,
    )
    assert refused_order.errors, "submitOrder must refuse against a paused reseller's quote"
    assert "paused" in str(refused_order.errors[0])

    # Resuming lifts both refusals straight away — no residual state leaks through.
    resumed = _SCHEMA.execute_sync(
        'mutation { resumeReseller(tenantId: "tnt_demo") { status } }', context_value=ctx
    )
    assert resumed.data["resumeReseller"]["status"] == "active"
    allowed_order = _SCHEMA.execute_sync(
        f"""
        mutation {{
            submitOrder(
                quoteId: "{quote_id}", clientReference: "PO-1",
                lines: [{{productKey: "ANVIL", quantity: 1}}]
            ) {{ orderId }}
        }}
        """,
        context_value=ctx,
    )
    assert not allowed_order.errors, allowed_order.errors


def test_webhook_endpoint_exposes_health_beyond_is_active() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    registered = _SCHEMA.execute_sync(
        """
        mutation {
            registerResellerWebhook(
                tenantId: "tnt_demo", name: "Orders", url: "https://reseller.example.com/hook"
            ) {
                endpoint { endpointId isActive failing queued lastResponse }
            }
        }
        """,
        context_value=ctx,
    )
    assert not registered.errors, registered.errors
    endpoint = registered.data["registerResellerWebhook"]["endpoint"]
    assert endpoint["isActive"] is True
    assert endpoint["failing"] is False
    assert endpoint["queued"] == 0
    assert endpoint["lastResponse"] is None

    # A delivery still retrying for this endpoint should surface as failing + queued.
    container.webhook_deliveries.upsert(
        WebhookDelivery(
            delivery_id=generate_id("whdlv"),
            endpoint_id=WebhookEndpointId(endpoint["endpointId"]),
            tenant_id=TenantId("tnt_demo"),
            order_id="ord_1",
            event_type="OrderConfirmed",
            event_id="evt_1",
            occurred_at=datetime.now(UTC),
            status=DeliveryStatus.RETRYING,
            attempts=1,
            last_response="HTTP 503",
            payload={},
        )
    )
    after = _SCHEMA.execute_sync(
        '{ webhookEndpoints(tenantId: "tnt_demo") { failing queued lastResponse } }',
        context_value=ctx,
    )
    assert not after.errors, after.errors
    [state] = after.data["webhookEndpoints"]
    assert state == {"failing": True, "queued": 1, "lastResponse": "HTTP 503"}


def test_webhook_endpoint_failing_clears_once_a_later_delivery_succeeds() -> None:
    """A delivery that once exhausted its retries (FAILED) must not mark the endpoint as
    failing forever — only the *latest* delivery's outcome should decide current health."""
    container = build_container(_settings())
    ctx = _context(container)
    registered = _SCHEMA.execute_sync(
        """
        mutation {
            registerResellerWebhook(
                tenantId: "tnt_demo", name: "Orders", url: "https://reseller.example.com/hook"
            ) {
                endpoint { endpointId }
            }
        }
        """,
        context_value=ctx,
    )
    endpoint_id = WebhookEndpointId(
        registered.data["registerResellerWebhook"]["endpoint"]["endpointId"]
    )
    container.webhook_deliveries.upsert(
        WebhookDelivery(
            delivery_id=generate_id("whdlv"),
            endpoint_id=endpoint_id,
            tenant_id=TenantId("tnt_demo"),
            order_id="ord_1",
            event_type="OrderConfirmed",
            event_id="evt_1",
            occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
            status=DeliveryStatus.FAILED,
            attempts=5,
            last_response="HTTP 503",
            payload={},
        )
    )
    container.webhook_deliveries.upsert(
        WebhookDelivery(
            delivery_id=generate_id("whdlv"),
            endpoint_id=endpoint_id,
            tenant_id=TenantId("tnt_demo"),
            order_id="ord_2",
            event_type="OrderConfirmed",
            event_id="evt_2",
            occurred_at=datetime(2026, 1, 2, tzinfo=UTC),
            status=DeliveryStatus.DELIVERED,
            attempts=1,
            last_response="200 OK",
            payload={},
        )
    )
    after = _SCHEMA.execute_sync(
        '{ webhookEndpoints(tenantId: "tnt_demo") { failing queued lastResponse } }',
        context_value=ctx,
    )
    assert not after.errors, after.errors
    [state] = after.data["webhookEndpoints"]
    assert state == {"failing": False, "queued": 0, "lastResponse": "200 OK"}


def test_register_reseller_webhook_threads_event_types_through() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    result = _SCHEMA.execute_sync(
        """
        mutation {
            registerResellerWebhook(
                tenantId: "tnt_demo", name: "Orders", url: "https://reseller.example.com/hook",
                eventTypes: ["OrderConfirmed", "OrderRejected"]
            ) { endpoint { eventTypes } }
        }
        """,
        context_value=ctx,
    )
    assert not result.errors, result.errors
    assert sorted(result.data["registerResellerWebhook"]["endpoint"]["eventTypes"]) == [
        "OrderConfirmed",
        "OrderRejected",
    ]

    # Omitted entirely (not just null) still means "every dispatchable event" — the
    # mutation's default must not become an accidental empty subscription.
    no_filter = _SCHEMA.execute_sync(
        """
        mutation {
            registerResellerWebhook(
                tenantId: "tnt_demo", name: "All events", url: "https://reseller.example.com/all"
            ) {
                endpoint { eventTypes }
            }
        }
        """,
        context_value=ctx,
    )
    assert not no_filter.errors, no_filter.errors
    assert no_filter.data["registerResellerWebhook"]["endpoint"]["eventTypes"] is None
