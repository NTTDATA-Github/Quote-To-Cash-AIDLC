"""GraphQL request context: the wired container + the authenticated tenant/roles.

`tenant_id`/`roles` come from the validated JWT (Keycloak or Entra, ADR-0023) in
production (see api/app.py).
Resolvers read the container from here; they never import infrastructure directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from strawberry.fastapi import BaseContext

if TYPE_CHECKING:
    from src.composition import Container

# The three back-office roles (Keycloak realm roles). ADMIN is a superset of the other
# two - require_role always lets it through, so call sites only need to name the role(s)
# that specifically need access, never ADMIN alongside them.
ADMIN = "ADMIN"
INTEGRATION = "INTEGRATION"
ORDER_OPS = "ORDER_OPS"
BACK_OFFICE_ROLES = (ADMIN, INTEGRATION, ORDER_OPS)


@dataclass
class GraphQLContext(BaseContext):
    container: Container
    tenant_id: str
    roles: tuple[str, ...]
    username: str

    def require_role(self, *roles: str) -> None:
        if ADMIN in self.roles:
            return
        if not any(r in self.roles for r in roles):
            wanted = " or ".join(roles)
            raise PermissionError(f"role '{wanted}' required")
