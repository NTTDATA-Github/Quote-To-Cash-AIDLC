import type { QueryClient } from "@tanstack/react-query";
import {
  createRootRouteWithContext,
  createRoute,
  createRouter,
  Outlet,
  redirect,
  type RouterHistory,
} from "@tanstack/react-router";
import { AppShell } from "./app/AppShell";
import { RequireRole } from "./auth/RequireRole";
import { NotBuilt, RouteError } from "./components";
import { queries } from "./data/queries";
import { AssistantPage } from "./features/assistant/AssistantPage";
import { validateAssistantSearch } from "./features/assistant/search";
import { LoginPage } from "./features/auth/LoginPage";
import { ConflictsPage } from "./features/conflicts/ConflictsPage";
import { validateConflictsSearch } from "./features/conflicts/search";
import { OrderDetailPage, OrdersPage } from "./features/orders/OrdersPage";
import { validateOrdersSearch } from "./features/orders/search";
import { ConnectionDetailPage, ConnectionsIndexPage } from "./features/setup/connections/ConnectionsPage";
import { ConnectWizardPage } from "./features/setup/connections/wizard/ConnectWizardPage";
import { validateConnectWizardSearch } from "./features/setup/connections/wizard/search";
import { ErpTypeDraftPage } from "./features/setup/erp-types/draft/ErpTypeDraftPage";
import { ErpTypeLayout } from "./features/setup/erp-types/ErpTypeLayout";
import { ErpTypeOverviewPage } from "./features/setup/erp-types/ErpTypeOverviewPage";
import { ErpTypesPage } from "./features/setup/erp-types/ErpTypesPage";
import { ErrorsPage } from "./features/setup/erp-types/errors/ErrorsPage";
import { TypeJsonPage } from "./features/setup/erp-types/json/TypeJsonPage";
import { FieldMappingPage } from "./features/setup/erp-types/mapping/FieldMappingPage";
import { StatusRulesPage } from "./features/setup/erp-types/status-rules/StatusRulesPage";
import { RequestTesterPage } from "./features/setup/erp-types/tester/RequestTesterPage";
import {
  RegisterResellerPage,
  ResellerDetailPage,
  ResellersIndexPage,
} from "./features/setup/resellers/ResellersPage";
import {
  AddSubsidiaryPage,
  SubsidiariesIndexPage,
  SubsidiaryDetailPage,
} from "./features/setup/subsidiaries/SubsidiariesPage";

export interface RouterContext {
  queryClient: QueryClient;
}

function PageNotFound() {
  return <NotBuilt title="Page not found" design="README.md" />;
}

// AppShell is this route's component, so it wraps every child below, /login included -
// AppShell itself skips the chrome and the auth redirect while on /login (see AppShell.tsx).
const rootRoute = createRootRouteWithContext<RouterContext>()({
  component: AppShell,
  errorComponent: RouteError,
  notFoundComponent: PageNotFound,
});

const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "login",
  component: LoginPage,
});

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  beforeLoad: () => {
    throw redirect({ to: "/conflicts" });
  },
});

// ---------- Work ----------

const conflictsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "conflicts",
  component: () => (
    <RequireRole roles={["ORDER_OPS"]}>
      <ConflictsPage />
    </RequireRole>
  ),
  validateSearch: validateConflictsSearch,
});

const ordersRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "orders",
  component: () => (
    <RequireRole roles={["ORDER_OPS"]}>
      <Outlet />
    </RequireRole>
  ),
});

const ordersIndexRoute = createRoute({
  getParentRoute: () => ordersRoute,
  path: "/",
  component: OrdersPage,
  validateSearch: validateOrdersSearch,
});

const orderRoute = createRoute({
  getParentRoute: () => ordersRoute,
  path: "$orderId",
  component: OrderDetailPage,
  validateSearch: validateOrdersSearch,
});

const assistantRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "assistant",
  component: AssistantPage,
  validateSearch: validateAssistantSearch,
});

// ---------- Setup ----------
// Every setup page manages ERP types, connections, subsidiaries or resellers - all
// INTEGRATION-only mutations on the backend - so the whole section is gated at once.

const setupRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "setup",
  component: () => (
    <RequireRole roles={["INTEGRATION"]}>
      <Outlet />
    </RequireRole>
  ),
});

const setupIndexRoute = createRoute({
  getParentRoute: () => setupRoute,
  path: "/",
  beforeLoad: () => {
    throw redirect({ to: "/setup/erp-types" });
  },
});

// Setup › ERP types

const erpTypesRoute = createRoute({ getParentRoute: () => setupRoute, path: "erp-types", component: Outlet });

const erpTypesIndexRoute = createRoute({
  getParentRoute: () => erpTypesRoute,
  path: "/",
  component: ErpTypesPage,
});

const erpTypeNewRoute = createRoute({
  getParentRoute: () => erpTypesRoute,
  path: "new",
  component: ErpTypeDraftPage,
});

export interface ErpTypeSearch {
  /** The version being viewed or edited; defaults to the open draft, else live. */
  version?: number;
}

const erpTypeRoute = createRoute({
  getParentRoute: () => erpTypesRoute,
  path: "$typeId",
  component: ErpTypeLayout,
  errorComponent: RouteError,
  validateSearch: (search: Record<string, unknown>): ErpTypeSearch => {
    const v = Number(search.version);
    return Number.isInteger(v) && v > 0 ? { version: v } : {};
  },
  loader: ({ context, params }) => context.queryClient.query(queries.erpType(params.typeId)),
});

const erpTypeTabs = [
  createRoute({ getParentRoute: () => erpTypeRoute, path: "/", component: ErpTypeOverviewPage }),
  createRoute({ getParentRoute: () => erpTypeRoute, path: "mapping", component: FieldMappingPage }),
  createRoute({ getParentRoute: () => erpTypeRoute, path: "status", component: StatusRulesPage }),
  createRoute({ getParentRoute: () => erpTypeRoute, path: "errors", component: ErrorsPage }),
  createRoute({ getParentRoute: () => erpTypeRoute, path: "tester", component: RequestTesterPage }),
  createRoute({ getParentRoute: () => erpTypeRoute, path: "json", component: TypeJsonPage }),
] as const;

// Setup › ERP connections

const connectionsRoute = createRoute({
  getParentRoute: () => setupRoute,
  path: "connections",
  component: Outlet,
});

const connectionsChildren = [
  createRoute({ getParentRoute: () => connectionsRoute, path: "/", component: ConnectionsIndexPage }),
  createRoute({
    getParentRoute: () => connectionsRoute,
    path: "new",
    component: ConnectWizardPage,
    validateSearch: validateConnectWizardSearch,
  }),
  createRoute({
    getParentRoute: () => connectionsRoute,
    path: "$connectionId",
    component: ConnectionDetailPage,
  }),
] as const;

// Setup › Subsidiaries

const subsidiariesRoute = createRoute({
  getParentRoute: () => setupRoute,
  path: "subsidiaries",
  component: Outlet,
});

const subsidiariesChildren = [
  createRoute({ getParentRoute: () => subsidiariesRoute, path: "/", component: SubsidiariesIndexPage }),
  createRoute({ getParentRoute: () => subsidiariesRoute, path: "new", component: AddSubsidiaryPage }),
  createRoute({
    getParentRoute: () => subsidiariesRoute,
    path: "$subsidiaryId",
    component: SubsidiaryDetailPage,
  }),
] as const;

// Setup › Resellers

const resellersRoute = createRoute({
  getParentRoute: () => setupRoute,
  path: "resellers",
  component: Outlet,
});

const resellersChildren = [
  createRoute({ getParentRoute: () => resellersRoute, path: "/", component: ResellersIndexPage }),
  createRoute({ getParentRoute: () => resellersRoute, path: "new", component: RegisterResellerPage }),
  createRoute({ getParentRoute: () => resellersRoute, path: "$resellerId", component: ResellerDetailPage }),
] as const;

const routeTree = rootRoute.addChildren([
  loginRoute,
  indexRoute,
  conflictsRoute,
  ordersRoute.addChildren([ordersIndexRoute, orderRoute]),
  assistantRoute,
  setupRoute.addChildren([
    setupIndexRoute,
    erpTypesRoute.addChildren([
      erpTypesIndexRoute,
      erpTypeNewRoute,
      erpTypeRoute.addChildren([...erpTypeTabs]),
    ]),
    connectionsRoute.addChildren([...connectionsChildren]),
    subsidiariesRoute.addChildren([...subsidiariesChildren]),
    resellersRoute.addChildren([...resellersChildren]),
  ]),
]);

export function buildRouter(queryClient: QueryClient, history?: RouterHistory) {
  return createRouter({
    routeTree,
    context: { queryClient },
    defaultPreload: "intent",
    defaultPreloadStaleTime: 0,
    ...(history ? { history } : {}),
  });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof buildRouter>;
  }
}
