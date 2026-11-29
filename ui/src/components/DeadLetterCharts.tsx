import { useMemo } from "react";

import type { ClusterVerdict, DeadLetter, DeadLetterCluster, HealthPoint } from "../api/queries/admin";

/** Splits an AI answer into bullet lines for list rendering. Falls back to the whole
 * text as one item if the model didn't follow the "- " bullet format, so an off-format
 * answer still renders as something instead of disappearing. */
export function parseBullets(text: string): string[] {
  const lines = text
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l.length > 0)
    .map((l) => l.replace(/^[-*•]\s*/, ""));
  return lines.length > 0 ? lines : [text.trim()];
}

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

/** How urgently a cluster deserves attention: a verdict that needs a person always
 * outranks one that can self-heal via resend, which always outranks garbage waiting to
 * be purged — age and size only break ties within the same verdict. */
const VERDICT_URGENCY: Record<ClusterVerdict, number> = {
  NEEDS_HUMAN: 2,
  SAFE_TO_RESEND: 1,
  PURGE: 0,
};

export function formatAge(ms: number): string {
  const minutes = Math.max(0, Math.round(ms / 60_000));
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  const rem = minutes % 60;
  return rem === 0 ? `${hours}h ago` : `${hours}h ${rem}m ago`;
}

const TREND_BINS = 6;

interface ClusterTrend {
  direction: "growing" | "steady" | "settling";
  bins: number[];
  oldestMs: number;
}

/** Bins this cluster's own members from its oldest message through *now* (not through
 * its newest — same reasoning as the burst timeline: a cluster that stopped an hour ago
 * must visibly tail off, not look identical to one still arriving) and compares the
 * first half of that span to the second half to call it growing, steady, or settling. */
function clusterTrend(members: DeadLetter[], now: number): ClusterTrend {
  if (members.length === 0) return { direction: "steady", bins: [], oldestMs: 0 };
  const times = members.map((d) => new Date(d.deadLetteredAt).getTime());
  const min = Math.min(...times);
  const oldestMs = now - min;
  const widthMs = Math.max(1, oldestMs / TREND_BINS);
  const bins = new Array(TREND_BINS).fill(0) as number[];
  for (const t of times) {
    const idx = Math.min(TREND_BINS - 1, Math.floor((t - min) / widthMs));
    bins[idx] += 1;
  }
  const half = TREND_BINS / 2;
  const firstHalf = bins.slice(0, half).reduce((a, b) => a + b, 0);
  const secondHalf = bins.slice(half).reduce((a, b) => a + b, 0);
  const direction = secondHalf > firstHalf ? "growing" : secondHalf < firstHalf ? "settling" : "steady";
  return { direction, bins, oldestMs };
}

/** The primary, actionable view: one row per cluster ranked by urgency (not size), each
 * carrying its own count bar, age, and activity trend, with Resend/Purge right on the
 * row — no separate select-then-act step. */
export function ClusterWorklist({
  clusters,
  deadLetters,
  onInvestigate,
  onResend,
  onPurge,
}: {
  clusters: DeadLetterCluster[];
  deadLetters: DeadLetter[];
  onInvestigate: (cluster: DeadLetterCluster) => void;
  onResend: (cluster: DeadLetterCluster) => void;
  onPurge: (cluster: DeadLetterCluster) => void;
}) {
  const now = Date.now();
  const byId = useMemo(() => new Map(deadLetters.map((d) => [d.id, d])), [deadLetters]);

  const ranked = useMemo(
    () =>
      clusters
        .map((c) => {
          const members = c.memberIds.map((id) => byId.get(id)).filter((d): d is DeadLetter => d != null);
          const trend = clusterTrend(members, now);
          const score = VERDICT_URGENCY[c.verdict] * 1_000_000 + trend.oldestMs;
          const ordersAffected = new Set(members.map((d) => d.streamId)).size;
          const maxAttempts = members.length > 0 ? Math.max(...members.map((d) => d.deliveryCount)) : 0;
          return { cluster: c, trend, score, ordersAffected, maxAttempts };
        })
        .sort((a, b) => b.score - a.score),
    [clusters, byId, now],
  );

  return (
    <div className="stack" role="list" aria-label="Dead-letter clusters, most urgent first">
      {ranked.map(({ cluster: c, trend, ordersAffected, maxAttempts }) => (
        <div key={c.clusterId} role="listitem" className="dl-work-row">
          <div className="dl-work-row__head">
            <div className="dl-work-row__left">
              <span className={`erp-badge erp-badge--${VERDICT_TONE[c.verdict]}`}>{VERDICT_LABEL[c.verdict]}</span>
              <span className="dl-work-row__label">{c.label}</span>
              {c.verdictSource === "AI" && <span className="erp-badge erp-badge--neutral">AI</span>}
            </div>
            <div className="dl-work-row__right">
              <span className="dl-work-row__meta">
                {formatAge(trend.oldestMs)} · {trend.direction}
              </span>
              <button className="erp-btn erp-btn--ghost erp-btn--sm" type="button" onClick={() => onInvestigate(c)}>
                Investigate
              </button>
              <button className="erp-btn erp-btn--secondary erp-btn--sm" type="button" onClick={() => onResend(c)}>
                Resend
              </button>
              <button className="erp-btn erp-btn--danger erp-btn--sm" type="button" onClick={() => onPurge(c)}>
                Purge
              </button>
            </div>
          </div>
          <div className="dl-work-row__foot">
            <span className="dl-work-row__stat">
              <b>{c.memberIds.length}</b> {c.memberIds.length === 1 ? "message" : "messages"}
            </span>
            <span className="dl-work-row__stat">
              <b>{ordersAffected}</b> {ordersAffected === 1 ? "order" : "orders"} affected
            </span>
            <span className="dl-work-row__stat">
              up to <b>{maxAttempts}</b> delivery {maxAttempts === 1 ? "attempt" : "attempts"} already
            </span>
          </div>
        </div>
      ))}
    </div>
  );
}

function buildVerdictMap(clusters: DeadLetterCluster[]): Map<string, ClusterVerdict> {
  const map = new Map<string, ClusterVerdict>();
  for (const c of clusters) for (const id of c.memberIds) map.set(id, c.verdict);
  return map;
}

/** What each subscription is actually for, so a bare queue name turns into something an
 * operator can act on without having read the architecture doc. Matches the real
 * Service Bus topology (infra/azure/locals.tf) — there's exactly one topic, so these
 * subscriptions are the only "which queue" dimension worth showing at all. */
const SOURCE_HINTS: Record<string, string> = {
  "order-processing": "Likely an order-processing bug, not an external outage.",
  "order-delivery": "Likely the ERP connection itself is down or timing out.",
  "order-fulfillment": "Likely a malformed shipment/invoice payload from the ERP.",
  projections: "Likely a read-model bug — matches a specific code fix, not an outage.",
  "webhook-dispatch": "Likely a reseller's webhook endpoint is down or misconfigured.",
};

/** Which pipeline stage is actually generating the failures, split by verdict so volume
 * and real trouble aren't confused — a source with many "safe to resend" messages is
 * noise, one with a few "needs human" messages is the actual fire. Length-encoded, same
 * stacking as the burst timeline; the legend above already covers verdict color. */
export function SourceBreakdownChart({
  deadLetters,
  clusters,
}: {
  deadLetters: DeadLetter[];
  clusters: DeadLetterCluster[];
}) {
  const verdictById = useMemo(() => buildVerdictMap(clusters), [clusters]);
  const rows = useMemo(() => {
    const bySource = new Map<string, Record<ClusterVerdict, number>>();
    for (const d of deadLetters) {
      const verdict = verdictById.get(d.id) ?? "NEEDS_HUMAN";
      const counts = bySource.get(d.source) ?? emptyCounts();
      counts[verdict] += 1;
      bySource.set(d.source, counts);
    }
    return [...bySource.entries()]
      .map(([source, counts]) => ({
        source,
        counts,
        total: counts.SAFE_TO_RESEND + counts.NEEDS_HUMAN + counts.PURGE,
      }))
      .sort((a, b) => b.total - a.total);
  }, [deadLetters, verdictById]);
  if (rows.length === 0) return <p className="muted">No dead letters to plot.</p>;

  const max = Math.max(1, ...rows.map((r) => r.total));
  return (
    <div className="stack" role="list" aria-label="Dead letters by source, split by verdict">
      {rows.map(({ source, counts, total }) => (
        <div key={source} role="listitem" className="dl-bar-row" style={{ cursor: "default" }}>
          <div className="dl-bar-row__head">
            <span className="dl-bar-row__label">{source}</span>
          </div>
          {SOURCE_HINTS[source] && <p className="dl-source-hint">{SOURCE_HINTS[source]}</p>}
          <div className="dl-bar-track">
            {VERDICT_ORDER.filter((v) => counts[v] > 0).map((v) => (
              <div
                key={v}
                className="dl-bar-fill"
                title={`${VERDICT_LABEL[v]}: ${counts[v]}`}
                style={{ width: `${Math.max(4, Math.round((counts[v] / max) * 100))}%`, background: VERDICT_COLOR_VAR[v] }}
              />
            ))}
          </div>
          <span className="dl-bar-value">
            {total} {total === 1 ? "message" : "messages"}
          </span>
        </div>
      ))}
    </div>
  );
}

const BUCKET_MINUTES = [5, 10, 15, 30, 60, 120, 240];
const TARGET_BUCKETS = 10;

/** A fixed-width, locale-independent clock label ("1:50p") — short enough that adjacent
 * columns never collide, unlike `toLocaleTimeString`, whose width varies by locale and
 * can run to "01:50 PM" or longer. */
function formatClock(ms: number): string {
  const d = new Date(ms);
  const h24 = d.getHours();
  const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
  const minutes = d.getMinutes().toString().padStart(2, "0");
  return `${h12}:${minutes}${h24 < 12 ? "a" : "p"}`;
}

interface Bucket {
  startMs: number;
  counts: Record<ClusterVerdict, number>;
}

function emptyCounts(): Record<ClusterVerdict, number> {
  return { SAFE_TO_RESEND: 0, NEEDS_HUMAN: 0, PURGE: 0 };
}

interface BucketEdges {
  firstBucketStart: number;
  lastBucketStart: number;
  widthMs: number;
}

/** The smallest of the fixed widths above that keeps the whole range under ~10 bars -
 * shared by every chart on this page that plots time, so independent series (dead
 * letters, Azure Monitor error counts) land on the same bucket edges and read as one
 * aligned small-multiples pair, not two charts that happen to be stacked. */
function computeBucketEdges(times: number[], now: number): BucketEdges | null {
  if (times.length === 0) return null;
  const min = Math.min(...times);
  const spanMinutes = Math.max(1, (now - min) / 60_000);
  const widthMinutes = BUCKET_MINUTES.find((w) => spanMinutes / w <= TARGET_BUCKETS) ?? BUCKET_MINUTES.at(-1)!;
  const widthMs = widthMinutes * 60_000;
  return {
    firstBucketStart: Math.floor(min / widthMs) * widthMs,
    lastBucketStart: Math.floor(now / widthMs) * widthMs,
    widthMs,
  };
}

/** Buckets run from the oldest dead letter through *now*, not through the newest one -
 * a burst that ended an hour ago must visibly tail off into empty buckets, not stop
 * drawing right where the data stops (which would look identical to a burst still in
 * progress). */
function bucketByTime(deadLetters: DeadLetter[], now: number, verdictOf: (id: string) => ClusterVerdict): Bucket[] {
  const edges = computeBucketEdges(deadLetters.map((d) => new Date(d.deadLetteredAt).getTime()), now);
  if (!edges) return [];
  const { firstBucketStart, lastBucketStart, widthMs } = edges;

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

interface ErrorBucket {
  startMs: number;
  errorCount: number;
  totalCount: number;
}

function bucketErrorCounts(points: HealthPoint[], edges: BucketEdges): ErrorBucket[] {
  const { firstBucketStart, lastBucketStart, widthMs } = edges;
  const buckets = new Map<number, { errorCount: number; totalCount: number }>();
  for (let startMs = firstBucketStart; startMs <= lastBucketStart; startMs += widthMs) {
    buckets.set(startMs, { errorCount: 0, totalCount: 0 });
  }
  for (const p of points) {
    const t = new Date(p.timestamp).getTime();
    if (t < firstBucketStart) continue;
    const startMs = firstBucketStart + Math.floor((t - firstBucketStart) / widthMs) * widthMs;
    const bucket = buckets.get(startMs);
    if (bucket) {
      bucket.errorCount += p.errorCount;
      bucket.totalCount += p.totalCount;
    }
  }
  return [...buckets.entries()]
    .map(([startMs, b]) => ({ startMs, ...b }))
    .sort((a, b) => a.startMs - b.startMs);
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
  const verdictById = useMemo(() => buildVerdictMap(clusters), [clusters]);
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
              <span className="dl-timeline__label">{formatClock(b.startMs)}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** API error count over the same window, binned to the exact same bucket edges as
 * `BurstTimelineChart` above it — a second, smaller chart (own scale, own color, never
 * a second y-axis on the same chart) that reads as a paired small-multiple, so a burst
 * and a concurrent API error spike are visually lined up, not left for the reader to
 * mentally overlay two independently-scaled timelines.
 *
 * Leads with one aggregate stat (errors / requests / rate), not a per-bucket percentage
 * — a 10-minute bucket can have only a handful of requests, where "2 of 5" reads as a
 * 40% crisis that's really sampling noise. The bars stay raw counts; the rate is judged
 * over the whole window, where the sample is big enough to mean something. */
export function HealthCorrelationChart({
  deadLetters,
  healthPoints,
  sourceName,
}: {
  deadLetters: DeadLetter[];
  healthPoints: HealthPoint[];
  sourceName?: string;
}) {
  const now = Date.now();
  const edges = useMemo(
    () => computeBucketEdges(deadLetters.map((d) => new Date(d.deadLetteredAt).getTime()), now),
    [deadLetters, now],
  );
  if (!edges) return <p className="muted">No dead letters to correlate against.</p>;
  if (healthPoints.length === 0) return <p className="muted">No Azure Monitor signal available.</p>;

  const buckets = bucketErrorCounts(healthPoints, edges);
  const totalErrors = healthPoints.reduce((sum, p) => sum + p.errorCount, 0);
  const totalRequests = healthPoints.reduce((sum, p) => sum + p.totalCount, 0);
  const rate = totalRequests > 0 ? Math.round((100 * totalErrors) / totalRequests) : 0;
  const max = Math.max(1, ...buckets.map((b) => b.errorCount));
  const chartHeight = 56;

  return (
    <div className="stack">
      <p className="dl-work-row__stat" style={{ margin: 0, whiteSpace: "normal" }}>
        <b>{totalErrors}</b> error{totalErrors === 1 ? "" : "s"} of <b>{totalRequests}</b> requests in the last 4h
        {" · "}
        <b>{rate}%</b> error rate
      </p>
      <div className="dl-timeline dl-timeline--sm" role="img" aria-label="API error count over the same time range">
        {buckets.map((b) => (
          <div key={b.startMs} className="dl-timeline__col">
            <span
              className="dl-timeline__value"
              title={b.totalCount > 0 ? `${b.errorCount} of ${b.totalCount} requests` : "no requests"}
            >
              {b.errorCount}
            </span>
            <div className="dl-timeline__stack" style={{ height: chartHeight }}>
              <div style={{ height: `${(b.errorCount / max) * 100}%`, background: "var(--accent)", borderRadius: "4px 4px 0 0" }} />
            </div>
            <span className="dl-timeline__label">{formatClock(b.startMs)}</span>
          </div>
        ))}
      </div>
      {sourceName && <p className="dl-source-hint" style={{ margin: 0 }}>Source: {sourceName}</p>}
    </div>
  );
}
