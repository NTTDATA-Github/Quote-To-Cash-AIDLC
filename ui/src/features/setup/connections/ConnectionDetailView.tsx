import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useId, useState } from "react";
import {
  Badge,
  Button,
  ButtonLink,
  Caption,
  Code,
  ErrorText,
  Facts,
  Panel,
  QueryState,
  Stack,
  Table,
  type Fact,
} from "@/components";
import { connectionsApi } from "@/data/connections/api";
import { connectionQueries } from "@/data/connections/queries";
import type { ConnectionDetail, ErpCompany } from "@/data/connections/types";
import type { Id } from "@/data/types";
import { HEALTH } from "@/lib/health";
import styles from "./Connections.module.css";
import { OwnChanges } from "./OwnChanges";
import { RequestLimitPanel } from "./RequestLimitPanel";
import { UpdateSignInDialog } from "./UpdateSignInDialog";
import { useUpdateConnection } from "./useUpdateConnection";
import {
  CHECK_BADGE,
  checkDetail,
  checkLabel,
  erpCompanyHeader,
  secretText,
  SIGN_IN_METHOD,
  sinceLine,
} from "./wording";

function Header({ connection }: { connection: ConnectionDetail }) {
  const titleId = useId();
  const test = useUpdateConnection(connectionsApi.testConnection);
  const pause = useUpdateConnection(connectionsApi.setPaused);
  const health = HEALTH[connection.health];
  const error = test.error ?? pause.error;
  return (
    <section className={styles.header} aria-labelledby={titleId}>
      <div className={styles.headerMain}>
        <div>
          <div className={styles.titleRow}>
            <h2 id={titleId} className={styles.title}>
              {connection.name}
            </h2>
            <Badge tone={health.tone}>{health.label}</Badge>
          </div>
          <p className={styles.subtitle}>{sinceLine(connection)}</p>
        </div>
        <div className={styles.headerActions}>
          <ButtonLink to="/setup/erp-types/$typeId/tester" params={{ typeId: connection.typeId }}>
            Try a request
          </ButtonLink>
          <Button
            disabled={test.isPending}
            onClick={() => {
              test.mutate(connection.id);
            }}
          >
            {test.isPending ? "Testing…" : "Test now"}
          </Button>
          {connection.live && (
            <Button
              disabled={pause.isPending}
              onClick={() => {
                pause.mutate({ connectionId: connection.id, paused: !connection.paused });
              }}
            >
              {connection.paused ? "Resume" : "Pause"}
            </Button>
          )}
        </div>
      </div>
      {connection.paused && (
        <Caption as="p">Paused. No orders are sent and no updates are read until you resume it.</Caption>
      )}
      {error && (
        <p role="alert">
          <ErrorText>{error.message}</ErrorText>
        </p>
      )}
    </section>
  );
}

function Checks({
  connection,
  onUpdateSignIn,
}: {
  connection: ConnectionDetail;
  onUpdateSignIn: () => void;
}) {
  const now = new Date();
  return (
    <Panel title="Checks we run">
      <ul className={styles.checks} aria-label="Checks">
        {connection.checks.map((check) => {
          const badge = CHECK_BADGE[check.outcome];
          return (
            <li key={check.kind} className={styles.check}>
              <div className={styles.checkHead}>
                <span className={styles.checkName}>{checkLabel(check.kind, connection.typeShortName)}</span>
                <Badge tone={badge.tone}>{badge.label}</Badge>
              </div>
              <Caption>{checkDetail(check, now)}</Caption>
              {check.kind === "sign_in" && check.outcome === "failed" && (
                <Button size="small" onClick={onUpdateSignIn}>
                  Update sign-in
                </Button>
              )}
            </li>
          );
        })}
      </ul>
      <Caption as="p">
        The worst check decides the status. We test sign-in every 15 minutes, even when no orders come in.
      </Caption>
    </Panel>
  );
}

function ErpCompanyText({ company }: { company: ErpCompany }) {
  switch (company.kind) {
    case "sap_sales_area":
      return (
        <>
          Sales org <Code tone="value">{company.salesOrg}</Code> · channel{" "}
          <Code tone="value">{company.channel}</Code> · division <Code tone="value">{company.division}</Code>
        </>
      );
    case "netsuite_subsidiary":
      return (
        <>
          Subsidiary ID <Code tone="value">{company.subsidiaryId}</Code>
        </>
      );
    case "odoo_company":
      return (
        <>
          Company ID <Code tone="value">{company.companyId}</Code>
        </>
      );
  }
}

function Subsidiaries({ connection }: { connection: ConnectionDetail }) {
  return (
    <Panel title="Subsidiaries using it">
      {connection.subsidiaries.length === 0 ? (
        <Caption as="p">No subsidiary uses this connection yet.</Caption>
      ) : (
        <Table
          label="Subsidiaries using it"
          headers={[
            "Subsidiary",
            erpCompanyHeader(connection.subsidiaries[0]?.erpCompany.kind, connection.typeShortName),
          ]}
        >
          {connection.subsidiaries.map((s) => (
            <tr key={s.id}>
              <td>
                <Link to="/setup/subsidiaries/$subsidiaryId" params={{ subsidiaryId: s.id }}>
                  {s.name}
                </Link>
              </td>
              <td>
                <ErpCompanyText company={s.erpCompany} />
              </td>
            </tr>
          ))}
        </Table>
      )}
    </Panel>
  );
}

function Details({
  connection,
  updating,
  onOpen,
  onClose,
}: {
  connection: ConnectionDetail;
  updating: boolean;
  onOpen: () => void;
  onClose: () => void;
}) {
  const { signIn } = connection;
  const facts: Fact[] = [
    { term: "Web address", value: <Code>{connection.address}</Code> },
    { term: "Environment", value: connection.environment === "production" ? "Production" : "Sandbox" },
    {
      term: "Sign-in",
      value: (
        <>
          {SIGN_IN_METHOD[signIn.method]} · <Code>{signIn.appId}</Code>
        </>
      ),
    },
    { term: "Secret", value: secretText(signIn.secret, new Date()) },
  ];
  if (connection.sapClient) facts.push({ term: "SAP client", value: <Code>{connection.sapClient}</Code> });
  facts.push({ term: "Timeout", value: `${connection.timeoutSeconds} seconds` });
  return (
    <Panel title="Connection details" actions={<Button onClick={onOpen}>Update sign-in</Button>}>
      <Facts items={facts} />
      {updating && <UpdateSignInDialog connection={connection} onClose={onClose} />}
    </Panel>
  );
}

export function ConnectionDetailView({ id }: { id: Id }) {
  const detail = useQuery(connectionQueries.detail(id));
  const [updating, setUpdating] = useState(false);
  return (
    <QueryState query={detail}>
      {(connection) => (
        <Stack gap="lg">
          <Header connection={connection} />
          <Checks
            connection={connection}
            onUpdateSignIn={() => {
              setUpdating(true);
            }}
          />
          <OwnChanges connection={connection} />
          <Subsidiaries connection={connection} />
          <Details
            connection={connection}
            updating={updating}
            onOpen={() => {
              setUpdating(true);
            }}
            onClose={() => {
              setUpdating(false);
            }}
          />
          <RequestLimitPanel connection={connection} />
        </Stack>
      )}
    </QueryState>
  );
}
