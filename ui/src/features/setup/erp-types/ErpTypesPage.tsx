import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Badge, ButtonLink, Caption, Page, PageHeader, Panel, QueryState, Table } from "@/components";
import { queries } from "@/data/queries";
import type { ErpTypeSummary } from "@/data/types";
import { formatDay, plural } from "@/lib/format";
import styles from "./ErpTypesPage.module.css";

function Waiting({ waiting }: { waiting: ErpTypeSummary["waiting"] }) {
  if (!waiting) return <Caption>Nothing</Caption>;
  if (waiting.kind === "draft") return <Badge tone="progress">Draft v{waiting.version} for approval</Badge>;
  return <Badge tone="warning">Assistant draft, {waiting.toCheck} to check</Badge>;
}

function TypeRow({ type }: { type: ErpTypeSummary }) {
  // A type that has never gone live is still the assistant's draft, reviewed on its own screen.
  const link =
    type.live === null
      ? ({ to: "/setup/erp-types/new" } as const)
      : ({ to: "/setup/erp-types/$typeId", params: { typeId: type.id } } as const);
  const action = type.live === null ? "Review" : "Open";

  return (
    <tr>
      <td>
        <Link {...link} className={styles.name}>
          {type.name}
        </Link>
      </td>
      <td>
        {type.live ? (
          `v${type.live.version} since ${formatDay(type.live.since)}`
        ) : (
          <Caption>Not live</Caption>
        )}
      </td>
      <td>
        <Waiting waiting={type.waiting} />
      </td>
      <td>
        {type.connectionCount ? plural(type.connectionCount, "connection") : <Caption>None yet</Caption>}
      </td>
      <td>
        <ButtonLink {...link} aria-label={`${action} ${type.name}`}>
          {action}
        </ButtonLink>
      </td>
    </tr>
  );
}

export function ErpTypesPage() {
  const types = useQuery(queries.erpTypes());
  return (
    <Page>
      <PageHeader
        title="ERP types"
        description="How the portal talks to each kind of ERP. Set up once, reused by every connection of that type."
      />
      <Panel
        title="ERP types"
        actions={<ButtonLink to="/setup/erp-types/new">Add ERP type with the assistant</ButtonLink>}
      >
        <QueryState query={types}>
          {(list) => (
            <Table
              label="ERP types"
              headers={[
                "ERP type",
                "Live version",
                "Waiting",
                "Used by",
                <span key="a" className="visually-hidden">
                  Actions
                </span>,
              ]}
            >
              {list.map((t) => (
                <TypeRow key={t.id} type={t} />
              ))}
            </Table>
          )}
        </QueryState>
      </Panel>
      <Panel title="How Setup fits together">
        <ol className={styles.steps}>
          <li>
            <strong>ERP type</strong>: how to talk to one kind of ERP. Set up once.
          </li>
          <li>
            <strong>ERP connection</strong>: one real account or system of that type, with its sign-in.
          </li>
          <li>
            <strong>Subsidiary</strong>: a company in your group. It uses one ERP connection, under its own
            ERP company (SAP sales area, NetSuite subsidiary ID, Odoo company).
          </li>
          <li>
            <strong>Reseller</strong>: buys from your subsidiaries, with an ERP customer ID at each.
          </li>
        </ol>
        <Caption>The Setup tabs follow this order, left to right.</Caption>
      </Panel>
    </Page>
  );
}
