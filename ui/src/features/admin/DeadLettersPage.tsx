import { useState } from "react";

import {
  BurstTimelineChart,
  ClusterWorklist,
  formatAge,
  HealthCorrelationChart,
  parseBullets,
  SourceBreakdownChart,
  VerdictLegend,
  VERDICT_LABEL,
  VERDICT_TONE,
} from "../../components/DeadLetterCharts";
import { DataTable, type Column } from "../../components/DataTable";
import { Modal } from "../../components/Modal";
import { PageHeader } from "../../components/PageHeader";
import {
  useDeadLetterAiClusters,
  useDeadLetterClusters,
  useDeadLetterHistory,
  useDeadLetters,
  useIntegrationHealth,
  useIntegrationHealthSource,
  useInvestigateCluster,
  usePurgeDeadLetters,
  useResendDeadLetters,
} from "../../hooks/useAdmin";
import { useToast } from "../../components/Toast";
import type {
  ClusterVerdict,
  DeadLetter,
  DeadLetterActionOutcome,
  DeadLetterCluster,
  ResendPurgeRecord,
} from "../../api/queries/admin";

type TabKey = "clusters" | "all" | "history";
const TABS: { key: TabKey; label: string }[] = [
  { key: "clusters", label: "Clusters" },
  { key: "all", label: "All dead letters" },
  { key: "history", label: "Resend & purge history" },
];

interface PendingAction {
  kind: "resend" | "purge";
  ids: string[];
  verdictAtTime: ClusterVerdict | null;
  bulk: boolean;
}

function formatWhen(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/** "4 resent, 1 not found" — built from the per-id outcomes the mutation returns, since
 * a bulk action never fails or succeeds as a whole (see DeadLetterService.resend/purge). */
function summarize(outcomes: DeadLetterActionOutcome[], verb: "resent" | "purged"): string {
  const ok = outcomes.filter((o) => o.status === "RESENT" || o.status === "PURGED").length;
  const notFound = outcomes.filter((o) => o.status === "NOT_FOUND").length;
  const failed = outcomes.filter((o) => o.status === "FAILED").length;
  const parts = [`${ok} ${verb}`];
  if (notFound > 0) parts.push(`${notFound} no longer there`);
  if (failed > 0) parts.push(`${failed} failed`);
  return parts.join(", ");
}

/** An operator's view onto Service Bus dead letters: grouped by likely cause (Tab 1),
 * the raw list (Tab 2), and what's actually been done about them (Tab 3). */
export function DeadLettersPage() {
  const [tab, setTab] = useState<TabKey>("clusters");
  const [useAi, setUseAi] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [pending, setPending] = useState<PendingAction | null>(null);
  const [investigating, setInvestigating] = useState<DeadLetterCluster | null>(null);

  const { notify } = useToast();
  const deadLetters = useDeadLetters();
  const ruleClusters = useDeadLetterClusters();
  const aiClusters = useDeadLetterAiClusters(useAi);
  const history = useDeadLetterHistory();
  const health = useIntegrationHealth();
  const healthSource = useIntegrationHealthSource();
  const resend = useResendDeadLetters();
  const purge = usePurgeDeadLetters();
  const investigate = useInvestigateCluster();

  const activeClusters = useAi ? aiClusters.data : ruleClusters.data;

  const all = deadLetters.data ?? [];
  const oldestMs = all.length > 0 ? Date.now() - Math.min(...all.map((d) => new Date(d.deadLetteredAt).getTime())) : 0;

  function toggleSelected(id: string) {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function handleInvestigate(cluster: DeadLetterCluster) {
    setInvestigating(cluster);
    investigate.mutate({ ids: [...cluster.memberIds], label: cluster.label, verdict: cluster.verdict });
  }

  function runAction(action: PendingAction) {
    const mutation = action.kind === "resend" ? resend : purge;
    mutation.mutate(
      { ids: action.ids, verdictAtTime: action.verdictAtTime, bulk: action.bulk },
      {
        onSuccess: (outcomes) => {
          notify(summarize(outcomes, action.kind === "resend" ? "resent" : "purged"));
          setSelectedIds(new Set());
        },
        onError: (err) => notify((err as Error).message, "danger"),
      },
    );
    setPending(null);
  }

  const columns: Column<DeadLetter>[] = [
    {
      key: "select",
      header: (
        <input
          type="checkbox"
          aria-label="Select all visible"
          checked={all.length > 0 && selectedIds.size === all.length}
          onChange={(e) => setSelectedIds(e.target.checked ? new Set(all.map((d) => d.id)) : new Set())}
        />
      ),
      render: (d) => (
        <input
          type="checkbox"
          aria-label={`Select ${d.eventId}`}
          checked={selectedIds.has(d.id)}
          onChange={() => toggleSelected(d.id)}
          onClick={(e) => e.stopPropagation()}
        />
      ),
    },
    { key: "source", header: "Source", render: (d) => d.source, sortValue: (d) => d.source },
    { key: "eventType", header: "Event", render: (d) => d.eventType, sortValue: (d) => d.eventType },
    {
      key: "reason",
      header: "Reason",
      render: (d) => <span style={{ fontSize: 13 }}>{d.reason}</span>,
      sortValue: (d) => d.reason,
    },
    {
      key: "deliveryCount",
      header: "Attempts",
      align: "right",
      render: (d) => d.deliveryCount,
      sortValue: (d) => d.deliveryCount,
    },
    {
      key: "deadLetteredAt",
      header: "Dead-lettered",
      render: (d) => formatWhen(d.deadLetteredAt),
      sortValue: (d) => new Date(d.deadLetteredAt).getTime(),
    },
  ];

  const historyColumns: Column<ResendPurgeRecord>[] = [
    { key: "action", header: "Action", render: (r) => (
      <span className={`erp-badge erp-badge--${r.action === "PURGED" ? "danger" : "success"}`}>{r.action === "PURGED" ? "Purged" : "Resent"}</span>
    ), sortValue: (r) => r.action },
    { key: "source", header: "Source", render: (r) => r.source, sortValue: (r) => r.source },
    { key: "eventType", header: "Event", render: (r) => r.eventType, sortValue: (r) => r.eventType },
    {
      key: "verdict",
      header: "Verdict at the time",
      render: (r) => (r.verdictAtTime ? <span className={`erp-badge erp-badge--${VERDICT_TONE[r.verdictAtTime]}`}>{VERDICT_LABEL[r.verdictAtTime]}</span> : <span className="muted">—</span>),
      sortValue: (r) => r.verdictAtTime ?? "",
    },
    { key: "bulk", header: "Bulk", render: (r) => (r.bulk ? "Yes" : "No"), sortValue: (r) => (r.bulk ? 1 : 0) },
    { key: "performedBy", header: "By", render: (r) => r.performedBy, sortValue: (r) => r.performedBy },
    {
      key: "performedAt",
      header: "When",
      render: (r) => formatWhen(r.performedAt),
      sortValue: (r) => new Date(r.performedAt).getTime(),
    },
  ];

  const selectedCount = selectedIds.size;

  return (
    <>
      <PageHeader
        title="Dead letters"
        subtitle="Messages Service Bus gave up delivering. Grouped by likely cause so one fix can clear many at once."
      />

      <div className="statgrid">
        <div className="stat">
          <b>{all.length}</b>
          <span>Currently stuck</span>
        </div>
        <div className="stat">
          <b>{(ruleClusters.data ?? []).length}</b>
          <span>Distinct causes</span>
        </div>
        <div className="stat">
          <b>{(ruleClusters.data ?? []).filter((c) => c.verdict === "NEEDS_HUMAN").length}</b>
          <span>Need a person</span>
        </div>
        <div className="stat">
          <b>{all.length > 0 ? formatAge(oldestMs).replace(" ago", "") : "—"}</b>
          <span>Oldest open</span>
        </div>
      </div>

      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.key}
            role="tab"
            type="button"
            aria-selected={tab === t.key}
            className={`tab ${tab === t.key ? "is-active" : ""}`}
            onClick={() => setTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "clusters" && (
        <>
          <div className="split">
            <section className="panel stack" aria-labelledby="clusters-heading">
              <div className="panel-head">
                <h2 id="clusters-heading">Clusters, most urgent first</h2>
                <button
                  className="erp-btn erp-btn--ghost erp-btn--sm"
                  type="button"
                  onClick={() => setUseAi((v) => !v)}
                >
                  {useAi ? "Show exact-match grouping" : "Group by likely meaning (AI)"}
                </button>
              </div>
              <VerdictLegend />
              {useAi && aiClusters.isFetching && <p className="muted">Asking AI to group these by likely cause…</p>}
              {useAi &&
                !aiClusters.isFetching &&
                activeClusters &&
                activeClusters.length > 0 &&
                !activeClusters.some((c) => c.verdictSource === "AI") && (
                  <p className="muted">AI grouping unavailable right now; showing exact-match grouping instead.</p>
                )}
              {(ruleClusters.isLoading || (useAi && !activeClusters)) ? (
                <p className="muted">Loading…</p>
              ) : (activeClusters ?? []).length === 0 ? (
                <p className="muted">No dead letters right now.</p>
              ) : (
                <ClusterWorklist
                  clusters={activeClusters ?? []}
                  deadLetters={all}
                  onInvestigate={handleInvestigate}
                  onResend={(c) => setPending({ kind: "resend", ids: [...c.memberIds], verdictAtTime: c.verdict, bulk: true })}
                  onPurge={(c) => setPending({ kind: "purge", ids: [...c.memberIds], verdictAtTime: c.verdict, bulk: true })}
                />
              )}
            </section>

            <section className="panel stack" aria-labelledby="source-heading">
              <div className="panel-head">
                <h2 id="source-heading">By pipeline stage</h2>
              </div>
              <span className="muted">
                Each bar is one Service Bus subscription — the actual queue these fell out of (there's one topic for the
                whole platform, so that's never the useful split)
              </span>
              {deadLetters.isLoading ? (
                <p className="muted">Loading…</p>
              ) : (
                <SourceBreakdownChart deadLetters={all} clusters={ruleClusters.data ?? []} />
              )}
            </section>
          </div>

          <section className="panel stack" aria-labelledby="burst-heading">
            <div className="panel-head">
              <h2 id="burst-heading">Overall activity</h2>
              <span className="muted">All clusters together, over time</span>
            </div>
            {deadLetters.isLoading ? <p className="muted">Loading…</p> : <BurstTimelineChart deadLetters={all} clusters={ruleClusters.data ?? []} />}
          </section>

          <section className="panel stack" aria-labelledby="health-heading">
            <div className="panel-head">
              <h2 id="health-heading">API errors</h2>
              <span className="muted">Same time range, so a burst and a traffic spike line up</span>
            </div>
            {deadLetters.isLoading || health.isLoading || healthSource.isLoading ? (
              <p className="muted">Loading…</p>
            ) : (
              <HealthCorrelationChart deadLetters={all} healthPoints={health.data ?? []} sourceName={healthSource.data} />
            )}
          </section>
        </>
      )}

      {tab === "all" && (
        <section className="panel stack" aria-labelledby="all-heading">
          <div className="panel-head">
            <h2 id="all-heading">All dead letters</h2>
            {selectedCount > 0 && (
              <div className="actions">
                <span className="muted">{selectedCount} selected</span>
                <button
                  className="erp-btn erp-btn--secondary erp-btn--sm"
                  type="button"
                  onClick={() => setPending({ kind: "resend", ids: [...selectedIds], verdictAtTime: null, bulk: selectedCount > 1 })}
                >
                  Resend
                </button>
                <button
                  className="erp-btn erp-btn--danger erp-btn--sm"
                  type="button"
                  onClick={() => setPending({ kind: "purge", ids: [...selectedIds], verdictAtTime: null, bulk: selectedCount > 1 })}
                >
                  Purge
                </button>
              </div>
            )}
          </div>
          <DataTable
            columns={columns}
            rows={all}
            rowKey={(d) => d.id}
            isLoading={deadLetters.isLoading}
            emptyMessage="No dead letters. Nothing is stuck."
            pageSize={15}
          />
        </section>
      )}

      {tab === "history" && (
        <section className="panel stack" aria-labelledby="history-heading">
          <div className="panel-head">
            <h2 id="history-heading">Resend & purge history</h2>
            <span className="muted">Every action taken, and who took it</span>
          </div>
          <DataTable
            columns={historyColumns}
            rows={history.data ?? []}
            rowKey={(r) => r.recordId}
            isLoading={history.isLoading}
            emptyMessage="Nothing has been resent or purged yet."
            pageSize={15}
          />
        </section>
      )}

      <Modal
        open={pending !== null}
        onClose={() => setPending(null)}
        title={pending?.kind === "purge" ? "Purge permanently?" : "Resend now?"}
        footer={
          <div className="actions">
            <button className="erp-btn erp-btn--secondary" type="button" onClick={() => setPending(null)}>
              Cancel
            </button>
            <button
              className={pending?.kind === "purge" ? "erp-btn erp-btn--danger" : "erp-btn erp-btn--primary"}
              type="button"
              disabled={resend.isPending || purge.isPending}
              onClick={() => pending && runAction(pending)}
            >
              {pending?.kind === "purge" ? `Purge ${pending.ids.length}` : `Resend ${pending?.ids.length ?? 0}`}
            </button>
          </div>
        }
      >
        {pending?.kind === "purge" ? (
          <p>
            This discards <b>{pending.ids.length}</b> message{pending.ids.length === 1 ? "" : "s"} for good — they cannot be recovered
            afterwards, and they will not be redelivered.
          </p>
        ) : (
          <p>
            This redelivers <b>{pending?.ids.length}</b> message{pending?.ids.length === 1 ? "" : "s"} now.
          </p>
        )}
      </Modal>

      <Modal
        open={investigating !== null}
        onClose={() => setInvestigating(null)}
        title={investigating ? `Investigate: ${investigating.label}` : "Investigate"}
        footer={
          <div className="actions">
            <button className="erp-btn erp-btn--secondary" type="button" onClick={() => setInvestigating(null)}>
              Close
            </button>
          </div>
        }
      >
        {investigate.isPending ? (
          <p className="muted">Asking AI to investigate…</p>
        ) : investigate.data?.available ? (
          <ul className="dl-investigation-list">
            {parseBullets(investigate.data.explanation).map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        ) : (
          <p className="muted">AI investigation unavailable right now.</p>
        )}
      </Modal>
    </>
  );
}
