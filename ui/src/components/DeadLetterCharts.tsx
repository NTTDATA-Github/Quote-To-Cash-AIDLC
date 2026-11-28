import { useMemo } from "react";

import type { ClusterVerdict, DeadLetter, DeadLetterCluster } from "../api/queries/admin";

export const VERDICT_LABEL: Record<ClusterVerdict, string> = {
  SAFE_TO_RESEND: "Safe to resend",
  NEEDS_HUMAN: "Needs human",
  PURGE: "Purge",
};
export const VERDICT_TONE: Record<ClusterVerdict, "success" | "warning" | "danger"> = {
  SAFE_TO_RESEND: "success",
  NEEDS_HUMAN: "warning",
  PURGE: "danger",
};
const VERDICT_COLOR_VAR: Record<ClusterVerdict, string> = {
  SAFE_TO_RESEND: "var(--status-success-fg)",
  NEEDS_HUMAN: "var(--status-warning-fg)",
  PURGE: "var(--status-danger-fg)",
};
const VERDICT_ORDER: ClusterVerdict[] = ["NEEDS_HUMAN", "SAFE_TO_RESEND", "PURGE"];

/** The three verdicts and what their color means — always shown with the charts below,
 * since color alone is never the only way to tell them apart (each bar also carries a
 * text badge). */
export function VerdictLegend() {
  return (
    <div className="dl-legend">
      {VERDICT_ORDER.map((v) => (
        <span key={v} className="dl-legend__item">
          <i className="dl-legend__swatch" aria-hidden="true" style={{ background: VERDICT_COLOR_VAR[v] }} />
          {VERDICT_LABEL[v]}
        </span>
      ))}
    </div>
  );
}

/** One horizontal bar per cluster, biggest first, length proportional to member count —
 * a length encoding reads precisely where a bubble chart's area would only read
 * approximately, and precision is what matters when deciding what to bulk-resend. Every
 * value is a permanent label beside its bar, not something hidden behind hover. */
export function ClusterBarChart({
  clusters,
  selectedId,
  onSelect,
}: {
  clusters: DeadLetterCluster[];
  selectedId: string | null;
  onSelect: (cluster: DeadLetterCluster) => void;
}) {
  const max = Math.max(1, ...clusters.map((c) => c.memberIds.length));
  return (
    <div className="stack" role="list" aria-label="Dead-letter clusters by size">
      {clusters.map((c) => {
        const pct = Math.max(4, Math.round((c.memberIds.length / max) * 100));
        const active = selectedId === c.clusterId;
        return (
          <div key={c.clusterId} role="listitem">
            <button
              type="button"
              className="dl-bar-row"
              aria-pressed={active}
              style={active ? { borderColor: "var(--brand)", boxShadow: "inset 0 0 0 1px var(--brand)" } : undefined}
              onClick={() => onSelect(c)}
            >
              <div className="dl-bar-row__head">
                <span className="dl-bar-row__label">{c.label}</span>
                <span className={`erp-badge erp-badge--${VERDICT_TONE[c.verdict]}`}>{VERDICT_LABEL[c.verdict]}</span>
                {c.verdictSource === "AI" && <span className="erp-badge erp-badge--neutral">AI</span>}
              </div>
              <div className="dl-bar-track">
                <div className="dl-bar-fill" style={{ width: `${pct}%`, background: VERDICT_COLOR_VAR[c.verdict] }} />
              </div>
              <span className="dl-bar-value">
                {c.memberIds.length} {c.memberIds.length === 1 ? "message" : "messages"}
              </span>
            </button>
          </div>
        );
      })}
    </div>
  );
}

const BUCKET_MINUTES = [5, 10, 15, 30, 60, 120, 240];
const TARGET_BUCKETS = 10;

interface Bucket {
  startMs: number;
  counts: Record<ClusterVerdict, number>;
}

/** Buckets dead letters by `deadLetteredAt`, in the smallest of the fixed widths above
 * that keeps the whole range under ~10 bars — so bucket edges land on round
 * minutes instead of an arbitrary fraction of the observed span. */
function emptyCounts(): Record<ClusterVerdict, number> {
  return { SAFE_TO_RESEND: 0, NEEDS_HUMAN: 0, PURGE: 0 };
}

/** Buckets run from the oldest dead letter through *now*, not through the newest one -
 * a burst that ended an hour ago must visibly tail off into empty buckets, not stop
 * drawing right where the data stops (which would look identical to a burst still in
 * progress). */
function bucketByTime(deadLetters: DeadLetter[], now: number, verdictOf: (id: string) => ClusterVerdict): Bucket[] {
  if (deadLetters.length === 0) return [];
  const times = deadLetters.map((d) => new Date(d.deadLetteredAt).getTime());
  const min = Math.min(...times);
  const spanMinutes = Math.max(1, (now - min) / 60_000);
  const widthMinutes = BUCKET_MINUTES.find((w) => spanMinutes / w <= TARGET_BUCKETS) ?? BUCKET_MINUTES.at(-1)!;
  const widthMs = widthMinutes * 60_000;
  const firstBucketStart = Math.floor(min / widthMs) * widthMs;
  const lastBucketStart = Math.floor(now / widthMs) * widthMs;

  const buckets = new Map<number, Bucket>();
  for (let startMs = firstBucketStart; startMs <= lastBucketStart; startMs += widthMs) {
    buckets.set(startMs, { startMs, counts: emptyCounts() });
  }
  for (const dl of deadLetters) {
    const t = new Date(dl.deadLetteredAt).getTime();
    const startMs = firstBucketStart + Math.floor((t - firstBucketStart) / widthMs) * widthMs;
    buckets.get(startMs)!.counts[verdictOf(dl.id)] += 1;
  }
  return [...buckets.values()].sort((a, b) => a.startMs - b.startMs);
}

/** Dead letters over time, stacked by verdict — shows at a glance whether a burst is
 * still growing (bars climbing toward now) or already over (tailing off), and whether
 * it's the safe-to-resend kind or the kind that needs a person. */
export function BurstTimelineChart({
  deadLetters,
  clusters,
}: {
  deadLetters: DeadLetter[];
  clusters: DeadLetterCluster[];
}) {
  const verdictById = useMemo(() => {
    const map = new Map<string, ClusterVerdict>();
    for (const c of clusters) for (const id of c.memberIds) map.set(id, c.verdict);
    return map;
  }, [clusters]);
  const verdictOf = (id: string): ClusterVerdict => verdictById.get(id) ?? "NEEDS_HUMAN";

  const now = Date.now();
  const buckets = useMemo(() => bucketByTime(deadLetters, now, verdictOf), [deadLetters, now, verdictById]);
  if (buckets.length === 0) return <p className="muted">No dead letters to plot.</p>;

  const maxTotal = Math.max(1, ...buckets.map((b) => b.counts.SAFE_TO_RESEND + b.counts.NEEDS_HUMAN + b.counts.PURGE));
  const chartHeight = 140;

  return (
    <div className="stack">
      <VerdictLegend />
      <div className="dl-timeline" role="img" aria-label="Count of dead letters over time, split by verdict">
        {buckets.map((b) => {
          const total = b.counts.SAFE_TO_RESEND + b.counts.NEEDS_HUMAN + b.counts.PURGE;
          return (
            <div key={b.startMs} className="dl-timeline__col">
              <span className="dl-timeline__value">{total}</span>
              <div className="dl-timeline__stack" style={{ height: chartHeight }}>
                {VERDICT_ORDER.filter((v) => b.counts[v] > 0).map((v, i, arr) => (
                  <div
                    key={v}
                    title={`${VERDICT_LABEL[v]}: ${b.counts[v]}`}
                    style={{
                      height: `${(b.counts[v] / maxTotal) * 100}%`,
                      background: VERDICT_COLOR_VAR[v],
                      borderRadius: i === arr.length - 1 ? "4px 4px 0 0" : 0,
                    }}
                  />
                ))}
              </div>
              <span className="dl-timeline__label">
                {new Date(b.startMs).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
