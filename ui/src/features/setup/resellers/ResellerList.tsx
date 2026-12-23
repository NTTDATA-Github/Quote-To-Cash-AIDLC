import { Badge, NavList, NavListLink, TextInput } from "@/components";
import type { ResellerSummary } from "@/data/resellers/types";
import { plural } from "@/lib/format";
import { PAGE_SIZE } from "../subsidiaries/listing";
import { Pager, RowText, ToggleChip } from "../subsidiaries/parts";
import styles from "./Resellers.module.css";
import { problemBadge, type ResellerFilters } from "./wording";

export function ResellerBadges({ r }: { r: ResellerSummary }) {
  return (
    <>
      {r.status === "paused" && <Badge tone="neutral">Orders paused</Badge>}
      {r.problems.map((p) => {
        const b = problemBadge(p);
        return (
          <Badge key={p.kind} tone={b.tone}>
            {b.label}
          </Badge>
        );
      })}
    </>
  );
}

export function ResellerList({
  visible,
  filters,
  onFilters,
  page,
  onPage,
  fallbackCurrentId,
}: {
  visible: ResellerSummary[];
  filters: ResellerFilters;
  onFilters: (next: ResellerFilters) => void;
  page: number;
  onPage: (page: number) => void;
  fallbackCurrentId: string | undefined;
}) {
  const shown = visible.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
  return (
    <>
      <div className={styles.filters}>
        <TextInput
          aria-label="Search resellers"
          placeholder="e.g. Summit"
          value={filters.search}
          onChange={(e) => {
            onFilters({ ...filters, search: e.target.value });
          }}
        />
        <div className={styles.filterRow}>
          <ToggleChip
            pressed={filters.hasProblem}
            onToggle={() => {
              onFilters({ ...filters, hasProblem: !filters.hasProblem });
            }}
          >
            Has a problem
          </ToggleChip>
          <ToggleChip
            pressed={filters.setupMissing}
            onToggle={() => {
              onFilters({ ...filters, setupMissing: !filters.setupMissing });
            }}
          >
            Setup missing
          </ToggleChip>
        </div>
      </div>
      {shown.length === 0 ? (
        <p className={styles.empty}>No resellers match.</p>
      ) : (
        <NavList label="Resellers">
          {shown.map((r) => {
            // On the index route no row matches the URL, so the shown one is marked as current by hand.
            const currentProps =
              r.id === fallbackCurrentId
                ? ({ "aria-current": "page", "data-status": "active" } as const)
                : {};
            return (
              <NavListLink
                key={r.id}
                to="/setup/resellers/$resellerId"
                params={{ resellerId: r.id }}
                {...currentProps}
              >
                <RowText
                  name={r.name}
                  sub={`${r.id} · ${plural(r.subsidiaryCount, "subsidiary", "subsidiaries")}`}
                  badges={<ResellerBadges r={r} />}
                />
              </NavListLink>
            );
          })}
        </NavList>
      )}
      <Pager page={page} pageSize={PAGE_SIZE} total={visible.length} noun="resellers" onPage={onPage} />
    </>
  );
}
