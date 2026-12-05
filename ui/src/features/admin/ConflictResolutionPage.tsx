import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";

import { DataTable, type Column } from "../../components/DataTable";
import { Drawer } from "../../components/Drawer";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { useToast } from "../../components/Toast";
import {
  useAssignConflict,
  useConflictExplanation,
  useOperatorOrders,
  useOrderConflicts,
  useResellers,
  useResolveConflict,
  useRetryDelivery,
} from "../../hooks/useAdmin";
import type { ConflictCategory, OrderConflict } from "../../api/queries/admin";
import { safeErrorMessage } from "../../lib/errorMessage";
import { statusLabel } from "../../lib/statusLabel";

type ResolutionValue = "ACCEPT_ERP" | "ACCEPT_RESELLER" | "DISMISS";
const RESOLUTION_LABEL: Record<ResolutionValue, string> = {
  ACCEPT_ERP: "Accept the ERP's rejection",
  ACCEPT_RESELLER: "Accept the reseller's order was right",
  DISMISS: "Dismiss — doesn't need action",
};
const RESOLUTION_ORDER: ResolutionValue[] = ["ACCEPT_ERP", "ACCEPT_RESELLER", "DISMISS"];

const OPEN_STATES = new Set(["OPEN", "IN_REVIEW"]);

// Reason codes that can be re-driven to the ERP — gates the Retry action. erp_rejected is
// here because a rejection can be retried after the underlying data is fixed.
const DELIVERY_REASON_CODES = new Set(["erp_rejected", "erp_unavailable", "erpInstance_unavailable", "order_not_found"]);

// Transport/delivery failures (the "Delivery failures" type filter). Everything else needs a
// which-side-wins decision.
const DELIVERY_FAILURE_REASON_CODES = new Set(["erp_unavailable", "erpInstance_unavailable", "order_not_found"]);

// Delivery failures the platform retries on its own — shown as "Retrying" rather than "Open".
const AUTO_RETRY_REASON_CODES = new Set(["erp_unavailable", "erpInstance_unavailable"]);

// Plain-language cause names + one-line meanings, used as the "Problem" label and in the
// detail drawer.
const CATEGORIES: Record<ConflictCategory, { label: string; meaning: string }> = {
  CUSTOMER_ON_HOLD: { label: "Customer on hold", meaning: "The customer's account is blocked in the ERP." },
  PRODUCT_NOT_FOUND: { label: "Product not found", meaning: "The ERP does not recognise a product on the order." },
  PRICE_MISMATCH: { label: "Price mismatch", meaning: "The price on the order differs from the ERP's price list." },
  ADDRESS_PROBLEM: { label: "Shipping address rejected", meaning: "The ERP refused the delivery address." },
  DUPLICATE_ORDER: { label: "Duplicate order", meaning: "The ERP already has this order." },
  ERP_UNREACHABLE: { label: "ERP unreachable", meaning: "The ERP could not be reached. Orders retry automatically." },
  OTHER: { label: "Other", meaning: "The ERP's message does not match a known cause. Read the details." },
};

type Severity = OrderConflict["severity"];
const SEVERITY_LABEL: Record<Severity, string> = { HIGH: "High", MEDIUM: "Medium", LOW: "Low" };
const SEVERITY_TONE: Record<Severity, "danger" | "warning" | "neutral"> = {
  HIGH: "danger",
  MEDIUM: "warning",
  LOW: "neutral",
};
const SEVERITY_RANK: Record<Severity, number> = { HIGH: 0, MEDIUM: 1, LOW: 2 };

/** "2h 15m", "1d 3h", "40m": the largest two units, for a span a person can read. */
function formatSpan(ms: number): string {
  const minutes = Math.max(0, Math.round(ms / 60_000));
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ${minutes % 60}m`;
  return `${Math.floor(hours / 24)}d ${hours % 24}h`;
}

/** What the SLA column shows for one conflict at a given moment. */
function slaRemaining(conflict: OrderConflict, now: number): { text: string; overdue: boolean } {
  if (!OPEN_STATES.has(conflict.status)) return { text: "—", overdue: false };
  const remaining = new Date(conflict.slaDueAt).getTime() - now;
  if (remaining < 0) return { text: `Overdue ${formatSpan(-remaining)}`, overdue: true };
  return { text: formatSpan(remaining), overdue: false };
}

function isDeliveryFailure(conflict: OrderConflict): boolean {
  return DELIVERY_FAILURE_REASON_CODES.has(conflict.reasonCode);
}

function formatWhen(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/** Turn a mutation error into an operator-readable sentence. */
function friendlyError(err: unknown): string {
  const message = err instanceof Error ? err.message : String(err);
  if (message.includes("cannot retry delivery")) {
    return "This order is already sent to the ERP, so it can't be retried — resolve or dismiss the conflict instead.";
  }
  return message;
}

type StateFilter = "active" | "all" | "RESOLVED" | "DISMISSED";
const STATE_OPTIONS: { value: StateFilter; label: string }[] = [
  { value: "active", label: "Open & in review" },
  { value: "all", label: "All statuses" },
  { value: "RESOLVED", label: "Resolved" },
  { value: "DISMISSED", label: "Dismissed" },
];

type TypeFilter = "all" | "decision" | "delivery";
const TYPE_OPTIONS: { value: TypeFilter; label: string }[] = [
  { value: "all", label: "All types" },
  { value: "decision", label: "Needs a decision" },
  { value: "delivery", label: "Delivery failures" },
];

/** The operator's single conflict queue: everything the reseller and the ERP disagree on, or
 * that could not be delivered — triage by type and severity, then resolve or retry. */
export function ConflictResolutionPage() {
  const [stateFilter, setStateFilter] = useState<StateFilter>("active");
  const [typeFilter, setTypeFilter] = useState<TypeFilter>("all");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [resolutionChoice, setResolutionChoice] = useState<ResolutionValue>("ACCEPT_ERP");
  const [resolutionNote, setResolutionNote] = useState("");

  const { data: conflicts, isLoading, error } = useOrderConflicts(null);
  const { data: resellers } = useResellers();
  const { data: orders } = useOperatorOrders();
  const explanation = useConflictExplanation(selectedId);
  const resolve = useResolveConflict();
  const assign = useAssignConflict();
  const retry = useRetryDelivery();
  const { notify } = useToast();

  const now = Date.now();
  const all = useMemo(() => conflicts ?? [], [conflicts]);
  const resellerName = (tenantId: string) => (resellers ?? []).find((r) => r.tenantId === tenantId)?.name ?? tenantId;
  const poReferenceByOrderId = useMemo(
    () => new Map((orders ?? []).map((o) => [o.orderId, o.clientReference])),
    [orders],
  );
  const poReference = (orderId: string) => poReferenceByOrderId.get(orderId) ?? null;
  const isOpen = (c: OrderConflict) => OPEN_STATES.has(c.status);

  const openList = all.filter(isOpen);
  const overdueCount = openList.filter((c) => slaRemaining(c, now).overdue).length;
  const unassignedCount = openList.filter((c) => c.assignedTo === null).length;

  const rows = useMemo(() => {
    const needle = search.trim().toLowerCase();
    const filtered = all.filter((c) => {
      const stateOk =
        stateFilter === "all"
          ? true
          : stateFilter === "active"
            ? OPEN_STATES.has(c.status)
            : c.status === stateFilter;
      if (!stateOk) return false;
      const typeOk =
        typeFilter === "all" ? true : typeFilter === "delivery" ? isDeliveryFailure(c) : !isDeliveryFailure(c);
      if (!typeOk) return false;
      if (needle.length === 0) return true;
      return [c.orderId, poReference(c.orderId) ?? "", resellerName(c.tenantId), c.reason, CATEGORIES[c.category].label, c.reasonCode]
        .join(" ")
        .toLowerCase()
        .includes(needle);
    });
    // Urgency order: open before closed, overdue first, then by severity, then soonest SLA.
    return filtered.sort((a, b) => {
      const aOpen = isOpen(a) ? 0 : 1;
      const bOpen = isOpen(b) ? 0 : 1;
      if (aOpen !== bOpen) return aOpen - bOpen;
      const aOver = slaRemaining(a, now).overdue ? 0 : 1;
      const bOver = slaRemaining(b, now).overdue ? 0 : 1;
      if (aOver !== bOver) return aOver - bOver;
      if (SEVERITY_RANK[a.severity] !== SEVERITY_RANK[b.severity]) return SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity];
      return new Date(a.slaDueAt).getTime() - new Date(b.slaDueAt).getTime();
    });
  }, [all, stateFilter, typeFilter, search, resellers, now]);

  const selected = all.find((c) => c.conflictId === selectedId) ?? null;

  function openConflict(id: string) {
    setSelectedId(id);
    setResolutionChoice("ACCEPT_ERP");
    setResolutionNote("");
  }

  function closeDrawer() {
    setSelectedId(null);
    setResolutionChoice("ACCEPT_ERP");
    setResolutionNote("");
  }

  function handleResolve(conflictId: string) {
    resolve.mutate(
      { conflictId, resolution: resolutionChoice, note: resolutionNote.trim() },
      {
        onSuccess: () => {
          notify(resolutionChoice === "DISMISS" ? "Conflict dismissed." : "Conflict resolved.");
          closeDrawer();
        },
        onError: (e) => notify(friendlyError(e)),
      },
    );
  }

  const columns: Column<OrderConflict>[] = [
    {
      key: "order",
      header: "Order",
      render: (c) => {
        const ref = poReference(c.orderId);
        return (
          <span>
            {ref ?? c.orderId}
            {ref && <div className="mono muted" style={{ fontSize: 11 }}>{c.orderId}</div>}
          </span>
        );
      },
      sortValue: (c) => poReference(c.orderId) ?? c.orderId,
    },
    { key: "reseller", header: "Reseller", render: (c) => resellerName(c.tenantId), sortValue: (c) => resellerName(c.tenantId) },
    {
      key: "problem",
      header: "Problem",
      render: (c) => (
        <span>
          {CATEGORIES[c.category].label}
          {c.categorySource === "AI" && <span className="erp-badge erp-badge--neutral" style={{ marginLeft: 6 }}>AI</span>}
        </span>
      ),
      sortValue: (c) => CATEGORIES[c.category].label,
    },
    {
      key: "fields",
      header: "Conflicting fields",
      render: (c) =>
        c.conflictingFields.length === 0 ? (
          <span className="muted">{c.reason}</span>
        ) : c.conflictingFields.length === 1 ? (
          `${c.conflictingFields[0].field} (reseller ${c.conflictingFields[0].platform}, ERP ${c.conflictingFields[0].erp})`
        ) : (
          c.conflictingFields.map((f) => f.field).join(", ")
        ),
      sortValue: (c) => c.conflictingFields.map((f) => f.field).join(", "),
    },
    {
      key: "severity",
      header: "Severity",
      render: (c) => <span className={`erp-badge erp-badge--${SEVERITY_TONE[c.severity]}`}>{SEVERITY_LABEL[c.severity]}</span>,
      sortValue: (c) => SEVERITY_RANK[c.severity],
    },
    {
      key: "status",
      header: "Status",
      render: (c) =>
        isOpen(c) && AUTO_RETRY_REASON_CODES.has(c.reasonCode) ? (
          <span className="erp-badge erp-badge--warning">Retrying</span>
        ) : (
          <StatusBadge status={statusLabel(c.status)} />
        ),
      sortValue: (c) => c.status,
    },
    {
      key: "sla",
      header: "SLA remaining",
      render: (c) => {
        const s = slaRemaining(c, now);
        return <span className={s.overdue ? "erp-badge erp-badge--danger" : "muted"}>{s.text}</span>;
      },
      sortValue: (c) => new Date(c.slaDueAt).getTime(),
    },
    {
      key: "assignee",
      header: "Assigned to",
      render: (c) => c.assignedTo ?? <span className="muted">Unassigned</span>,
      sortValue: (c) => c.assignedTo ?? "",
    },
    {
      key: "actions",
      header: "Actions",
      render: (c) => (
        <div className="actions" onClick={(e) => e.stopPropagation()}>
          {isOpen(c) && DELIVERY_REASON_CODES.has(c.reasonCode) && (
            <button
              className="erp-btn erp-btn--secondary erp-btn--sm"
              type="button"
              disabled={retry.isPending}
              onClick={() =>
                retry.mutate(
                  { orderId: c.orderId },
                  { onSuccess: () => notify("Delivery retried."), onError: (e) => notify(friendlyError(e)) },
                )
              }
            >
              Retry
            </button>
          )}
          <button className="erp-btn erp-btn--secondary erp-btn--sm" type="button" onClick={() => openConflict(c.conflictId)}>
            {isOpen(c) ? "Resolve" : "View"}
          </button>
        </div>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title="Conflict resolution"
        subtitle="Orders where the reseller and the ERP disagree, or that could not be delivered. Review each one and decide which side wins, or retry the delivery."
      />

      <div className="toolbar">
        <div className="search-input">
          <Search size={15} strokeWidth={2} className="search-input__icon" />
          <input
            className="input"
            type="search"
            placeholder="Search by order, reseller, or reason"
            style={{ width: 280 }}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select
          className="input"
          aria-label="Filter by type"
          style={{ width: 180 }}
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value as TypeFilter)}
        >
          {TYPE_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <select
          className="input"
          aria-label="Filter by status"
          style={{ width: 170 }}
          value={stateFilter}
          onChange={(e) => setStateFilter(e.target.value as StateFilter)}
        >
          {STATE_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div className="callout callout--danger">
          Could not load conflicts: {safeErrorMessage(error, "something went wrong. Please try again.")}
        </div>
      )}

      <section className="panel stack" aria-labelledby="queue-heading">
        <div className="panel-head">
          <h2 id="queue-heading">Conflict Queue</h2>
          <span className="muted">
            {openList.length} open
            {overdueCount > 0 && ` · ${overdueCount} overdue`}
            {unassignedCount > 0 && ` · ${unassignedCount} unassigned`}
          </span>
        </div>
        <DataTable
          columns={columns}
          rows={rows}
          rowKey={(c) => c.conflictId}
          isLoading={isLoading}
          emptyMessage={
            all.length === 0 ? "No conflicts. Every order is flowing to its ERP." : "No conflicts match these filters."
          }
          onRowClick={(c) => openConflict(c.conflictId)}
          pageSize={15}
        />
      </section>

      <Drawer open={selected !== null} onClose={closeDrawer} title={selected ? `Conflict on ${selected.orderId}` : ""}>
        {selected && (
          <div className="stack">
            <div>
              <b style={{ font: "600 16px/24px var(--font-sans)" }}>{CATEGORIES[selected.category].label}</b>
              <p className="muted" style={{ margin: "4px 0 0" }}>{CATEGORIES[selected.category].meaning}</p>
              {selected.categorySource === "AI" && (
                <p className="muted" style={{ margin: "4px 0 0", fontSize: 12 }}>
                  No rule recognised this message, so AI suggested this cause. Check it before relying on the grouping.
                </p>
              )}
            </div>
            <dl className="kv">
              <dt>Reseller</dt>
              <dd>{resellerName(selected.tenantId)}</dd>
              <dt>ERP message</dt>
              <dd>{selected.reason}</dd>
              <dt>Reason code</dt>
              <dd className="mono">{selected.reasonCode}</dd>
              <dt>Severity</dt>
              <dd>
                <span className={`erp-badge erp-badge--${SEVERITY_TONE[selected.severity]}`}>{SEVERITY_LABEL[selected.severity]}</span>
              </dd>
              <dt>Status</dt>
              <dd>
                <StatusBadge status={statusLabel(selected.status)} />
              </dd>
              <dt>Assigned to</dt>
              <dd>{selected.assignedTo ?? <span className="muted">Unassigned</span>}</dd>
              <dt>Attempts</dt>
              <dd>{selected.attempts}</dd>
              <dt>Opened</dt>
              <dd>{formatWhen(selected.openedAt)}</dd>
              <dt>Deadline</dt>
              <dd>{formatWhen(selected.slaDueAt)}</dd>
              {selected.resolvedAt && (
                <>
                  <dt>Closed</dt>
                  <dd>{formatWhen(selected.resolvedAt)}</dd>
                </>
              )}
              {selected.resolvedBy && (
                <>
                  <dt>Resolved by</dt>
                  <dd>{selected.resolvedBy}</dd>
                </>
              )}
              {selected.resolutionNote && (
                <>
                  <dt>Note</dt>
                  <dd>{selected.resolutionNote}</dd>
                </>
              )}
            </dl>

            {selected.conflictingFields.length > 0 && (
              <section className="stack" aria-label="Conflicting fields">
                <h3 style={{ margin: 0, font: "600 14px/20px var(--font-sans)" }}>Conflicting fields</h3>
                <div className="erp-table-wrap">
                  <table className="erp-table">
                    <thead>
                      <tr>
                        <th>Field</th>
                        <th>Platform</th>
                        <th>ERP</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selected.conflictingFields.map((f) => (
                        <tr key={f.field}>
                          <td>{f.field}</td>
                          <td>{f.platform}</td>
                          <td>{f.erp}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}

            <section className="stack" aria-label="Summary">
              <h3 style={{ margin: 0, font: "600 14px/20px var(--font-sans)" }}>AI summary</h3>
              {explanation.isFetching && <p className="muted">Writing a summary…</p>}
              {explanation.data?.text && (
                <>
                  <p style={{ margin: 0 }}>{explanation.data.text}</p>
                  <p className="muted" style={{ margin: 0, fontSize: 12 }}>
                    Written by AI from this conflict's facts. Check the order before you act on it.
                  </p>
                </>
              )}
              {!explanation.isFetching && explanation.data?.unavailable && (
                <p className="muted" style={{ margin: 0 }}>{explanation.data.unavailable}</p>
              )}
              {!explanation.isFetching && explanation.error && (
                <p className="muted" style={{ margin: 0 }}>The summary could not be loaded.</p>
              )}
              {!explanation.isFetching && (explanation.error || explanation.data?.unavailable) && (
                <div className="actions">
                  <button className="erp-btn erp-btn--secondary erp-btn--sm" type="button" onClick={() => void explanation.refetch()}>
                    Try again
                  </button>
                </div>
              )}
            </section>

            {isOpen(selected) && (
              <section className="stack panel" aria-label="Resolve this conflict">
                <h3 style={{ margin: 0, font: "600 14px/20px var(--font-sans)" }}>Resolve this conflict</h3>
                <div className="actions">
                  <button
                    className="erp-btn erp-btn--secondary erp-btn--sm"
                    type="button"
                    disabled={assign.isPending || selected.assignedTo !== null}
                    onClick={() =>
                      assign.mutate({ conflictId: selected.conflictId }, { onError: (e) => notify(friendlyError(e)) })
                    }
                  >
                    {selected.assignedTo ? `Claimed by ${selected.assignedTo}` : "Claim"}
                  </button>
                  {DELIVERY_REASON_CODES.has(selected.reasonCode) && (
                    <button
                      className="erp-btn erp-btn--secondary erp-btn--sm"
                      type="button"
                      disabled={retry.isPending}
                      onClick={() =>
                        retry.mutate(
                          { orderId: selected.orderId },
                          { onSuccess: closeDrawer, onError: (e) => notify(friendlyError(e)) },
                        )
                      }
                    >
                      Retry delivery
                    </button>
                  )}
                </div>
                <div className="field">
                  <label htmlFor="resolution-choice">Decision</label>
                  <select
                    id="resolution-choice"
                    className="input"
                    value={resolutionChoice}
                    onChange={(e) => setResolutionChoice(e.target.value as ResolutionValue)}
                  >
                    {RESOLUTION_ORDER.map((r) => (
                      <option key={r} value={r}>
                        {RESOLUTION_LABEL[r]}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="resolution-note">Note</label>
                  <textarea
                    id="resolution-note"
                    className="input"
                    rows={3}
                    placeholder="What did you do, or why does this not need action?"
                    value={resolutionNote}
                    onChange={(e) => setResolutionNote(e.target.value)}
                  />
                </div>
                <div className="actions">
                  <button
                    className={resolutionChoice === "DISMISS" ? "erp-btn erp-btn--secondary" : "erp-btn erp-btn--primary"}
                    type="button"
                    disabled={resolve.isPending || resolutionNote.trim().length === 0}
                    onClick={() => handleResolve(selected.conflictId)}
                  >
                    {resolutionChoice === "DISMISS" ? "Dismiss" : "Resolve"}
                  </button>
                </div>
              </section>
            )}

            <div className="actions">
              <Link className="erp-btn erp-btn--secondary" to={`/admin/orders/${selected.orderId}`}>
                Open order
              </Link>
            </div>
          </div>
        )}
      </Drawer>
    </>
  );
}
