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
  useOrderConflicts,
  useResellers,
  useResolveConflict,
  useRetryDelivery,
} from "../../hooks/useAdmin";
import type { ConflictCategory, OrderConflict } from "../../api/queries/admin";
import { statusLabel } from "../../lib/statusLabel";

type ResolutionValue = "ACCEPT_ERP" | "ACCEPT_RESELLER" | "DISMISS";
const RESOLUTION_LABEL: Record<ResolutionValue, string> = {
  ACCEPT_ERP: "Accept the ERP's rejection",
  ACCEPT_RESELLER: "Accept the reseller's order was right",
  DISMISS: "Dismiss — doesn't need action",
};
const RESOLUTION_ORDER: ResolutionValue[] = ["ACCEPT_ERP", "ACCEPT_RESELLER", "DISMISS"];

const OPEN_STATES = new Set(["OPEN", "IN_REVIEW"]);

// Reason codes that can be re-driven to the ERP — gates the Retry action in the drawer and
// the Failed Events table. erp_rejected is here because a rejection can be retried after the
// underlying data is fixed.
const DELIVERY_REASON_CODES = new Set([
  "erp_rejected",
  "erp_unavailable",
  "connection_unavailable",
  "order_not_found",
]);

// Reason codes that make a conflict a *transport/delivery failure* — these populate the
// Failed Events table (retry-or-dismiss). Everything else — including erp_rejected, which the
// classifier turns into a business cause (customer on hold, price mismatch, product not
// found, address, duplicate) — is a "which side wins" disagreement for the Conflict Queue.
const FAILED_EVENT_REASON_CODES = new Set(["erp_unavailable", "connection_unavailable", "order_not_found"]);

// Delivery failures the platform retries on its own — shown as "Retrying" rather than "Open".
const AUTO_RETRY_REASON_CODES = new Set(["erp_unavailable", "connection_unavailable"]);

// A readable "event type" for each delivery-failure reason code (we store the cause, not the
// originating domain event name).
const EVENT_TYPE_LABEL: Record<string, string> = {
  erp_rejected: "ERP rejected",
  erp_unavailable: "ERP unreachable",
  connection_unavailable: "Connection unavailable",
  order_not_found: "Order not found",
};

// Plain-language cause names + one-line meanings, used in the detail drawer and as a
// fallback label when a conflict has no field-level breakdown.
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

/** The conflicting-fields cell: one field shows its two values; several show their names. */
function conflictingFieldsText(conflict: OrderConflict): string {
  const fields = conflict.conflictingFields;
  if (fields.length === 0) return CATEGORIES[conflict.category].label;
  if (fields.length === 1) {
    const f = fields[0];
    return `${f.field} (reseller ${f.platform}, ERP ${f.erp})`;
  }
  return fields.map((f) => f.field).join(", ");
}

function isFailedEvent(conflict: OrderConflict): boolean {
  return FAILED_EVENT_REASON_CODES.has(conflict.reasonCode);
}

function formatWhen(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

type StateFilter = "active" | "all" | "RESOLVED" | "DISMISSED";
const STATE_OPTIONS: { value: StateFilter; label: string }[] = [
  { value: "active", label: "Open & in review" },
  { value: "all", label: "All" },
  { value: "RESOLVED", label: "Resolved" },
  { value: "DISMISSED", label: "Dismissed" },
];

/** The operator's conflict workspace: business disagreements to decide, and delivery
 * failures to retry or dismiss. */
export function ConflictResolutionPage() {
  const [state, setState] = useState<StateFilter>("active");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [resolutionChoice, setResolutionChoice] = useState<ResolutionValue>("ACCEPT_ERP");
  const [resolutionNote, setResolutionNote] = useState("");

  const { data: conflicts, isLoading, error } = useOrderConflicts(null);
  const { data: resellers } = useResellers();
  const explanation = useConflictExplanation(selectedId);
  const resolve = useResolveConflict();
  const assign = useAssignConflict();
  const retry = useRetryDelivery();
  const { notify } = useToast();

  const now = Date.now();
  const all = useMemo(() => conflicts ?? [], [conflicts]);
  const resellerName = (tenantId: string) => (resellers ?? []).find((r) => r.tenantId === tenantId)?.name ?? tenantId;
  const isOpen = (c: OrderConflict) => OPEN_STATES.has(c.status);

  const matches = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return (c: OrderConflict) => {
      const stateOk =
        state === "all" ||
        (state === "active" ? OPEN_STATES.has(c.status) : c.status === state);
      if (!stateOk) return false;
      if (needle.length === 0) return true;
      return [c.orderId, resellerName(c.tenantId), c.reason, conflictingFieldsText(c), c.reasonCode]
        .join(" ")
        .toLowerCase()
        .includes(needle);
    };
  }, [state, search, resellers]);

  const queueRows = useMemo(() => all.filter((c) => !isFailedEvent(c) && matches(c)), [all, matches]);
  const eventRows = useMemo(() => all.filter((c) => isFailedEvent(c) && matches(c)), [all, matches]);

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
      },
    );
  }

  const severityBadge = (c: OrderConflict) => (
    <span className={`erp-badge erp-badge--${SEVERITY_TONE[c.severity]}`}>{SEVERITY_LABEL[c.severity]}</span>
  );

  const queueColumns: Column<OrderConflict>[] = [
    { key: "order", header: "Order ID", render: (c) => <span className="id">{c.orderId}</span>, sortValue: (c) => c.orderId },
    {
      key: "fields",
      header: "Conflicting fields",
      render: (c) => conflictingFieldsText(c),
      sortValue: (c) => conflictingFieldsText(c),
    },
    { key: "severity", header: "Severity", render: severityBadge, sortValue: (c) => (c.severity === "HIGH" ? 0 : c.severity === "MEDIUM" ? 1 : 2) },
    { key: "status", header: "Status", render: (c) => <StatusBadge status={statusLabel(c.status)} />, sortValue: (c) => c.status },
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
        <button
          className="erp-btn erp-btn--secondary erp-btn--sm"
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            openConflict(c.conflictId);
          }}
        >
          Resolve
        </button>
      ),
    },
  ];

  const eventColumns: Column<OrderConflict>[] = [
    { key: "priority", header: "Priority", render: severityBadge, sortValue: (c) => (c.severity === "HIGH" ? 0 : c.severity === "MEDIUM" ? 1 : 2) },
    {
      key: "type",
      header: "Event type",
      render: (c) => EVENT_TYPE_LABEL[c.reasonCode] ?? c.reasonCode,
      sortValue: (c) => EVENT_TYPE_LABEL[c.reasonCode] ?? c.reasonCode,
    },
    {
      key: "reason",
      header: "Conflict reason",
      render: (c) => <span className="muted">{c.reason}</span>,
      sortValue: (c) => c.reason,
    },
    { key: "retries", header: "Retries", align: "right", render: (c) => c.attempts, sortValue: (c) => c.attempts },
    {
      key: "age",
      header: "Age",
      render: (c) => formatSpan(now - new Date(c.openedAt).getTime()),
      sortValue: (c) => new Date(c.openedAt).getTime(),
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
      key: "actions",
      header: "Actions",
      render: (c) => (
        <div className="actions" onClick={(e) => e.stopPropagation()}>
          {isOpen(c) && (
            <button
              className="erp-btn erp-btn--secondary erp-btn--sm"
              type="button"
              disabled={retry.isPending}
              onClick={() => retry.mutate({ orderId: c.orderId }, { onSuccess: () => notify("Delivery retried.") })}
            >
              Retry
            </button>
          )}
          <button className="erp-btn erp-btn--ghost erp-btn--sm" type="button" onClick={() => openConflict(c.conflictId)}>
            Review
          </button>
        </div>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title="Conflict resolution"
        subtitle="Orders where the reseller and the ERP disagree, or that could not be delivered. Review each conflict and decide which side wins."
      />

      <div className="toolbar">
        <div className="search-input">
          <Search size={15} strokeWidth={2} className="search-input__icon" />
          <input
            className="input"
            type="search"
            placeholder="Search by order, reseller, or reason"
            style={{ width: 300 }}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select
          className="input"
          aria-label="Filter by status"
          style={{ width: 180 }}
          value={state}
          onChange={(e) => setState(e.target.value as StateFilter)}
        >
          {STATE_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </div>

      {error && <div className="callout callout--danger">Could not load conflicts: {error.message}</div>}

      <section className="panel stack" aria-labelledby="queue-heading">
        <div className="panel-head">
          <h2 id="queue-heading">Conflict Queue</h2>
          <span className="muted">Reseller and ERP disagree — decide which side wins</span>
        </div>
        <DataTable
          columns={queueColumns}
          rows={queueRows}
          rowKey={(c) => c.conflictId}
          isLoading={isLoading}
          emptyMessage={all.length === 0 ? "No conflicts. Every order is flowing to its ERP." : "No conflicts match this filter."}
          onRowClick={(c) => openConflict(c.conflictId)}
          pageSize={10}
        />
      </section>

      <section className="panel stack" aria-labelledby="events-heading">
        <div className="panel-head">
          <h2 id="events-heading">Failed Events</h2>
          <span className="muted">Orders that could not be delivered — retry or dismiss</span>
        </div>
        <DataTable
          columns={eventColumns}
          rows={eventRows}
          rowKey={(c) => c.conflictId}
          isLoading={isLoading}
          emptyMessage={all.length === 0 ? "No failed events." : "No failed events match this filter."}
          onRowClick={(c) => openConflict(c.conflictId)}
          pageSize={10}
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
                    onClick={() => assign.mutate({ conflictId: selected.conflictId })}
                  >
                    {selected.assignedTo ? `Claimed by ${selected.assignedTo}` : "Claim"}
                  </button>
                  {DELIVERY_REASON_CODES.has(selected.reasonCode) && (
                    <button
                      className="erp-btn erp-btn--secondary erp-btn--sm"
                      type="button"
                      disabled={retry.isPending}
                      onClick={() => retry.mutate({ orderId: selected.orderId }, { onSuccess: closeDrawer })}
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
