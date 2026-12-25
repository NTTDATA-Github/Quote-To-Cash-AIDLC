import { useQuery } from "@tanstack/react-query";
import { getRouteApi, Link } from "@tanstack/react-router";
import { clsx } from "clsx";
import { CardSkeleton, Page, PageHeader, Panel, QueryState } from "@/components";
import { orderQueries } from "@/data/orders/queries";
import { OrderDetailView } from "./OrderDetailView";
import { OrderFilters } from "./OrderFilters";
import { OrderList } from "./OrderList";
import styles from "./Orders.module.css";
import { toOrderFilter, type OrdersSearch } from "./search";

const indexRoute = getRouteApi("/orders/");
const orderRoute = getRouteApi("/orders/$orderId");
const SEARCH_FILTER_KEYS = ["range", "problem", "q", "status", "subsidiary"] as const;

function SelectedOrder({ orderId }: { orderId: string }) {
  const order = useQuery(orderQueries.detail(orderId));
  return (
    <QueryState
      query={order}
      skeleton={
        <Panel>
          <CardSkeleton />
        </Panel>
      }
    >
      {(o) => <OrderDetailView key={o.id} order={o} />}
    </QueryState>
  );
}

interface OrdersScreenProps {
  search: OrdersSearch;
  /** The order named in the URL; on /orders the first listed order is shown instead. */
  orderId?: string;
  onSearch: (next: OrdersSearch) => void;
}

function OrdersScreen({ search, orderId, onSearch }: OrdersScreenProps) {
  const list = useQuery(orderQueries.list(toOrderFilter(search)));
  const shownId = orderId ?? list.data?.items[0]?.id;
  const hasActiveFilters = SEARCH_FILTER_KEYS.some((key) => search[key] !== undefined);

  return (
    <Page>
      <PageHeader
        title="Orders"
        description="Find any order and see everything that happened to it, from the reseller to the ERP and back."
      />
      <div className={clsx(styles.layout, orderId && styles.selected)}>
        <aside className={styles.aside} aria-labelledby="orders-find">
          <h2 id="orders-find" className="visually-hidden">
            Find an order
          </h2>
          <OrderFilters search={search} onChange={onSearch} />
          <QueryState query={list}>
            {(data) => (
              <OrderList
                data={data}
                search={search}
                impliedCurrentId={orderId ? undefined : shownId}
                onPage={(page) => {
                  onSearch({ ...search, page: page > 1 ? page : undefined });
                }}
                onClearFilters={
                  hasActiveFilters
                    ? () => {
                        onSearch({});
                      }
                    : undefined
                }
              />
            )}
          </QueryState>
        </aside>
        <div className={styles.main}>
          {orderId && (
            <Link to="/orders" search={search} className={styles.backLink}>
              ← Back to orders
            </Link>
          )}
          {shownId ? (
            <SelectedOrder orderId={shownId} />
          ) : (
            list.isSuccess && (
              <Panel title="No order selected">
                <p>No orders match these filters. Remove a filter to see more.</p>
              </Panel>
            )
          )}
        </div>
      </div>
    </Page>
  );
}

export function OrdersPage() {
  const search = indexRoute.useSearch();
  const navigate = indexRoute.useNavigate();
  return (
    <OrdersScreen
      search={search}
      onSearch={(next) => {
        void navigate({ search: next, replace: true });
      }}
    />
  );
}

export function OrderDetailPage() {
  const search = orderRoute.useSearch();
  const { orderId } = orderRoute.useParams();
  const navigate = orderRoute.useNavigate();
  return (
    <OrdersScreen
      search={search}
      orderId={orderId}
      onSearch={(next) => {
        void navigate({ search: next, replace: true });
      }}
    />
  );
}
