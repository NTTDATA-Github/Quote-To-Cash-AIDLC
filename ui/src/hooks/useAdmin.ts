import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { graphqlRequest } from "../api/client";
import { safeErrorMessage } from "../lib/errorMessage";
import {
  BINDINGS_QUERY,
  ERP_INSTANCES_QUERY,
  CREATE_BINDING_MUTATION,
  CREATE_SUBSIDIARY_MUTATION,
  ERP_ROUTE_QUERY,
  SUBSIDIARIES_QUERY,
  RESELLERS_QUERY,
  RENAME_RESELLER_MUTATION,
  NOTIFICATIONS_QUERY,
  OPERATOR_ORDERS_QUERY,
  OPERATOR_ORDER_QUERY,
  PAUSE_ERP_INSTANCE_MUTATION,
  DISCOVER_ORDERS_MUTATION,
  CANCEL_ORDER_MUTATION,
  CONFLICT_EXPLANATION_QUERY,
  SEVERITY_RULES_QUERY,
  SET_SEVERITY_RULE_MUTATION,
  type SeverityRule,
  ORDER_CONFLICTS_QUERY,
  RESOLVE_CONFLICT_MUTATION,
  ASSIGN_CONFLICT_MUTATION,
  RETRY_DELIVERY_MUTATION,
  type ConflictExplanation,
  type OrderConflict,
  PAUSE_WEBHOOK_ENDPOINT_MUTATION,
  RESUME_WEBHOOK_ENDPOINT_MUTATION,
  WEBHOOK_ENDPOINTS_QUERY,
  type WebhookEndpoint,
  ERP_TYPES_QUERY,
  REGISTER_ERP_INSTANCE_MUTATION,
  REGISTER_RESELLER_WEBHOOK_MUTATION,
  REMOVE_BINDING_MUTATION,
  RESUME_ERP_INSTANCE_MUTATION,
  SET_ERP_ROUTE_MUTATION,
  TEST_ERP_ENDPOINT_MUTATION,
  UPDATE_ERP_INSTANCE_MUTATION,
  VERIFY_BINDING_MUTATION,
  type Binding,
  type ErpInstance,
  type ErpType,
  type Subsidiary,
  type Reseller,
  type NotificationDelivery,
  type OperatorOrder,
  DEAD_LETTERS_QUERY,
  DEAD_LETTER_CLUSTERS_QUERY,
  DEAD_LETTER_AI_CLUSTERS_QUERY,
  DEAD_LETTER_HISTORY_QUERY,
  INTEGRATION_HEALTH_QUERY,
  INTEGRATION_HEALTH_SOURCE_QUERY,
  INVESTIGATE_DEAD_LETTER_CLUSTER_QUERY,
  RESEND_DEAD_LETTERS_MUTATION,
  PURGE_DEAD_LETTERS_MUTATION,
  type DeadLetter,
  type DeadLetterCluster,
  type DeadLetterActionOutcome,
  type ResendPurgeRecord,
  type ClusterVerdict,
  type HealthPoint,
  type Investigation,
  QUOTES_QUERY,
  ISSUE_QUOTE_MUTATION,
  SUBMIT_ORDER_MUTATION,
  type Quote,
  USERS_QUERY,
  CREATE_USER_MUTATION,
  REMOVE_USER_MUTATION,
  SET_USER_ROLE_MUTATION,
  type AdminUser,
  type BackOfficeRole,
} from "../api/queries/admin";
import type { AuthConfigInput, ProbeSample } from "../api/queries/mapping";
import { useAuth } from "../auth/AuthContext";
import { useToast } from "../components/Toast";

// Orders move on their own timeline (worker-driven) — poll so status changes show up
// without a manual reload, which is most of what "the UI feels static" complaints were.
const LIVE_REFETCH_MS = 5000;

export function useNotifications() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["notifications"],
    queryFn: () =>
      graphqlRequest<{ notifications: NotificationDelivery[] }>("operator", NOTIFICATIONS_QUERY, {}, idToken).then(
        (d) => d.notifications,
      ),
    enabled: isAuthenticated,
    refetchInterval: LIVE_REFETCH_MS,
  });
}

export function useErpInstances() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["erpInstances"],
    queryFn: () => graphqlRequest<{ erpInstances: ErpInstance[] }>("operator", ERP_INSTANCES_QUERY, {}, idToken).then((d) => d.erpInstances),
    enabled: isAuthenticated,
  });
}

export function useBindings() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["bindings"],
    queryFn: () => graphqlRequest<{ bindings: Binding[] }>("operator", BINDINGS_QUERY, {}, idToken).then((d) => d.bindings),
    enabled: isAuthenticated,
  });
}

export function useErpRoute(subsidiaryId: string) {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["erpRoute", subsidiaryId],
    queryFn: () =>
      graphqlRequest<{ erpRoute: { erpInstanceId: string; erpCompanyId: string } | null }, { subsidiaryId: string }>(
        "operator",
        ERP_ROUTE_QUERY,
        { subsidiaryId },
        idToken,
      ).then((d) => d.erpRoute),
    enabled: isAuthenticated && !!subsidiaryId,
  });
}

export function useOperatorOrder(orderId: string) {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["operatorOrder", orderId],
    queryFn: () =>
      graphqlRequest<{ order: OperatorOrder | null }, { orderId: string }>("operator", OPERATOR_ORDER_QUERY, { orderId }, idToken).then(
        (d) => d.order,
      ),
    enabled: isAuthenticated && !!orderId,
    refetchInterval: LIVE_REFETCH_MS,
  });
}

export function useSeverityRules() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["severityRules"],
    queryFn: () =>
      graphqlRequest<{ conflictSeverityRules: SeverityRule[] }>("operator", SEVERITY_RULES_QUERY, {}, idToken).then(
        (d) => d.conflictSeverityRules,
      ),
    enabled: isAuthenticated,
  });
}

export function useSetSeverityRule() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { category: string; whenRejected: string; whenRetrying: string }) =>
      graphqlRequest("operator", SET_SEVERITY_RULE_MUTATION, input, idToken),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["severityRules"] });
      notify("Severity rule saved. It applies to conflicts opened from now on.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

/** The AI summary for one conflict. Only asked for while its drawer is open. */
export function useConflictExplanation(conflictId: string | null) {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["conflictExplanation", conflictId],
    queryFn: () =>
      graphqlRequest<{ conflictExplanation: ConflictExplanation }, { conflictId: string }>(
        "operator",
        CONFLICT_EXPLANATION_QUERY,
        { conflictId: conflictId ?? "" },
        idToken,
      ).then((d) => d.conflictExplanation),
    enabled: isAuthenticated && !!conflictId,
    staleTime: 5 * 60_000,
    retry: false,
  });
}

/** Failed or rejected deliveries. Refetches on the same cadence as live orders. */
export function useOrderConflicts(status: string | null) {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["orderConflicts", status],
    queryFn: () =>
      graphqlRequest<{ orderConflicts: OrderConflict[] }, { status: string | null }>(
        "operator",
        ORDER_CONFLICTS_QUERY,
        { status },
        idToken,
      ).then((d) => d.orderConflicts),
    enabled: isAuthenticated,
    refetchInterval: LIVE_REFETCH_MS,
  });
}

export function useResolveConflict() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { conflictId: string; resolution: string; note: string }) =>
      graphqlRequest<{ resolveConflict: OrderConflict }, typeof input>(
        "operator",
        RESOLVE_CONFLICT_MUTATION,
        input,
        idToken,
      ).then((d) => d.resolveConflict),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["orderConflicts"] }),
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

/** An operator claims a conflict — records them as the owner and moves it to In review. */
export function useAssignConflict() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { conflictId: string }) =>
      graphqlRequest<{ assignConflict: OrderConflict }, typeof input>(
        "operator",
        ASSIGN_CONFLICT_MUTATION,
        input,
        idToken,
      ).then((d) => d.assignConflict),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["orderConflicts"] }),
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

/** Re-drive a failed delivery to the ERP (the "Retry" action). The conflict closes on success. */
export function useRetryDelivery() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { orderId: string }) =>
      graphqlRequest<{ retryDelivery: boolean }, typeof input>(
        "operator",
        RETRY_DELIVERY_MUTATION,
        input,
        idToken,
      ).then((d) => d.retryDelivery),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["orderConflicts"] });
      notify("Delivery re-queued.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useWebhookEndpoints(tenantId: string | null) {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["webhookEndpoints", tenantId],
    queryFn: () =>
      graphqlRequest<{ webhookEndpoints: WebhookEndpoint[] }, { tenantId: string }>(
        "operator",
        WEBHOOK_ENDPOINTS_QUERY,
        { tenantId: tenantId ?? "" },
        idToken,
      ).then((d) => d.webhookEndpoints),
    enabled: isAuthenticated && !!tenantId,
  });
}

function useSetWebhookEndpointActive(mutation: string) {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { tenantId: string; endpointId: string }) => graphqlRequest("operator", mutation, input, idToken),
    onSuccess: (_data, input) => {
      queryClient.invalidateQueries({ queryKey: ["webhookEndpoints", input.tenantId] });
      notify(mutation === PAUSE_WEBHOOK_ENDPOINT_MUTATION ? "Webhook paused." : "Webhook resumed.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function usePauseWebhookEndpoint() {
  return useSetWebhookEndpointActive(PAUSE_WEBHOOK_ENDPOINT_MUTATION);
}

export function useResumeWebhookEndpoint() {
  return useSetWebhookEndpointActive(RESUME_WEBHOOK_ENDPOINT_MUTATION);
}

export function useCancelOrder() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { orderId: string; reason: string }) => graphqlRequest("operator", CANCEL_ORDER_MUTATION, input, idToken),
    onSuccess: (_data, input) => {
      queryClient.invalidateQueries({ queryKey: ["operatorOrder", input.orderId] });
      queryClient.invalidateQueries({ queryKey: ["operatorOrders"] });
      notify("Order cancelled.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useOperatorOrders() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["operatorOrders"],
    queryFn: () =>
      graphqlRequest<{ orders: OperatorOrder[] }>("operator", OPERATOR_ORDERS_QUERY, {}, idToken).then((d) => d.orders),
    enabled: isAuthenticated,
    refetchInterval: LIVE_REFETCH_MS,
  });
}

export function useRegisterErpInstance() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: {
      erpType: string;
      label: string;
      baseUrl: string;
      credentials: Record<string, string>;
      auth: AuthConfigInput;
      webhookSecretRef?: string;
    }) =>
      graphqlRequest<
        { registerErpInstance: { erpInstanceId: string; hasAdapter: boolean; mappingStatus: string } },
        typeof input
      >(
        "operator",
        REGISTER_ERP_INSTANCE_MUTATION,
        input,
        idToken,
      ).then((d) => d.registerErpInstance),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["erpInstances"] });
      queryClient.invalidateQueries({ queryKey: ["mappableErpInstances"] });
      notify("ErpInstance registered.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useErpTypes() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["erpTypes"],
    queryFn: () => graphqlRequest<{ erpTypes: ErpType[] }>("operator", ERP_TYPES_QUERY, {}, idToken).then((d) => d.erpTypes),
    enabled: isAuthenticated,
    staleTime: Infinity, // the catalog only changes with a deploy
  });
}

export function useUpdateErpInstance() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: {
      erpInstanceId: string;
      label: string;
      baseUrl: string;
      credentials: Record<string, string>;
      secret: string | null;
    }) => graphqlRequest("operator", UPDATE_ERP_INSTANCE_MUTATION, input, idToken),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["erpInstances"] });
      notify("ErpInstance saved.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useRegisterResellerWebhook() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: {
      tenantId: string;
      name: string;
      url: string;
      authType: string;
      authParams: Record<string, string>;
      authSecret: string | null;
    }) =>
      graphqlRequest<
        {
          registerResellerWebhook: {
            endpoint: { endpointId: string; name: string; url: string; isActive: boolean; authType: string };
            signingSecret: string;
          };
        },
        typeof input
      >("operator", REGISTER_RESELLER_WEBHOOK_MUTATION, input, idToken).then((d) => d.registerResellerWebhook),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["resellers"] });
      notify("Webhook added.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function usePauseErpInstance() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { erpInstanceId: string }) => graphqlRequest("operator", PAUSE_ERP_INSTANCE_MUTATION, input, idToken),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["erpInstances"] });
      notify("ErpInstance paused — new orders will not be routed to it.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useResumeErpInstance() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { erpInstanceId: string }) => graphqlRequest("operator", RESUME_ERP_INSTANCE_MUTATION, input, idToken),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["erpInstances"] });
      notify("ErpInstance resumed.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useDiscoverOrders() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { erpInstanceId: string }) =>
      graphqlRequest<{ discoverOrders: number }, typeof input>("operator", DISCOVER_ORDERS_MUTATION, input, idToken).then(
        (d) => d.discoverOrders,
      ),
    onSuccess: (applied) => {
      queryClient.invalidateQueries({ queryKey: ["orders"] });
      notify(applied > 0 ? `Found it — ${applied} order status update(s) applied.` : "Checked — no new status updates.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useTestErpEndpoint() {
  const { idToken } = useAuth();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { erpInstanceId: string; path: string }) =>
      graphqlRequest<{ testErpEndpoint: ProbeSample }, typeof input>(
        "operator",
        TEST_ERP_ENDPOINT_MUTATION,
        input,
        idToken,
      ).then((d) => d.testErpEndpoint),
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useCreateBinding() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { tenantId: string; erpInstanceId: string; erpCustomerId: string; name: string }) =>
      graphqlRequest("operator", CREATE_BINDING_MUTATION, input, idToken),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["bindings"] });
      queryClient.invalidateQueries({ queryKey: ["resellers"] });
      notify("Reseller linked to ERP instance.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useVerifyBinding() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { bindingId: string }) => graphqlRequest("operator", VERIFY_BINDING_MUTATION, input, idToken),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["bindings"] });
      notify("Customer link verified.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useRemoveBinding() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { bindingId: string }) => graphqlRequest("operator", REMOVE_BINDING_MUTATION, input, idToken),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["bindings"] });
      notify("Customer link removed.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useSetErpRoute() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { subsidiaryId: string; erpInstanceId: string; erpCompanyId: string }) =>
      graphqlRequest("operator", SET_ERP_ROUTE_MUTATION, input, idToken),
    onSuccess: (_data, input) => {
      queryClient.invalidateQueries({ queryKey: ["erpRoute", input.subsidiaryId] });
      notify("Route saved.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useSubsidiaries() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["subsidiaries"],
    queryFn: () =>
      graphqlRequest<{ subsidiaries: Subsidiary[] }>("operator", SUBSIDIARIES_QUERY, {}, idToken).then(
        (d) => d.subsidiaries,
      ),
    enabled: isAuthenticated,
  });
}

export function useResellers() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["resellers"],
    queryFn: () =>
      graphqlRequest<{ resellers: Reseller[] }>("operator", RESELLERS_QUERY, {}, idToken).then((d) => d.resellers),
    enabled: isAuthenticated,
  });
}

export function useRenameReseller() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { tenantId: string; name: string }) =>
      graphqlRequest("operator", RENAME_RESELLER_MUTATION, input, idToken),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["resellers"] });
      notify("Reseller renamed.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useCreateSubsidiary() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { name: string; country: string; language: string }) =>
      graphqlRequest("operator", CREATE_SUBSIDIARY_MUTATION, input, idToken),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["subsidiaries"] });
      notify("Subsidiary created.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

// Issued quotes, across every reseller — ISSUED ones are open for submitOrder, ACCEPTED
// ones already have an order against them (one quote, one order).
export function useQuotes() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["quotes"],
    queryFn: () => graphqlRequest<{ quotes: Quote[] }>("operator", QUOTES_QUERY, {}, idToken).then((d) => d.quotes),
    enabled: isAuthenticated,
  });
}

export function useIssueQuote() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: {
      tenantId: string;
      subsidiaryId: string;
      endCustomerName: string;
      shipTo: string;
      currency: string;
      validFrom: string;
      validUntil: string;
      lines: { productKey: string; name: string; unitPrice: number; unitOfMeasure: string }[];
    }) =>
      graphqlRequest<{ issueQuote: Quote }, typeof input>("operator", ISSUE_QUOTE_MUTATION, input, idToken).then(
        (d) => d.issueQuote,
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["quotes"] });
      notify("Quote issued.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

// The reseller's side: places a new order against an issued quote. Unlike every other
// order on this platform (adopted from the ERP), this one starts the real push lifecycle
// — it can come back REJECTED, same as a real reseller order the ERP refuses.
export function useSubmitOrder() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { quoteId: string; clientReference: string; lines: { productKey: string; quantity: number }[] }) =>
      graphqlRequest<{ submitOrder: { orderId: string; status: string } }, typeof input>(
        "operator",
        SUBMIT_ORDER_MUTATION,
        input,
        idToken,
      ).then((d) => d.submitOrder),
    onSuccess: (order) => {
      queryClient.invalidateQueries({ queryKey: ["quotes"] });
      queryClient.invalidateQueries({ queryKey: ["operatorOrders"] });
      notify(`Order ${order.orderId} submitted — now ${order.status}.`);
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

// Live Service Bus state — the queue itself, polled, not stored history.
export function useDeadLetters() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["deadLetters"],
    queryFn: () =>
      graphqlRequest<{ deadLetters: DeadLetter[] }>("operator", DEAD_LETTERS_QUERY, {}, idToken).then(
        (d) => d.deadLetters,
      ),
    enabled: isAuthenticated,
    refetchInterval: LIVE_REFETCH_MS,
  });
}

// Rule-based grouping — always fast, the one the page loads first.
export function useDeadLetterClusters() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["deadLetterClusters"],
    queryFn: () =>
      graphqlRequest<{ deadLetterClusters: DeadLetterCluster[] }>(
        "operator",
        DEAD_LETTER_CLUSTERS_QUERY,
        {},
        idToken,
      ).then((d) => d.deadLetterClusters),
    enabled: isAuthenticated,
    refetchInterval: LIVE_REFETCH_MS,
  });
}

// AI grouping — only asked for once the operator opts in (can be slow; never blocks the
// rule-based clusters above).
export function useDeadLetterAiClusters(enabled: boolean) {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["deadLetterAiClusters"],
    queryFn: () =>
      graphqlRequest<{ deadLetterAiClusters: DeadLetterCluster[] }>(
        "operator",
        DEAD_LETTER_AI_CLUSTERS_QUERY,
        {},
        idToken,
      ).then((d) => d.deadLetterAiClusters),
    enabled: isAuthenticated && enabled,
    staleTime: 60_000,
  });
}

export function useDeadLetterHistory() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["deadLetterHistory"],
    queryFn: () =>
      graphqlRequest<{ deadLetterHistory: ResendPurgeRecord[] }>(
        "operator",
        DEAD_LETTER_HISTORY_QUERY,
        {},
        idToken,
      ).then((d) => d.deadLetterHistory),
    enabled: isAuthenticated,
  });
}

export function useIntegrationHealth() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["integrationHealth"],
    queryFn: () =>
      graphqlRequest<{ integrationHealth: HealthPoint[] }>(
        "operator",
        INTEGRATION_HEALTH_QUERY,
        {},
        idToken,
      ).then((d) => d.integrationHealth),
    enabled: isAuthenticated,
    staleTime: 60_000,
  });
}

export function useIntegrationHealthSource() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["integrationHealthSource"],
    queryFn: () =>
      graphqlRequest<{ integrationHealthSource: string }>(
        "operator",
        INTEGRATION_HEALTH_SOURCE_QUERY,
        {},
        idToken,
      ).then((d) => d.integrationHealthSource),
    enabled: isAuthenticated,
    staleTime: 60_000,
  });
}

// Imperative, not cached by cluster id — an operator clicks "Investigate" deliberately
// and infrequently; a stale cached answer would be worse than a short fresh wait.
export function useInvestigateCluster() {
  const { idToken } = useAuth();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { ids: string[]; label: string; verdict: ClusterVerdict }) =>
      graphqlRequest<{ investigateDeadLetterCluster: Investigation }, typeof input>(
        "operator",
        INVESTIGATE_DEAD_LETTER_CLUSTER_QUERY,
        input,
        idToken,
      ).then((d) => d.investigateDeadLetterCluster),
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

function invalidateDeadLetterQueries(queryClient: ReturnType<typeof useQueryClient>) {
  queryClient.invalidateQueries({ queryKey: ["deadLetters"] });
  queryClient.invalidateQueries({ queryKey: ["deadLetterClusters"] });
  queryClient.invalidateQueries({ queryKey: ["deadLetterAiClusters"] });
  queryClient.invalidateQueries({ queryKey: ["deadLetterHistory"] });
}

export function useResendDeadLetters() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { ids: string[]; verdictAtTime?: ClusterVerdict | null; bulk?: boolean }) =>
      graphqlRequest<{ resendDeadLetters: DeadLetterActionOutcome[] }, typeof input>(
        "operator",
        RESEND_DEAD_LETTERS_MUTATION,
        input,
        idToken,
      ).then((d) => d.resendDeadLetters),
    onSuccess: () => invalidateDeadLetterQueries(queryClient),
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function usePurgeDeadLetters() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { ids: string[]; verdictAtTime?: ClusterVerdict | null; bulk?: boolean }) =>
      graphqlRequest<{ purgeDeadLetters: DeadLetterActionOutcome[] }, typeof input>(
        "operator",
        PURGE_DEAD_LETTERS_MUTATION,
        input,
        idToken,
      ).then((d) => d.purgeDeadLetters),
    onSuccess: () => invalidateDeadLetterQueries(queryClient),
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useUsers() {
  const { idToken, isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["users"],
    queryFn: () => graphqlRequest<{ users: AdminUser[] }>("operator", USERS_QUERY, {}, idToken).then((d) => d.users),
    enabled: isAuthenticated,
    // Each fetch is a Keycloak admin list call plus one role lookup per user - cache it
    // like the other admin queries in this file instead of re-hitting Keycloak on every
    // page visit and tab refocus.
    staleTime: 60_000,
  });
}

export function useCreateUser() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: {
      username: string;
      email: string;
      firstName: string;
      lastName: string;
      password: string;
      role: BackOfficeRole;
    }) => graphqlRequest("operator", CREATE_USER_MUTATION, input, idToken),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
      notify("Account created.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useRemoveUser() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { userId: string }) => graphqlRequest("operator", REMOVE_USER_MUTATION, input, idToken),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
      notify("Account removed.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}

export function useSetUserRole() {
  const { idToken } = useAuth();
  const queryClient = useQueryClient();
  const { notify } = useToast();
  return useMutation({
    mutationFn: (input: { userId: string; role: BackOfficeRole }) =>
      graphqlRequest("operator", SET_USER_ROLE_MUTATION, input, idToken),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
      notify("Role updated.");
    },
    onError: (err) => notify(safeErrorMessage(err, "Something went wrong. Please try again."), "danger"),
  });
}
