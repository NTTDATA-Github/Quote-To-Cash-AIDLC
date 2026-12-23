import { useState } from "react";
import { Badge, Button, Caption, NavList, NavListGroup, NavListLink, TextInput } from "@/components";
import type { ConnectionSummary } from "@/data/connections/types";
import type { Id } from "@/data/types";
import { HEALTH } from "@/lib/health";
import styles from "./Connections.module.css";
import { groupByType, listSubLabel } from "./wording";

const PAGE_SIZE = 10;

/** Marks a row as current when the URL doesn't name a connection, on the index page. */
const MARKED = { "data-status": "active", "aria-current": "page" } as const;

export function ConnectionList({ items, markedId }: { items: ConnectionSummary[]; markedId?: Id }) {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const term = search.trim().toLowerCase();
  const matching = term
    ? items.filter((c) => `${c.name} ${c.typeName}`.toLowerCase().includes(term))
    : items;
  const pages = Math.max(1, Math.ceil(matching.length / PAGE_SIZE));
  const current = Math.min(page, pages - 1);
  const shown = matching.slice(current * PAGE_SIZE, (current + 1) * PAGE_SIZE);
  const from = current * PAGE_SIZE + 1;
  const to = current * PAGE_SIZE + shown.length;

  return (
    <aside className={styles.list}>
      <TextInput
        aria-label="Search connections"
        placeholder="e.g. NetSuite"
        type="search"
        value={search}
        className={styles.search}
        onChange={(e) => {
          setSearch(e.target.value);
          setPage(0);
        }}
      />
      <NavList label="ERP connections">
        {groupByType(shown).map((group) => [
          <NavListGroup key={`group-${group.typeName}`}>{group.typeName}</NavListGroup>,
          ...group.items.map((c) => (
            <NavListLink
              key={c.id}
              to="/setup/connections/$connectionId"
              params={{ connectionId: c.id }}
              className={styles.row}
              {...(c.id === markedId ? MARKED : {})}
            >
              <span className={styles.rowTop}>
                <span className={styles.rowName}>{c.name}</span>
                <Badge tone={HEALTH[c.health].tone}>{HEALTH[c.health].label}</Badge>
              </span>
              <span className={styles.rowSub}>{listSubLabel(c)}</span>
            </NavListLink>
          )),
        ])}
      </NavList>
      <div className={styles.pager}>
        <Caption>
          {matching.length === 0
            ? `No connections match "${search.trim()}"`
            : `${from}–${to} of ${matching.length} ${matching.length === 1 ? "connection" : "connections"}`}
        </Caption>
        <span className={styles.pagerButtons}>
          <Button
            size="small"
            aria-label="Previous page"
            disabled={current === 0}
            onClick={() => {
              setPage(current - 1);
            }}
          >
            ‹
          </Button>
          <Button
            size="small"
            aria-label="Next page"
            disabled={current >= pages - 1}
            onClick={() => {
              setPage(current + 1);
            }}
          >
            ›
          </Button>
        </span>
      </div>
    </aside>
  );
}
