import { Fragment } from "react";
import {
  Badge,
  Button,
  EmptyState,
  Field,
  NavList,
  NavListGroup,
  NavListLink,
  Select,
  TextInput,
} from "@/components";
import type { SubsidiarySummary } from "@/data/subsidiaries/types";
import { oneOf } from "@/lib/ids";
import {
  companyText,
  GROUPINGS,
  groupByConnection,
  PAGE_SIZE,
  problemBadge,
  type ListFilters,
} from "./listing";
import { Pager, RowText, ToggleChip } from "./parts";
import styles from "./Subsidiaries.module.css";

const GROUPING_LABEL = { connection: "Connection", none: "None" } as const;

function Row({ s, current }: { s: SubsidiarySummary; current: boolean }) {
  // On the index route no row matches the URL, so the shown one is marked as current by hand.
  const currentProps = current ? ({ "aria-current": "page", "data-status": "active" } as const) : {};
  return (
    <NavListLink to="/setup/subsidiaries/$subsidiaryId" params={{ subsidiaryId: s.id }} {...currentProps}>
      <RowText
        name={s.name}
        sub={companyText(s.company)}
        badges={
          <>
            {s.status === "paused" && <Badge tone="neutral">Paused</Badge>}
            {s.problems.map((p) => {
              const b = problemBadge(p);
              return (
                <Badge key={p.kind} tone={b.tone}>
                  {b.label}
                </Badge>
              );
            })}
          </>
        }
      />
    </NavListLink>
  );
}

export function SubsidiaryList({
  visible,
  filters,
  onFilters,
  page,
  onPage,
  fallbackCurrentId,
}: {
  /** Already filtered and ordered. */
  visible: SubsidiarySummary[];
  filters: ListFilters;
  onFilters: (next: ListFilters) => void;
  page: number;
  onPage: (page: number) => void;
  /** The row to mark as current when the URL names none. */
  fallbackCurrentId: string | undefined;
}) {
  const shown = visible.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
  const rows = (items: SubsidiarySummary[]) =>
    items.map((s) => <Row key={s.id} s={s} current={s.id === fallbackCurrentId} />);
  const hasActiveFilters = filters.search !== "" || filters.needsSetup;

  return (
    <>
      <div className={styles.filters}>
        <TextInput
          aria-label="Search subsidiaries"
          placeholder="e.g. Meridian"
          value={filters.search}
          onChange={(e) => {
            onFilters({ ...filters, search: e.target.value });
          }}
        />
        <div className={styles.filterRow}>
          <Field label="Group by" inline>
            <Select
              value={filters.grouping}
              onChange={(e) => {
                onFilters({ ...filters, grouping: oneOf(GROUPINGS, e.target.value) ?? "connection" });
              }}
            >
              {GROUPINGS.map((g) => (
                <option key={g} value={g}>
                  {GROUPING_LABEL[g]}
                </option>
              ))}
            </Select>
          </Field>
          <ToggleChip
            pressed={filters.needsSetup}
            onToggle={() => {
              onFilters({ ...filters, needsSetup: !filters.needsSetup });
            }}
          >
            Needs setup
          </ToggleChip>
        </div>
      </div>
      {shown.length === 0 ? (
        <EmptyState
          heading="No subsidiaries match."
          action={
            hasActiveFilters && (
              <Button
                size="small"
                onClick={() => {
                  onFilters({ ...filters, search: "", needsSetup: false });
                }}
              >
                Clear filters
              </Button>
            )
          }
        >
          Try a different search or turn off a filter.
        </EmptyState>
      ) : (
        <NavList label="Subsidiaries">
          {filters.grouping === "none"
            ? rows(shown)
            : groupByConnection(shown).map((g) => (
                <Fragment key={g.connectionId}>
                  <NavListGroup>{g.connectionName}</NavListGroup>
                  {rows(g.items)}
                </Fragment>
              ))}
        </NavList>
      )}
      <Pager page={page} pageSize={PAGE_SIZE} total={visible.length} noun="subsidiaries" onPage={onPage} />
    </>
  );
}
