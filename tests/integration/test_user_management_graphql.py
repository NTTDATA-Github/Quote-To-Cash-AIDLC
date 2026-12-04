"""User Settings GraphQL wiring (memory profile): ADMIN-only gate, and the graceful
"unavailable" path when Keycloak's admin-api client secret isn't configured.
"""

from __future__ import annotations

from dataclasses import replace

from src.api.graphql.context import GraphQLContext
from src.api.graphql.operator.schema import build_operator_schema
from src.composition import build_container
from src.shared.config import get_settings

_SCHEMA = build_operator_schema()


def _context(roles: tuple[str, ...]) -> GraphQLContext:
    settings = replace(
        get_settings(), profile="memory", erp_adapter_mode="stub", worker_roles=frozenset()
    )
    container = build_container(settings)
    return GraphQLContext(
        container=container, tenant_id="tnt_demo", roles=roles, username="test-admin"
    )


def test_users_query_requires_admin_role() -> None:
    result = _SCHEMA.execute_sync(
        "{ users { username } }", context_value=_context(roles=("ORDER_OPS",))
    )
    assert result.errors
    assert "ADMIN" in result.errors[0].message


def test_users_query_is_unavailable_without_keycloak_admin_configured() -> None:
    # The memory-profile fixture has no KEYCLOAK_ADMIN_CLIENT_SECRET set, so container.user_admin
    # is None - the resolver must say so clearly, not crash.
    result = _SCHEMA.execute_sync(
        "{ users { username } }", context_value=_context(roles=("ADMIN",))
    )
    assert result.errors
    assert "isn't available" in result.errors[0].message
