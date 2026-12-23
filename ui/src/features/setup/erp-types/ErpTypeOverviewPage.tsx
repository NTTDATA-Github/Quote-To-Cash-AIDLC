import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import {
  AssistantPrompt,
  Badge,
  ButtonLink,
  Caption,
  Cluster,
  Divided,
  Panel,
  Split,
  Table,
} from "@/components";
import { api } from "@/data/api";
import type { ErpTypeDetail, ErpTypeVersion } from "@/data/types";
import { formatDay } from "@/lib/format";
import { HEALTH } from "@/lib/health";
import styles from "./ErpTypeOverviewPage.module.css";
import { useErpType } from "./useErpType";

function ChangeWithAssistant({
  type,
  edited,
  readOnly,
}: {
  type: ErpTypeDetail;
  edited: ErpTypeVersion;
  readOnly: boolean;
}) {
  const draft = useMutation({ mutationFn: api.draftErpTypeChange });

  return (
    <Panel title={`Change the ${type.name} setup`}>
      <AssistantPrompt
        label="Describe a change"
        placeholder="e.g. Cut PO numbers to 20 characters for EU"
        submitLabel="Draft it"
        disabled={readOnly}
        pending={draft.isPending}
        onSubmit={(request) => {
          draft.mutate({ typeId: type.id, request });
        }}
      />
      {draft.data && <p role="status">{draft.data.explanation}</p>}
      <Caption as="p">
        {readOnly
          ? `v${edited.version} is live and read-only. Pick the draft to change it.`
          : `This changes every ${type.shortName} connection. To change one connection only, use its page in ERP connections. The assistant edits Draft v${edited.version} only. Every change shows its test examples, and nothing reaches orders until someone approves it.`}
      </Caption>
    </Panel>
  );
}

function VersionRow({ v, typeId }: { v: ErpTypeVersion; typeId: string }) {
  if (v.state === "live") {
    const since = v.liveSince ? ` since ${formatDay(v.liveSince)}` : "";
    const by = v.approvedBy ? `, approved by ${v.approvedBy}` : "";
    return (
      <div className={styles.version}>
        <span>
          <strong>v{v.version}</strong> · live{since}
          {by}
        </span>
        <Badge tone="success">Live</Badge>
      </div>
    );
  }
  return (
    <div className={styles.version}>
      <span>
        <strong>Draft v{v.version}</strong> · {v.summary}
      </span>
      <Cluster>
        {v.tests && (
          <Badge tone={v.tests.passed === v.tests.total ? "progress" : "danger"}>
            {v.tests.passed} of {v.tests.total} tests pass
          </Badge>
        )}
        <ButtonLink to="/setup/erp-types/$typeId/json" params={{ typeId }} search={{ version: v.version }}>
          See the changes
        </ButtonLink>
      </Cluster>
    </div>
  );
}

export function ErpTypeOverviewPage() {
  const { type, edited, readOnly } = useErpType();

  return (
    <Split
      main={<ChangeWithAssistant type={type} edited={edited} readOnly={readOnly} />}
      side={
        <>
          <Panel title="Connections using it">
            {type.connections.length === 0 ? (
              <Caption as="p">No connection uses this type yet.</Caption>
            ) : (
              <Table label="Connections using it" headers={["Connection", "Uses", "Status"]}>
                {type.connections.map((c) => (
                  <tr key={c.id}>
                    <td>
                      <Link to="/setup/connections/$connectionId" params={{ connectionId: c.id }}>
                        {c.name}
                      </Link>
                    </td>
                    <td>
                      v{c.typeVersion}
                      {c.ownChanges > 0 &&
                        ` + ${c.ownChanges} of its own ${c.ownChanges === 1 ? "change" : "changes"}`}
                    </td>
                    <td>
                      <Badge tone={HEALTH[c.health].tone}>{HEALTH[c.health].label}</Badge>
                    </td>
                  </tr>
                ))}
              </Table>
            )}
          </Panel>
          <Panel title="Versions">
            <Divided>
              {type.versions.map((v) => (
                <VersionRow key={v.version} v={v} typeId={type.id} />
              ))}
            </Divided>
          </Panel>
        </>
      }
    />
  );
}
