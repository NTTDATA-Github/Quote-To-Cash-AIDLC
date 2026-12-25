import { useQuery } from "@tanstack/react-query";
import { getRouteApi, Link } from "@tanstack/react-router";
import { clsx } from "clsx";
import { CircleX } from "lucide-react";
import { useId, useState } from "react";
import {
  Badge,
  Button,
  Caption,
  EmptyState,
  Page,
  PageHeader,
  QueryState,
  Segmented,
  Table,
  TableSkeleton,
} from "@/components";
import { conflictQueries } from "@/data/conflicts/queries";
import type { ConflictBoard, ConflictGroup, ConnectionIncident } from "@/data/conflicts/types";
import { oneOf } from "@/lib/ids";
import {
  describeDue,
  everyOrder,
  filterGroups,
  pickSelected,
  SEVERITY,
  summarize,
  TYPE_LABEL,
} from "./board";
import styles from "./Conflicts.module.css";
import { GroupDetail } from "./GroupDetail";
import {
  CONFLICT_TYPES,
  CONFLICT_VIEWS,
  OWNER_FILTERS,
  STATE_FILTERS,
  type ConflictsSearch,
  type ConflictView,
} from "./search";

const route = getRouteApi("/conflicts");
const PAGE_SIZE = 25;
const ALL = "";

function IncidentBanner({ incident }: { incident: ConnectionIncident }) {
  return (
    <div role="alert" className={styles.incident}>
      <span className={styles.incidentTitle}>
        <CircleX aria-hidden="true" size={16} className={styles.incidentIcon} />
        {incident.connection.name} can't sign in.
      </span>
      <span className={styles.incidentText}>
        {incident.waitingOrders} orders are waiting, none lost. They aren't listed here because they need one
        fix, not {incident.waitingOrders} decisions.
      </span>
      <Link
        to="/setup/connections/$connectionId"
        params={{ connectionId: incident.connection.id }}
        className={styles.incidentLink}
      >
        Fix sign-in
      </Link>
    </div>
  );
}

function Filters({
  search,
  board,
  onChange,
}: {
  search: ConflictsSearch;
  board: ConflictBoard;
  onChange: (patch: Partial<ConflictsSearch>) => void;
}) {
  const [q, setQ] = useState(search.q ?? "");
  const subsidiaries = [...new Map(board.groups.map((g) => [g.subsidiary.id, g.subsidiary.name])).entries()];

  return (
    <div className={styles.filters}>
      <input
        type="search"
        className={styles.search}
        aria-label="Search conflicts"
        placeholder="e.g. PO-48202, ANVIL, Summit"
        value={q}
        maxLength={100}
        onChange={(e) => {
          setQ(e.target.value);
          onChange({ q: e.target.value.trim() || undefined });
        }}
      />
      <label className={styles.inlineField}>
        <Caption>Type</Caption>
        <select
          className={styles.bareSelect}
          aria-label="Type"
          value={search.type ?? ALL}
          onChange={(e) => {
            onChange({ type: oneOf(CONFLICT_TYPES, e.target.value) });
          }}
        >
          <option value={ALL}>All types</option>
          {CONFLICT_TYPES.map((t) => (
            <option key={t} value={t}>
              {TYPE_LABEL[t]}
            </option>
          ))}
        </select>
      </label>
      <label className={styles.inlineField}>
        <Caption>Subsidiary</Caption>
        <select
          className={styles.bareSelect}
          aria-label="Subsidiary"
          value={search.subsidiary ?? ALL}
          onChange={(e) => {
            onChange({ subsidiary: e.target.value === ALL ? undefined : e.target.value });
          }}
        >
          <option value={ALL}>Any</option>
          {subsidiaries.map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <label className={styles.inlineField}>
        <Caption>Assigned</Caption>
        <select
          className={styles.bareSelect}
          aria-label="Assigned"
          value={search.owner ?? "anyone"}
          onChange={(e) => {
            const owner = oneOf(OWNER_FILTERS, e.target.value);
            onChange({ owner: owner === "anyone" ? undefined : owner });
          }}
        >
          <option value="anyone">Anyone</option>
          <option value="me">Me</option>
          <option value="unassigned">Unassigned</option>
        </select>
      </label>
      <label className={styles.inlineField}>
        <Caption>Status</Caption>
        <select
          className={styles.bareSelect}
          aria-label="Status"
          value={search.state ?? "open"}
          onChange={(e) => {
            onChange({ state: oneOf(STATE_FILTERS, e.target.value) === "resolved" ? "resolved" : undefined });
          }}
        >
          <option value="open">Open and in review</option>
          <option value="resolved">Resolved</option>
        </select>
      </label>
      <div className={styles.view}>
        <Segmented<ConflictView>
          label="View"
          size="small"
          options={[
            { value: "grouped", label: "Grouped by cause" },
            { value: "every", label: "Every order" },
          ]}
          value={search.view ?? "grouped"}
          onChange={(v) => {
            onChange({ view: oneOf(CONFLICT_VIEWS, v) === "every" ? "every" : undefined });
          }}
        />
      </div>
    </div>
  );
}

function ClearFiltersEmptyState({ onClear }: { onClear: (() => void) | undefined }) {
  return (
    <EmptyState
      heading="No conflicts match these filters."
      action={
        onClear && (
          <Button size="small" onClick={onClear}>
            Clear filters
          </Button>
        )
      }
    >
      Try a different type, subsidiary, or assignee.
    </EmptyState>
  );
}

function CauseList({
  groups,
  board,
  selectedId,
  onSelect,
  onClearFilters,
}: {
  groups: ConflictGroup[];
  board: ConflictBoard;
  selectedId: string | undefined;
  onSelect: (id: string) => void;
  onClearFilters: (() => void) | undefined;
}) {
  const headingId = useId();
  const summary = summarize(groups, board.asOf);
  const shown = groups.slice(0, PAGE_SIZE);

  return (
    <section className={styles.causes} aria-labelledby={headingId}>
      <div className={styles.causesHead}>
        <h2 id={headingId} className={styles.causesTitle}>
          {summary.title}
        </h2>
        <Caption>{summary.detail}</Caption>
      </div>
      <div className={styles.causeHeader} aria-hidden="true">
        <span>Problem</span>
        <span>Orders</span>
        <span>Severity</span>
        <span>Due</span>
        <span>Owner</span>
      </div>
      {shown.length === 0 ? (
        <ClearFiltersEmptyState onClear={onClearFilters} />
      ) : (
        <ul className={styles.causeList} aria-label="Causes">
          {shown.map((g) => {
            const due = describeDue(g.dueAt, board.asOf);
            const severity = SEVERITY[g.severity];
            return (
              <li key={g.id}>
                <button
                  type="button"
                  className={styles.causeRow}
                  aria-current={g.id === selectedId}
                  onClick={() => {
                    onSelect(g.id);
                  }}
                >
                  <span className={styles.problem}>
                    <span className={styles.problemTitle}>
                      {g.title}
                      {g.aiHint && <span className={styles.aiTag}>AI hint</span>}
                    </span>
                    <Caption>{g.subsidiary.name}</Caption>
                  </span>
                  <code className={styles.orderCount}>{g.orderCount}</code>
                  <span className={styles.severity}>
                    <Badge tone={severity.tone}>{severity.label}</Badge>
                  </span>
                  <span className={clsx(styles.due, due.overdue && styles.overdue)}>{due.text}</span>
                  <span className={styles.owner}>{g.owner ?? "Unassigned"}</span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
      <div className={styles.causesFoot}>
        <Caption>
          {groups.length === 0
            ? "0 causes"
            : `1–${String(shown.length)} of ${String(groups.length)} causes · ${String(PAGE_SIZE)} per page`}
        </Caption>
      </div>
    </section>
  );
}

function EveryOrder({
  groups,
  board,
  onClearFilters,
}: {
  groups: ConflictGroup[];
  board: ConflictBoard;
  onClearFilters: (() => void) | undefined;
}) {
  const rows = everyOrder(groups);
  const total = groups.reduce((n, g) => n + g.orderCount, 0);
  const headingId = useId();
  return (
    <section className={styles.causes} aria-labelledby={headingId}>
      <div className={styles.causesHead}>
        <h2 id={headingId} className={styles.causesTitle}>
          Every order
        </h2>
        <Caption>
          Showing {rows.length} of {total} orders · sorted by due time
        </Caption>
      </div>
      {rows.length === 0 ? (
        <ClearFiltersEmptyState onClear={onClearFilters} />
      ) : (
        <Table
          label="Orders with a conflict"
          headers={["Order", "Reseller", "Problem", "Severity", "Due", "Owner"]}
        >
          {rows.map((r) => {
            const due = describeDue(r.group.dueAt, board.asOf);
            const severity = SEVERITY[r.group.severity];
            return (
              <tr key={r.orderId}>
                <td>
                  <Link to="/orders/$orderId" params={{ orderId: r.orderId }} className={styles.mono}>
                    {r.number}
                  </Link>
                </td>
                <td>{r.resellerName}</td>
                <td>{r.group.title}</td>
                <td>
                  <Badge tone={severity.tone}>{severity.label}</Badge>
                </td>
                <td className={clsx(styles.due, due.overdue && styles.overdue)}>{due.text}</td>
                <td>{r.group.owner ?? "Unassigned"}</td>
              </tr>
            );
          })}
        </Table>
      )}
    </section>
  );
}

const SEARCH_FILTER_KEYS = ["q", "type", "subsidiary", "owner", "state"] as const;

function Board({ board }: { board: ConflictBoard }) {
  const search = route.useSearch();
  const navigate = route.useNavigate();
  const groups = filterGroups(board.groups, search, board.me);
  const selected = pickSelected(board.groups, groups, search.group);

  const update = (patch: Partial<ConflictsSearch>) => {
    void navigate({ search: { ...search, ...patch }, replace: true });
  };

  const hasActiveFilters = SEARCH_FILTER_KEYS.some((key) => search[key] !== undefined);
  const clearFilters = hasActiveFilters
    ? () => {
        update({ q: undefined, type: undefined, subsidiary: undefined, owner: undefined, state: undefined });
      }
    : undefined;

  return (
    <>
      {board.incidents.map((i) => (
        <IncidentBanner key={i.connection.id} incident={i} />
      ))}
      <Filters search={search} board={board} onChange={update} />
      <div className={styles.layout}>
        <div className={styles.main}>
          {search.view === "every" ? (
            <EveryOrder groups={groups} board={board} onClearFilters={clearFilters} />
          ) : (
            <CauseList
              groups={groups}
              board={board}
              selectedId={selected?.id}
              onSelect={(group) => {
                update({ group });
              }}
              onClearFilters={clearFilters}
            />
          )}
        </div>
        {selected && (
          <GroupDetail
            key={selected.id}
            group={selected}
            me={board.me}
            onDecided={() => {
              update({ group: selected.id });
            }}
          />
        )}
      </div>
    </>
  );
}

export function ConflictsPage() {
  const board = useQuery(conflictQueries.board());
  return (
    <Page>
      <PageHeader
        title="Conflicts"
        description="Orders the ERP refused or that need a decision. Repeated problems are grouped, so you fix each cause once."
      />
      <QueryState
        query={board}
        skeleton={
          <Table label="Loading conflicts" headers={["Problem", "Orders", "Severity", "Due", "Owner"]}>
            <TableSkeleton columns={5} />
          </Table>
        }
      >
        {(b) => <Board board={b} />}
      </QueryState>
    </Page>
  );
}
