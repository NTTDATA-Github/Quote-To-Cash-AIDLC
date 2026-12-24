import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import {
  Badge,
  Button,
  ButtonLink,
  Caption,
  Cluster,
  Code,
  CopyId,
  ErrorText,
  Facts,
  Field,
  Panel,
  QueryState,
  Table,
  TextInput,
} from "@/components";
import { subsidiariesApi } from "@/data/subsidiaries/api";
import { usesGraphql } from "@/data/dataSource";
import { keys, queries } from "@/data/subsidiaries/queries";
import type { ResellerUse, SubsidiaryDetail } from "@/data/subsidiaries/types";
import { ApprovalActions } from "@/features/approvals/ApprovalActions";
import { HEALTH } from "@/lib/health";
import { ChangeConnectionDialog } from "./ChangeConnectionDialog";
import { formatDate } from "./dates";
import { companyValue, joinNames, problemBadge } from "./listing";
import { languageName } from "./options";
import { DetailHeader } from "./parts";
import styles from "./Subsidiaries.module.css";

function useSaveDetail() {
  const queryClient = useQueryClient();
  return (saved: SubsidiaryDetail) => {
    queryClient.setQueryData(keys.detail(saved.id), saved);
    void queryClient.invalidateQueries({ queryKey: keys.list });
  };
}

function Header({ s }: { s: SubsidiaryDetail }) {
  const save = useSaveDetail();
  const pause = useMutation({
    mutationFn: (paused: boolean) => subsidiariesApi.setSubsidiaryPaused({ id: s.id, paused }),
    onSuccess: save,
  });
  const paused = s.status === "paused";
  return (
    <DetailHeader
      title={s.name}
      badges={
        <>
          {paused ? <Badge tone="neutral">Paused</Badge> : <Badge tone="success">Receiving orders</Badge>}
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
      subtitle={
        <>
          {s.country} · {languageName(s.language)} · <CopyId label="Subsidiary" id={s.displayId} />
        </>
      }
      actions={
        <>
          <Button
            disabled={pause.isPending}
            onClick={() => {
              pause.mutate(!paused);
            }}
          >
            {paused ? "Resume orders" : "Pause orders"}
          </Button>
          {pause.error && (
            <span role="alert">
              <ErrorText>{pause.error.message}</ErrorText>
            </span>
          )}
        </>
      }
    />
  );
}

function WhereOrdersGo({ s }: { s: SubsidiaryDetail }) {
  const [changing, setChanging] = useState(false);
  const c = s.connection;
  const health = c ? HEALTH[c.health] : null;
  return (
    <Panel title="Where its orders go">
      {c && health ? (
        <>
          <div className={styles.connectionBox}>
            <span>
              <Link
                to="/setup/connections/$connectionId"
                params={{ connectionId: c.id }}
                className={styles.strong}
              >
                {c.name}
              </Link>{" "}
              · {c.environment}
            </span>
            <Badge tone={health.tone}>{health.label}</Badge>
            {s.sharedWith.length > 0 && (
              <span className={styles.pushRight}>
                <Caption>
                  Also used by {joinNames(s.sharedWith.map((o) => o.name))}, each under its own ERP company
                </Caption>
              </span>
            )}
          </div>
          <Facts
            items={[
              {
                term: `ERP company (${c.companyLabel})`,
                value: (
                  <>
                    <Code>{companyValue(s.company)}</Code>
                    {s.companyNameInErp && (
                      <span className={styles.checked}>
                        {" "}
                        ✓ "{s.companyNameInErp}" in {c.erpShortName}
                      </span>
                    )}
                  </>
                ),
              },
              ...(s.location
                ? [
                    {
                      term: "Location",
                      value: (
                        <>
                          <Code>{s.location.id}</Code> {s.location.name}
                        </>
                      ),
                    },
                  ]
                : []),
              { term: "Currency", value: s.currency },
              { term: "Time zone", value: s.timeZone },
            ]}
          />
        </>
      ) : (
        <Caption as="p">No ERP connection yet — orders have nowhere to go.</Caption>
      )}
      {s.pendingMove && (
        <p role="status">
          <Badge tone="progress">
            Waiting for approval: moves to {s.pendingMove.toConnectionName} on{" "}
            {formatDate(s.pendingMove.switchOverOn)}
          </Badge>
        </p>
      )}
      {/* The real `subsidiary_move` approval for this subsidiary's own id (BE-01's
       * primitive, BE-09 wired the real id through) — a different, real `ApprovalRequest`
       * from the `pendingMove` banner above, which reads the same request's payload once
       * the id matches (see `data/subsidiaries/api.ts`'s `toDetailGql`). */}
      <ApprovalActions kind="subsidiary_move" subjectId={s.id} />
      <Cluster gap="md">
        <Button
          disabled={s.pendingMove !== null}
          onClick={() => {
            setChanging(true);
          }}
        >
          {c ? "Change where orders go" : "Set up where orders go"}
        </Button>
        {c && (
          <Caption>
            A subsidiary uses one ERP connection at a time. Moving it needs approval; you pick a switch-over
            date, and orders already in progress keep reading from the old connection.
          </Caption>
        )}
      </Cluster>
      {changing && (
        <ChangeConnectionDialog
          subsidiary={s}
          onClose={() => {
            setChanging(false);
          }}
        />
      )}
    </Panel>
  );
}

function ResellerRows({ rows }: { rows: ResellerUse[] }) {
  return (
    <Table label="Resellers" headers={["Reseller", "ERP customer ID", "Orders, 30 days"]}>
      {rows.map((r) => (
        <tr key={r.resellerName}>
          <td>{r.resellerName}</td>
          <td>
            {r.erpCustomerId ? (
              <Code>{r.erpCustomerId}</Code>
            ) : (
              <span className={styles.warn}>▲ Not set, orders held</span>
            )}
          </td>
          <td>{r.orders30Days}</td>
        </tr>
      ))}
    </Table>
  );
}

function AllResellers({ id }: { id: string }) {
  const all = useQuery(queries.subsidiaryResellers(id));
  return <QueryState query={all}>{(rows) => <ResellerRows rows={rows} />}</QueryState>;
}

function Resellers({ s }: { s: SubsidiaryDetail }) {
  const [showAll, setShowAll] = useState(false);
  const { total, top } = s.resellers;
  const more = total > top.length;
  return (
    <Panel
      title={`Resellers who buy from ${s.name}`}
      actions={
        <>
          {more && (
            <Button
              aria-expanded={showAll}
              onClick={() => {
                setShowAll(!showAll);
              }}
            >
              {showAll ? `Show top ${top.length}` : `View all ${total}`}
            </Button>
          )}
          <ButtonLink to="/setup/resellers/new">Add reseller</ButtonLink>
        </>
      }
    >
      {total === 0 ? (
        <Caption as="p">No reseller buys from {s.name} yet.</Caption>
      ) : (
        <>
          {showAll ? <AllResellers id={s.id} /> : <ResellerRows rows={top} />}
          <Caption as="p">
            {showAll || !more
              ? `All ${total}, by orders in the last 30 days.`
              : `Top ${top.length} of ${total} by orders in the last 30 days.`}
          </Caption>
        </>
      )}
    </Panel>
  );
}

function Products({ s }: { s: SubsidiaryDetail }) {
  const queryClient = useQueryClient();
  const [matching, setMatching] = useState<string | null>(null);
  const [erpCode, setErpCode] = useState("");
  const [invalid, setInvalid] = useState(false);
  const match = useMutation({
    mutationFn: (input: { productCode: string; erpCode: string }) =>
      subsidiariesApi.matchProduct({ subsidiaryId: s.id, ...input }),
    onSuccess: (saved) => {
      queryClient.setQueryData(keys.detail(saved.id), saved);
      // Codes are shared, so every subsidiary on the connection changed.
      void queryClient.invalidateQueries({ queryKey: keys.all });
      setMatching(null);
      setErpCode("");
    },
  });
  const { matched, unmatched } = s.products;
  const next = unmatched[0];
  const others = s.sharedWith.length;

  if (!s.connection) return null;

  if (usesGraphql) {
    return (
      <Panel title="Products">
        <Caption as="p">Product code matching isn't wired to the real backend yet.</Caption>
      </Panel>
    );
  }

  return (
    <Panel title="Products">
      <Cluster gap="md">
        <span>
          <strong>{matched}</strong> matched
          {unmatched.length > 0 && (
            <>
              {" · "}
              <span className={styles.warnStrong}>{unmatched.length} not matched</span>
            </>
          )}
        </span>
        {next && matching === null && (
          <Button
            variant="primary"
            onClick={() => {
              match.reset();
              setInvalid(false);
              setMatching(next);
            }}
          >
            Match <Code>{next}</Code>
          </Button>
        )}
      </Cluster>
      {matching !== null && (
        <form
          className={styles.inlineForm}
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            if (!erpCode.trim()) {
              setInvalid(true);
              return;
            }
            match.mutate({ productCode: matching, erpCode: erpCode.trim() });
          }}
        >
          <Field
            label={`${s.connection.erpShortName} code for ${matching}`}
            hint={invalid ? `Enter the ${s.connection.erpShortName} item code.` : undefined}
          >
            <TextInput
              mono
              value={erpCode}
              aria-invalid={invalid}
              maxLength={60}
              onChange={(e) => {
                setErpCode(e.target.value);
                setInvalid(false);
              }}
            />
          </Field>
          <Button type="submit" variant="primary" disabled={match.isPending}>
            {match.isPending ? "Saving…" : "Save match"}
          </Button>
          <Button
            onClick={() => {
              setMatching(null);
            }}
          >
            Cancel
          </Button>
          {match.error && (
            <p role="alert">
              <ErrorText>Couldn't save. {match.error.message}</ErrorText>
            </p>
          )}
        </form>
      )}
      <Caption as="p">
        {others > 0
          ? `Product codes belong to ${s.connection.productOwner}, so all ${others + 1} of its subsidiaries share them.`
          : `Product codes belong to ${s.connection.productOwner}.`}
      </Caption>
    </Panel>
  );
}

function StatusTranslation({ s }: { s: SubsidiaryDetail }) {
  const c = s.connection;
  if (!c) return null;
  const together = [s.name, ...s.sharedWith.map((o) => o.name)];
  return (
    <Panel title="Order status translation">
      <p>
        Uses the{" "}
        <Link
          to="/setup/erp-types/$typeId/status"
          params={{ typeId: c.typeId }}
          search={{ version: c.statusRulesVersion }}
        >
          {c.erpShortName} status rules (v{c.statusRulesVersion})
        </Link>{" "}
        through its connection. Rules can differ per connection, not per subsidiary
        {together.length > 1 ? `, so ${joinNames(together)} always see the same statuses.` : "."}
      </p>
    </Panel>
  );
}

export function SubsidiaryDetailView({ s }: { s: SubsidiaryDetail }) {
  return (
    <>
      <Header s={s} />
      <WhereOrdersGo s={s} />
      <Resellers s={s} />
      <Products s={s} />
      <StatusTranslation s={s} />
    </>
  );
}
