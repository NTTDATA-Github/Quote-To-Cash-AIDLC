import { useQuery } from "@tanstack/react-query";
import { getRouteApi, Link } from "@tanstack/react-router";
import { clsx } from "clsx";
import { ButtonLink, Caption, Page, PageHeader, Panel, QueryState } from "@/components";
import { connectionQueries } from "@/data/connections/queries";
import type { Id } from "@/data/types";
import { ConnectionDetailView } from "./ConnectionDetailView";
import { ConnectionList } from "./ConnectionList";
import styles from "./Connections.module.css";
import { groupByType } from "./wording";

const detailRoute = getRouteApi("/setup/connections/$connectionId");

/** The list on the left and one connection on the right. Without an ID, the first connection is shown. */
function ConnectionsScreen({ connectionId }: { connectionId?: Id }) {
  const list = useQuery(connectionQueries.list());
  return (
    <Page>
      <PageHeader
        title="ERP connections"
        description="Each connection is one ERP system or account, used by one or more of your subsidiaries."
        actions={
          <ButtonLink to="/setup/connections/new" variant="primary">
            Connect an ERP
          </ButtonLink>
        }
      />
      <QueryState query={list}>
        {(items) => {
          const shown = connectionId ?? groupByType(items)[0]?.items[0]?.id;
          return (
            <div className={clsx(styles.layout, connectionId && styles.selected)}>
              <ConnectionList items={items} markedId={connectionId ? undefined : shown} />
              <div className={styles.detail}>
                {connectionId && (
                  <Link to="/setup/connections" className={styles.backLink}>
                    ← Back to ERP connections
                  </Link>
                )}
                {shown ? (
                  <ConnectionDetailView key={shown} id={shown} />
                ) : (
                  <Panel title="No connections yet">
                    <Caption as="p">Connect an ERP to send your subsidiaries' orders to it.</Caption>
                  </Panel>
                )}
              </div>
            </div>
          );
        }}
      </QueryState>
    </Page>
  );
}

export function ConnectionsIndexPage() {
  return <ConnectionsScreen />;
}

export function ConnectionDetailPage() {
  const { connectionId } = detailRoute.useParams();
  return <ConnectionsScreen connectionId={connectionId} />;
}
