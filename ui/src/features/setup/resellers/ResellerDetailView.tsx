import { useMutation } from "@tanstack/react-query";
import { Badge, Button, Caption, Code, CopyId, ErrorText, Facts, Panel } from "@/components";
import { resellersApi } from "@/data/resellers/api";
import { UPDATE_TYPES, type ResellerDetail, type UpdateType } from "@/data/resellers/types";
import { plural } from "@/lib/format";
import { DetailHeader } from "../subsidiaries/parts";
import { BuysFromPanel } from "./BuysFromPanel";
import { EndpointsPanel } from "./EndpointsPanel";
import { QuotesPanel } from "./QuotesPanel";
import { ResellerBadges } from "./ResellerList";
import styles from "./Resellers.module.css";
import { useSaveReseller } from "./useSaveReseller";
import { UPDATE_LABEL } from "./wording";

function Header({ r }: { r: ResellerDetail }) {
  const save = useSaveReseller();
  const pause = useMutation({
    mutationFn: (paused: boolean) => resellersApi.setResellerPaused({ id: r.id, paused }),
    onSuccess: save,
  });
  const paused = r.status === "paused";
  return (
    <DetailHeader
      title={r.name}
      badges={
        r.problems.length === 0 && !paused ? <Badge tone="success">Active</Badge> : <ResellerBadges r={r} />
      }
      subtitle={
        <>
          Buys from {plural(r.buysFrom.length, "subsidiary", "subsidiaries")} ·{" "}
          <CopyId label="Reseller" id={r.id} />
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

function UpdateTypesPanel({ r }: { r: ResellerDetail }) {
  const save = useSaveReseller();
  const update = useMutation({
    mutationFn: (updateTypes: UpdateType[]) => resellersApi.setUpdateTypes({ resellerId: r.id, updateTypes }),
    onSuccess: save,
  });
  const toggle = (t: UpdateType, on: boolean) => {
    const next = UPDATE_TYPES.filter((x) => (x === t ? on : r.updateTypes.includes(x)));
    update.mutate(next);
  };
  return (
    <Panel title="Which updates they get">
      <div className={styles.checks} role="group" aria-label="Which updates they get">
        {UPDATE_TYPES.map((t) => (
          <label key={t} className={styles.check}>
            <input
              type="checkbox"
              checked={r.updateTypes.includes(t)}
              disabled={update.isPending}
              onChange={(e) => {
                toggle(t, e.target.checked);
              }}
            />
            {UPDATE_LABEL[t]}
          </label>
        ))}
      </div>
      {update.isSuccess && (
        <Caption as="p">
          <span role="status">Saved.</span>
        </Caption>
      )}
      {update.error && (
        <p role="alert">
          <ErrorText>Couldn't save. {update.error.message}</ErrorText>
        </p>
      )}
    </Panel>
  );
}

function ChannelsPanel({ r }: { r: ResellerDetail }) {
  const { api, files, autoCreate } = r.channels;
  return (
    <Panel title="How they send orders">
      <Facts
        items={[
          {
            term: "Order API",
            value: api ? (
              <>
                Client <Code>{api.clientId}</Code> · key ending ••{api.keyEnding}
              </>
            ) : (
              <Caption>Not used</Caption>
            ),
          },
          { term: "Files", value: files ?? <Caption>Not used</Caption> },
          {
            term: "Create orders automatically",
            value: (
              <>
                {autoCreate.on ? <Badge tone="success">On</Badge> : <Badge tone="neutral">Off</Badge>}{" "}
                <Caption>after {autoCreate.afterCleanOrders} clean orders</Caption>
              </>
            ),
          },
        ]}
      />
    </Panel>
  );
}

export function ResellerDetailView({ r }: { r: ResellerDetail }) {
  return (
    <>
      <Header r={r} />
      <BuysFromPanel reseller={r} />
      <EndpointsPanel reseller={r} />
      <QuotesPanel reseller={r} />
      <UpdateTypesPanel r={r} />
      <ChannelsPanel r={r} />
    </>
  );
}
