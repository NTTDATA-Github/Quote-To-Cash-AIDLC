"""BE-18: Connect wizard dry run + Request Tester, wired to the real config engine (not
`poc/`). Lives under tests/ for the same reason as test_resellers_graphql.py: imports the
api host layer, which the import-linter layered contract forbids module code from doing.
"""

from __future__ import annotations

import json
from dataclasses import replace

from src.api.graphql.context import GraphQLContext
from src.api.graphql.operator.schema import SAMPLE_ORDER_ID, build_operator_schema
from src.composition import build_container
from src.modules.sales.ordering.projections.read_models import OrderLineView, Parties
from src.shared.config import Settings, get_settings
from src.shared.money import Money

_SCHEMA = build_operator_schema()


def _settings() -> Settings:
    return replace(
        get_settings(),
        profile="memory",
        erp_adapter_mode="real",
        worker_roles=frozenset(),
        mapping_llm_provider=None,
    )


def _context(container, username: str = "alice") -> GraphQLContext:
    return GraphQLContext(
        container=container, tenant_id="tnt_demo", roles=("INTEGRATION", "ADMIN"), username=username
    )


def _register_netsuite(ctx, environment: str = "production") -> str:
    result = _SCHEMA.execute_sync(
        """
        mutation($t:String!,$l:String!,$b:String!,$c:JSON!,$a:AuthConfigInput!,$e:String!){
          registerErpInstance(
            erpType:$t, label:$l, baseUrl:$b, credentials:$c, auth:$a, environment:$e
          ){ erpInstanceId }
        }
        """,
        variable_values={
            "t": "NETSUITE",
            "l": "NetSuite",
            "b": "https://my300456.netsuite.example.com",
            "c": {},
            "a": {"authType": "NONE", "params": {}, "secret": "test-secret-token"},
            "e": environment,
        },
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    return result.data["registerErpInstance"]["erpInstanceId"]


def _register_odoo(ctx, environment: str = "production") -> str:
    result = _SCHEMA.execute_sync(
        """
        mutation($t:String!,$l:String!,$b:String!,$c:JSON!,$a:AuthConfigInput!,$e:String!){
          registerErpInstance(
            erpType:$t, label:$l, baseUrl:$b, credentials:$c, auth:$a, environment:$e
          ){ erpInstanceId }
        }
        """,
        variable_values={
            "t": "ODOO",
            "l": "Odoo",
            "b": "http://odoo.example.invalid",
            "c": {"database": "odoo", "username": "admin"},
            "a": {"authType": "NONE", "params": {}, "secret": "admin"},
            "e": environment,
        },
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    return result.data["registerErpInstance"]["erpInstanceId"]


def _seed_order(
    container,
    erp_instance_id: str,
    order_id: str = "ord_demo_1",
    *,
    erp_order_id: str | None = None,
) -> None:
    container.projections.create(
        order_id=order_id,
        tenant_id="tnt_demo",
        client_reference="PO-DEMO-1",
        lines=[
            OrderLineView(
                line_id="1",
                product_key="TG11",
                quantity=2,
                unit_of_measure="EACH",
                unit_price=Money("100.00", "USD"),
            )
        ],
        parties=Parties(ship_to="123 Sample Street"),
    )
    container.projections.set_owning_erp_instance(order_id, erp_instance_id)
    if erp_order_id is not None:
        container.projections.set_erp_order_id(order_id, erp_order_id)


def test_dry_run_connection_draft_shows_real_fields_and_live_lookup_placeholders() -> None:
    container = build_container(_settings())
    ctx = _context(container)

    result = _SCHEMA.execute_sync(
        """
        mutation($t:String!,$a:String!){
          dryRunConnectionDraft(erpType:$t, address:$a){
            checks{ outcome } receives{ label value } request
          }
        }
        """,
        variable_values={"t": "NETSUITE", "a": "https://my300456.netsuite.example.com"},
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    data = result.data["dryRunConnectionDraft"]
    assert all(c["outcome"] == "passed" for c in data["checks"])
    receives = {r["label"]: r["value"] for r in data["receives"]}
    # A field the order actually has resolves to a real value, never dropped silently...
    assert receives["item.items[0].quantity"] == "2.0"
    assert receives["item.items[0].rate"] == "100.0"
    # ...while a field only a live ERP query can resolve is shown as an explicit
    # placeholder, not attempted for real (no connection exists yet for this draft).
    assert receives["item.items[0].item.id"] == "\u2039looked up live in the ERP: item_id\u203a"
    assert (
        data["request"]
        == "POST https://my300456.netsuite.example.com/services/rest/record/v1/salesOrder"
    )


def test_dry_run_connection_draft_works_for_a_json_rpc_erp_type() -> None:
    """`dry_run_submit` calls `preview_step` directly, so Odoo's JSON-RPC branch (the real
    envelope, Content-Type header, model/action fields — all rewritten this round) must
    work for the Connect wizard's dry run too, not just the Request Tester."""
    container = build_container(_settings())
    ctx = _context(container)

    result = _SCHEMA.execute_sync(
        """
        mutation($t:String!,$a:String!){
          dryRunConnectionDraft(erpType:$t, address:$a){
            checks{ outcome } receives{ label value } request
          }
        }
        """,
        variable_values={"t": "ODOO", "a": "http://odoo.example.invalid"},
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    data = result.data["dryRunConnectionDraft"]
    assert all(c["outcome"] == "passed" for c in data["checks"])
    assert data["request"] == "POST http://odoo.example.invalid/jsonrpc"
    receives = {r["label"]: r["value"] for r in data["receives"]}
    assert receives["model"] == "sale.order"
    assert receives["action"] == "create"


def test_dry_run_connection_draft_reports_unsupported_erp_type() -> None:
    container = build_container(_settings())
    ctx = _context(container)

    result = _SCHEMA.execute_sync(
        "mutation($t:String!,$a:String!){"
        " dryRunConnectionDraft(erpType:$t, address:$a){ checks{ outcome } } }",
        variable_values={"t": "NO-SUCH-ERP", "a": "https://erp.example.invalid"},
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    assert result.data["dryRunConnectionDraft"]["checks"] == [{"outcome": "failed"}]


def test_tester_setup_and_prepare_request_tag_every_field_by_origin() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    erp_instance_id = _register_netsuite(ctx)
    _seed_order(container, erp_instance_id)

    setup = _SCHEMA.execute_sync(
        """
        query($t:String!){
          testerSetup(erpType:$t){
            connections{ id } orders{ id } operations{ id method writes }
          }
        }
        """,
        variable_values={"t": "NETSUITE"},
        context_value=ctx,
    )
    assert setup.errors is None, setup.errors
    setup_data = setup.data["testerSetup"]
    assert setup_data["connections"] == [{"id": erp_instance_id}]
    assert setup_data["orders"] == [{"id": "ord_demo_1"}]
    operations = {op["id"]: op for op in setup_data["operations"]}
    assert {"submit", "find_existing", "fetch_status", "cancel"} <= operations.keys()
    assert operations["submit"]["writes"] is True
    # NetSuite's `fetch_shipments` opens with a real HTTP POST (SuiteQL search) but is a
    # read, not a write — `writes` must come from the fixed submit/cancel set, not a
    # method guess.
    assert operations["fetch_shipments"]["method"] == "POST"
    assert operations["fetch_shipments"]["writes"] is False

    prepared = _SCHEMA.execute_sync(
        """
        query($c:String!,$o:String!,$op:String!){
          prepareTesterRequest(connectionId:$c, orderId:$o, operationId:$op){
            url{ text origin } parts{ name value comesFrom } headers{ name comesFrom } body
          }
        }
        """,
        variable_values={"c": erp_instance_id, "o": "ord_demo_1", "op": "submit"},
        context_value=ctx,
    )
    assert prepared.errors is None, prepared.errors
    prepared_data = prepared.data["prepareTesterRequest"]
    origins = {seg["origin"] for seg in prepared_data["url"]}
    assert origins == {"connection", "setup"}
    parts = {p["name"]: p["value"] for p in prepared_data["parts"]}
    # No binding seeded in this test — the required customer id is shown as missing
    # rather than silently dropped.
    assert parts["entity.id"] == "\u2039missing: entity.id\u203a"
    # The real nested body `preview_build` produces, not a flat `{"item.items[0].qty": ...}`
    # map built straight from the per-field table — a real server needs the real shape.
    body = json.loads(prepared_data["body"])
    assert isinstance(body["item"]["items"], list)


def test_run_tester_request_preview_mode_sends_nothing() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    erp_instance_id = _register_netsuite(ctx)
    _seed_order(container, erp_instance_id)

    result = _SCHEMA.execute_sync(
        """
        mutation($c:String!,$o:String!,$op:String!,$m:String!){
          runTesterRequest(connectionId:$c, orderId:$o, operationId:$op, mode:$m){
            mode httpStatus savedAt
          }
        }
        """,
        variable_values={"c": erp_instance_id, "o": "ord_demo_1", "op": "submit", "m": "preview"},
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    data = result.data["runTesterRequest"]
    assert data == {"mode": "preview", "httpStatus": None, "savedAt": None}


def test_run_tester_request_refuses_a_live_submit_on_a_production_connection() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    erp_instance_id = _register_netsuite(ctx, environment="production")
    _seed_order(container, erp_instance_id)

    result = _SCHEMA.execute_sync(
        """
        mutation($c:String!,$o:String!,$op:String!,$m:String!){
          runTesterRequest(connectionId:$c, orderId:$o, operationId:$op, mode:$m){ mode }
        }
        """,
        variable_values={"c": erp_instance_id, "o": "ord_demo_1", "op": "submit", "m": "live"},
        context_value=ctx,
    )
    assert result.errors is not None
    assert "sandbox" in str(result.errors[0])


def test_run_tester_request_allows_a_live_read_on_a_production_connection() -> None:
    """Only `submit`/`cancel` (`WRITE_OPERATIONS`) ever trip the sandbox-only guard — a
    read must get through regardless of environment. (The guard itself is keyed on the
    operation id, not a step's HTTP method; the "tag every field by origin" test above
    separately proves `fetch_shipments` — a real NetSuite POST that is nonetheless a read
    — reports `writes: False` from `testerSetup`.)"""
    container = build_container(_settings())
    ctx = _context(container)
    erp_instance_id = _register_netsuite(ctx, environment="production")
    _seed_order(container, erp_instance_id)

    result = _SCHEMA.execute_sync(
        """
        mutation($c:String!,$o:String!,$op:String!,$m:String!){
          runTesterRequest(connectionId:$c, orderId:$o, operationId:$op, mode:$m){ mode error }
        }
        """,
        variable_values={
            "c": erp_instance_id,
            "o": "ord_demo_1",
            "op": "find_existing",
            "m": "live",
        },
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    # No real NetSuite account behind this test secret — it fails at auth, not at the
    # sandbox guard, proving the read was actually attempted for real.
    assert result.data["runTesterRequest"]["error"] is not None


def test_run_tester_request_allows_a_live_submit_on_a_sandbox_connection() -> None:
    """The mirror of the production-refusal test: a sandbox connection must get past the
    guard (and on to a real, if failing, network attempt) for `submit` too."""
    container = build_container(_settings())
    ctx = _context(container)
    erp_instance_id = _register_netsuite(ctx, environment="sandbox")
    _seed_order(container, erp_instance_id)

    result = _SCHEMA.execute_sync(
        """
        mutation($c:String!,$o:String!,$op:String!,$m:String!){
          runTesterRequest(connectionId:$c, orderId:$o, operationId:$op, mode:$m){ mode error }
        }
        """,
        variable_values={"c": erp_instance_id, "o": "ord_demo_1", "op": "submit", "m": "live"},
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    assert result.data["runTesterRequest"]["error"] is not None


def test_connection_with_no_real_orders_falls_back_to_a_sample_order() -> None:
    """A brand new connection (the common case right after the Connect wizard) has no
    real order bound to it yet — the Tester must still be usable for it (AC2: "any
    connection"), via the same fixed sample order the dry run uses."""
    container = build_container(_settings())
    ctx = _context(container)
    erp_instance_id = _register_netsuite(ctx)
    # No `_seed_order` call — this connection has zero real orders.

    setup = _SCHEMA.execute_sync(
        "query($t:String!){ testerSetup(erpType:$t){ orders{ id } } }",
        variable_values={"t": "NETSUITE"},
        context_value=ctx,
    )
    assert setup.errors is None, setup.errors
    assert setup.data["testerSetup"]["orders"] == [{"id": "sample"}]

    prepared = _SCHEMA.execute_sync(
        """
        query($c:String!,$o:String!,$op:String!){
          prepareTesterRequest(connectionId:$c, orderId:$o, operationId:$op){ body }
        }
        """,
        variable_values={"c": erp_instance_id, "o": "sample", "op": "submit"},
        context_value=ctx,
    )
    assert prepared.errors is None, prepared.errors
    assert prepared.data["prepareTesterRequest"]["body"] is not None


def test_prepare_tester_request_shows_real_sign_in_for_a_json_rpc_connection() -> None:
    """Odoo's JSON-RPC calls always authenticate (the secret travels as a call argument,
    not an HTTP header) — `sign_in` must say so, not derive it from `headers`, which a
    JSON-RPC step never populates."""
    container = build_container(_settings())
    ctx = _context(container)
    erp_instance_id = _register_odoo(ctx)
    _seed_order(container, erp_instance_id)

    prepared = _SCHEMA.execute_sync(
        """
        query($c:String!,$o:String!,$op:String!){
          prepareTesterRequest(connectionId:$c, orderId:$o, operationId:$op){
            signIn
            headers{ name }
            url{ text }
            body
          }
        }
        """,
        variable_values={"c": erp_instance_id, "o": "ord_demo_1", "op": "find_existing"},
        context_value=ctx,
    )
    assert prepared.errors is None, prepared.errors
    data = prepared.data["prepareTesterRequest"]
    # JSON-RPC's one real header — `OdooJsonRpcSender._jsonrpc` always sets this — not an
    # empty list: a JSON-RPC step has no *literal per-field* HTTP headers, but it does send
    # one, fixed, every time.
    assert [h["name"] for h in data["headers"]] == ["Content-Type"]
    assert "Signs in" in data["signIn"]
    # Odoo's address was blank before this fix: every JSON-RPC call is a real
    # `POST {base}/jsonrpc`, even though the model/action travel in the body.
    address = "".join(seg["text"] for seg in data["url"])
    assert address == "http://odoo.example.invalid/jsonrpc"
    # The real wire envelope (`OdooJsonRpcSender._jsonrpc`/`.call`), not a flat
    # `{path: value}` map and not a bare `{model, method, args}` — "Copy as cURL" must
    # send something Odoo actually accepts.
    body = json.loads(data["body"])
    assert body["method"] == "call"
    params = body["params"]
    assert params["service"] == "object"
    assert params["method"] == "execute_kw"
    # [database, uid, secret, model, action, *real args] — uid/secret are only known at
    # a real sign-in, never baked into a preview, so they're shown as placeholders, not a
    # fabricated or (worse) a real value.
    assert params["args"][3] == "sale.order"
    assert params["args"][4] == "search_read"
    assert params["args"][2] != ""  # a secret placeholder, not literally empty or missing


def test_run_tester_request_reports_a_missing_field_as_a_failed_result_not_a_crash() -> None:
    """`fetch_order` needs `erp_order_id`, which the sample order doesn't have — the real,
    strict engine raises `MappingError` for this (unlike the lenient preview), and the
    mutation must turn that into a failed `RunResultType`, the same as a transport error,
    not let it escape as an unhandled GraphQL error."""
    container = build_container(_settings())
    ctx = _context(container)
    erp_instance_id = _register_netsuite(ctx, environment="sandbox")

    result = _SCHEMA.execute_sync(
        """
        mutation($c:String!,$o:String!,$op:String!,$m:String!){
          runTesterRequest(connectionId:$c, orderId:$o, operationId:$op, mode:$m){ mode error }
        }
        """,
        variable_values={
            "c": erp_instance_id,
            "o": SAMPLE_ORDER_ID,
            "op": "fetch_order",
            "m": "live",
        },
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    assert "erp_order_id" in result.data["runTesterRequest"]["error"]


def test_a_real_order_with_an_erp_order_id_can_build_and_send_a_single_step_read() -> None:
    """`fetch_status` needs only `erp_order_id` (no `each`-on-a-previous-step dependency,
    unlike `fetch_order`/`fetch_partner_orders`/`fetch_shipments`/`fetch_invoices`) — once a
    real order carries one (set by `OrderSentToErp`, surfaced by `OrderReaderAdapter.
    read_payload` for BE-18), the live run must get past mapping and reach the network,
    not fail with "has no value" the way `test_run_tester_request_reports_a_missing_field_
    as_a_failed_result_not_a_crash` shows for the sample order."""
    container = build_container(_settings())
    ctx = _context(container)
    erp_instance_id = _register_netsuite(ctx, environment="sandbox")
    _seed_order(container, erp_instance_id, erp_order_id="ERP-ORDER-1")

    result = _SCHEMA.execute_sync(
        """
        mutation($c:String!,$o:String!,$op:String!,$m:String!){
          runTesterRequest(connectionId:$c, orderId:$o, operationId:$op, mode:$m){ mode error }
        }
        """,
        variable_values={
            "c": erp_instance_id,
            "o": "ord_demo_1",
            "op": "fetch_status",
            "m": "live",
        },
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    error = result.data["runTesterRequest"]["error"]
    assert error is not None  # the registered host doesn't resolve — a transport failure
    assert "has no value" not in error


def test_a_live_cancel_with_no_erp_order_id_is_refused_before_it_is_sent() -> None:
    """An empty `erp_order_id` is a present value, not a missing one — the strict engine's
    `MappingError` wouldn't catch it, and it would otherwise render straight into NetSuite's
    `DELETE .../salesOrder/{erp_order_id}` and go out with a blank id. `ConfigEngineAdapter.
    cancel` must refuse this itself, before any network call, for every caller — not just
    the Tester's own sandbox guard, which only gates *which* connections cancel can run
    against, not *whether this particular id* is safe to send."""
    container = build_container(_settings())
    ctx = _context(container)
    erp_instance_id = _register_netsuite(ctx, environment="sandbox")

    result = _SCHEMA.execute_sync(
        """
        mutation($c:String!,$o:String!,$op:String!,$m:String!){
          runTesterRequest(connectionId:$c, orderId:$o, operationId:$op, mode:$m){ mode error }
        }
        """,
        variable_values={"c": erp_instance_id, "o": SAMPLE_ORDER_ID, "op": "cancel", "m": "live"},
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    assert result.data["runTesterRequest"]["error"] == "cancel: no erp_order_id to cancel"
