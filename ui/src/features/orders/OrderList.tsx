import { Badge, Button, Caption, EmptyState, NavList, NavListLink } from "@/components";
import type { OrderPage } from "@/data/orders/types";
import styles from "./Orders.module.css";
import type { OrdersSearch } from "./search";
import { ORDER_STATUS, pageCaption } from "./wording";

interface OrderListProps {
  data: OrderPage;
  search: OrdersSearch;
  /** The order shown on the right, when the route doesn't name one. */
  impliedCurrentId: string | undefined;
  onPage: (page: number) => void;
  /** Set when at least one filter is active; clears them all. */
  onClearFilters: (() => void) | undefined;
}

export function OrderList({ data, search, impliedCurrentId, onPage, onClearFilters }: OrderListProps) {
  const { items, page, pageSize, total } = data;
  const lastPage = Math.max(1, Math.ceil(total / pageSize));

  return (
    <>
      {items.length === 0 ? (
        <EmptyState
          heading="No orders match these filters."
          action={
            onClearFilters && (
              <Button size="small" onClick={onClearFilters}>
                Clear filters
              </Button>
            )
          }
        >
          Try a different range, status, or search.
        </EmptyState>
      ) : (
        <NavList label="Orders">
          {items.map((o) => {
            const status = ORDER_STATUS[o.status];
            const implied = o.id === impliedCurrentId;
            return (
              <NavListLink
                key={o.id}
                to="/orders/$orderId"
                params={{ orderId: o.id }}
                search={search}
                className={styles.orderRow}
                aria-current={implied ? "page" : undefined}
                data-status={implied ? "active" : undefined}
              >
                <span className={styles.orderTop}>
                  <span className={styles.orderNumber}>{o.number}</span>
                  <Badge tone={status.tone}>{status.label}</Badge>
                </span>
                <span className={styles.orderWhere}>
                  {o.reseller.shortName} · {o.subsidiary.name}
                  {o.numberIsErpNative && <> · no PO on file</>}
                </span>
              </NavListLink>
            );
          })}
        </NavList>
      )}
      <div className={styles.pager}>
        <Caption>{pageCaption(page, pageSize, total)}</Caption>
        <span className={styles.pagerButtons}>
          <button
            type="button"
            className={styles.pageButton}
            aria-label="Previous page"
            disabled={page <= 1}
            onClick={() => {
              onPage(page - 1);
            }}
          >
            ‹
          </button>
          <button
            type="button"
            className={styles.pageButton}
            aria-label="Next page"
            disabled={page >= lastPage}
            onClick={() => {
              onPage(page + 1);
            }}
          >
            ›
          </button>
        </span>
      </div>
    </>
  );
}
