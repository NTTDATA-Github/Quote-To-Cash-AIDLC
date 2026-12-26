"""BE-05 (wizard draft persistence) + BE-25 (the wizard's "Go live" creates a real, queryable
`ErpInstance` from that draft). Lives under tests/ for the same reason as
test_be18_dry_run_tester_graphql.py: imports the api host layer, which the import-linter
layered contract forbids module code from doing.
"""

from __future__ import annotations

from dataclasses import replace

from src.api.graphql.context import GraphQLContext
from src.api.graphql.operator.schema import build_operator_schema
from src.composition import build_container
from src.shared.config import Settings, get_settings
from src.shared.erp_probe import StubErpProbe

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


_NAME_ADDRESS_PATCH = {
    "name": "Northstar",
    "address": "https://odoo.example.invalid",
    "environment": "production",
}


def _create_draft(ctx, type_id: str = "odoo") -> str:
    result = _SCHEMA.execute_sync(
        """mutation($t:String!){ createConnectionDraft(typeId:$t){ draftId reachedStep } }""",
        variable_values={"t": type_id},
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    assert result.data["createConnectionDraft"]["reachedStep"] == 2
    return result.data["createConnectionDraft"]["draftId"]


def test_a_draft_survives_as_a_real_row_not_the_frontend_s_own_memory() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    draft_id = _create_draft(ctx)

    save = _SCHEMA.execute_sync(
        """
        mutation($id:String!,$p:ConnectionDraftPatchInput!,$s:Int!){
          saveConnectionDraft(draftId:$id, patch:$p, reachedStep:$s){
            name address environment reachedStep
          }
        }
        """,
        variable_values={
            "id": draft_id,
            "p": _NAME_ADDRESS_PATCH,
            "s": 2,
        },
        context_value=ctx,
    )
    assert save.errors is None, save.errors
    assert save.data["saveConnectionDraft"] == {
        "name": "Northstar",
        "address": "https://odoo.example.invalid",
        "environment": "production",
        "reachedStep": 2,
    }

    # A second, independent read (a reload, or a second browser) sees exactly the same
    # state — this is the whole point of BE-05: no frontend process holds it.
    reread = _SCHEMA.execute_sync(
        """query($id:String!){ connectionDraft(draftId:$id){ name address environment } }""",
        variable_values={"id": draft_id},
        context_value=ctx,
    )
    assert reread.errors is None, reread.errors
    assert reread.data["connectionDraft"]["name"] == "Northstar"


def test_connection_draft_query_returns_null_for_a_draft_that_was_never_created() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    result = _SCHEMA.execute_sync(
        """query($id:String!){ connectionDraft(draftId:$id){ draftId } }""",
        variable_values={"id": "draft_doesnotexist"},
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    assert result.data["connectionDraft"] is None


def test_go_live_is_refused_without_a_tested_sign_in() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    draft_id = _create_draft(ctx)
    _SCHEMA.execute_sync(
        """mutation($id:String!,$p:ConnectionDraftPatchInput!,$s:Int!){
          saveConnectionDraft(draftId:$id, patch:$p, reachedStep:$s){ draftId }
        }""",
        variable_values={
            "id": draft_id,
            "p": _NAME_ADDRESS_PATCH,
            "s": 2,
        },
        context_value=ctx,
    )

    result = _SCHEMA.execute_sync(
        """mutation($id:String!){ createConnectionFromDraft(draftId:$id){ erpInstanceId } }""",
        variable_values={"id": draft_id},
        context_value=ctx,
    )
    assert result.errors is not None
    assert "Save and test sign-in" in str(result.errors[0])


def test_go_live_persists_a_real_erp_instance_and_it_survives_a_reload() -> None:
    container = build_container(_settings())
    # This test is about BE-25's persistence, not the sign-in network check — swap in the
    # stub probe so it doesn't depend on a real Odoo at `_NAME_ADDRESS_PATCH`'s fake address.
    container.erp_probe = StubErpProbe()
    container.native_erp_probe = None
    ctx = _context(container)
    draft_id = _create_draft(ctx)
    _SCHEMA.execute_sync(
        """mutation($id:String!,$p:ConnectionDraftPatchInput!,$s:Int!){
          saveConnectionDraft(draftId:$id, patch:$p, reachedStep:$s){ draftId }
        }""",
        variable_values={
            "id": draft_id,
            "p": _NAME_ADDRESS_PATCH,
            "s": 2,
        },
        context_value=ctx,
    )
    test_sign_in = _SCHEMA.execute_sync(
        """
        mutation($id:String!,$a:String!,$s:String!){
          testConnectionDraftSignIn(
            draftId:$id, method:"password", loginUrl:"", appId:$a, secret:$s
          ){ secretInfo{ last4 savedBy } }
        }
        """,
        variable_values={"id": draft_id, "a": "integration", "s": "a-real-secret"},
        context_value=ctx,
    )
    assert test_sign_in.errors is None, test_sign_in.errors
    assert test_sign_in.data["testConnectionDraftSignIn"]["secretInfo"]["savedBy"] == "alice"

    go_live = _SCHEMA.execute_sync(
        """mutation($id:String!){
          createConnectionFromDraft(draftId:$id){
            erpInstanceId erpType label baseUrl status environment secretInfo{ last4 }
          }
        }""",
        variable_values={"id": draft_id},
        context_value=ctx,
    )
    assert go_live.errors is None, go_live.errors
    created = go_live.data["createConnectionFromDraft"]
    assert created["erpInstanceId"].startswith("inst_")
    assert created["erpType"] == "ODOO"
    assert created["label"] == "Northstar"
    assert created["status"] == "ACTIVE"
    assert created["secretInfo"]["last4"] == "cret"

    # The draft is gone — "go live" is terminal, same as the frontend's own old
    # `store.drafts.delete(draftId)` used to do, just for real now.
    after = _SCHEMA.execute_sync(
        """query($id:String!){ connectionDraft(draftId:$id){ draftId } }""",
        variable_values={"id": draft_id},
        context_value=ctx,
    )
    assert after.data["connectionDraft"] is None

    # Still there after a "reload" — a brand-new query against the same container, no
    # draft involved at all, same as the real frontend's `erpInstances` list/detail query.
    listed = _SCHEMA.execute_sync(
        """query{ erpInstances{ erpInstanceId label status } }""",
        context_value=_context(container),
    )
    assert listed.errors is None, listed.errors
    ids = {c["erpInstanceId"]: c for c in listed.data["erpInstances"]}
    assert ids[created["erpInstanceId"]]["label"] == "Northstar"
    assert ids[created["erpInstanceId"]]["status"] == "ACTIVE"
