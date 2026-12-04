import { Navigate, createBrowserRouter, useParams } from "react-router-dom";

import { ADMIN_NAV, canSee, AppShell } from "./App";
import { useAuth } from "./auth/AuthContext";
import { Button } from "./components/Button";
import { LoginPage } from "./features/auth/LoginPage";
import { OverviewPage } from "./features/admin/OverviewPage";
import { NotificationsPage } from "./features/admin/NotificationsPage";
import { ConnectionsPage } from "./features/admin/ConnectionsPage";
import { TenantsPage } from "./features/admin/TenantsPage";
import { SubsidiariesPage } from "./features/admin/SubsidiariesPage";
import { OrdersPage as OperatorOrdersPage } from "./features/admin/OrdersPage";
import { OrderDetailPage as OperatorOrderDetailPage } from "./features/admin/OrderDetailPage";
import { ConflictResolutionPage } from "./features/admin/ConflictResolutionPage";
import { DeadLettersPage } from "./features/admin/DeadLettersPage";
import { UserSettingsPage } from "./features/admin/UserSettingsPage";
import { OrderEventsPage } from "./features/events/OrderEventsPage";
import { RouteErrorScreen } from "./components/RouteErrorScreen";

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useAuth();
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

// path -> the nav item that owns it, for every path the sidebar lists. A path missing
// from here (e.g. admin/orders, reached only from the Dashboard, not its own nav item)
// is open to every signed-in back-office role, same as a nav item with no `roles` set.
const NAV_ITEM_BY_PATH = new Map(
  ADMIN_NAV.flatMap((group) => group.items).map((item) => [item.to.replace(/^\//, ""), item]),
);

/** Guards a route the same way the sidebar hides its link - so visiting the URL directly
 * can't land on a page the signed-in role was never meant to reach. Without this, only the
 * nav hid the link; the page itself still rendered in full and failed later, confusingly,
 * on the first click (see the User Settings "No accounts yet" case this replaced). */
function RequireRole({ path, children }: { path: string; children: React.ReactNode }) {
  const { roles } = useAuth();
  const item = NAV_ITEM_BY_PATH.get(path);
  if (item && !canSee(roles, item)) {
    return (
      <main className="empty-card" role="alert" style={{ margin: "var(--space-8) auto", maxWidth: 480 }}>
        <h1 style={{ margin: 0, fontSize: "1.5rem" }}>You don't have access to this page</h1>
        <p>Your account doesn't hold a role this page is restricted to.</p>
        <Button variant="primary" onClick={() => window.location.assign(firstVisiblePath(roles))}>
          Go to a page you can use
        </Button>
      </main>
    );
  }
  return <>{children}</>;
}

/** The first nav item (in sidebar order) the given roles can actually see - Dashboard has
 * no role restriction, so this always resolves to something. */
function firstVisiblePath(roles: string[]): string {
  const item = ADMIN_NAV.flatMap((group) => group.items).find((i) => canSee(roles, i));
  return item?.to ?? "/admin/overview";
}

function HomeRedirect() {
  const { roles } = useAuth();
  return <Navigate to={firstVisiblePath(roles)} replace />;
}

function OrderRedirect() {
  const { orderId } = useParams();
  return <Navigate to={`/admin/orders/${orderId}`} replace />;
}

function OrderEventsRedirect() {
  const { orderId } = useParams();
  return <Navigate to={`/admin/orders/${orderId}/events`} replace />;
}

export const router = createBrowserRouter([
  { path: "/login", element: <LoginPage />, errorElement: <RouteErrorScreen /> },
  {
    path: "/",
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    errorElement: <RouteErrorScreen />,
    children: [
      { index: true, element: <HomeRedirect /> },
      { path: "admin/overview", element: <OverviewPage /> },
      { path: "notifications", element: <Navigate to="/admin/notifications" replace /> },
      { path: "orders/:orderId", element: <OrderRedirect /> },
      { path: "orders/:orderId/events", element: <OrderEventsRedirect /> },
      {
        path: "admin/notifications",
        element: (
          <RequireRole path="admin/notifications">
            <NotificationsPage />
          </RequireRole>
        ),
      },
      { path: "admin/orders", element: <OperatorOrdersPage /> },
      { path: "admin/orders/:orderId", element: <OperatorOrderDetailPage /> },
      { path: "admin/orders/:orderId/events", element: <OrderEventsPage /> },
      {
        path: "admin/subsidiaries",
        element: (
          <RequireRole path="admin/subsidiaries">
            <SubsidiariesPage />
          </RequireRole>
        ),
      },
      {
        path: "admin/connections",
        element: (
          <RequireRole path="admin/connections">
            <ConnectionsPage />
          </RequireRole>
        ),
      },
      {
        path: "admin/tenants",
        element: (
          <RequireRole path="admin/tenants">
            <TenantsPage />
          </RequireRole>
        ),
      },
      {
        path: "admin/conflict-resolution",
        element: (
          <RequireRole path="admin/conflict-resolution">
            <ConflictResolutionPage />
          </RequireRole>
        ),
      },
      {
        path: "admin/dead-letters",
        element: (
          <RequireRole path="admin/dead-letters">
            <DeadLettersPage />
          </RequireRole>
        ),
      },
      {
        path: "admin/users",
        element: (
          <RequireRole path="admin/users">
            <UserSettingsPage />
          </RequireRole>
        ),
      },
    ],
  },
]);
