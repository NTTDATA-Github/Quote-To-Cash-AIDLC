import type { ReactNode } from "react";
import { Panel } from "@/components";
import { type BackOfficeRole, useAuth } from "./AuthContext";

/** Guards a route the same way the backend's own `require_role` would refuse it - so
 * visiting the URL directly can't land on a page the signed-in role was never meant to
 * reach, even though the nav never links to it either. ADMIN can always see everything. */
export function RequireRole({ roles, children }: { roles: BackOfficeRole[]; children: ReactNode }) {
  const { roles: userRoles } = useAuth();
  const allowed = userRoles.includes("ADMIN") || roles.some((r) => userRoles.includes(r));
  if (!allowed) {
    return (
      <Panel title="You don't have access to this page">
        <p>Your account doesn't hold a role this page is restricted to.</p>
      </Panel>
    );
  }
  return <>{children}</>;
}
