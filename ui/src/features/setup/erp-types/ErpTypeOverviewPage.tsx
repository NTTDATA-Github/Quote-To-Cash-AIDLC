import { Link } from "@tanstack/react-router";
import { Badge, ButtonLink, Caption, Cluster, Divided, Panel, Split, Table } from "@/components";
import { ApprovalActions } from "@/features/approvals/ApprovalActions";
import type { ErpTypeDetail, ErpTypeVersion } from "@/data/types";
import { formatDay } from "@/lib/format";
import { HEALTH } from "@/lib/health";
import styles from "./ErpTypeOverviewPage.module.css";
import { MappingChatPanel } from "./mapping/MappingChatPanel";
import { useErpType } from "./useErpType";

// Scoped to what the real chat extraction (BE-13's domain module, reused as-is) can
// resolve today — "copy"/"fixed" only, never a format/truncation transform.
const PLACEHOLDER = "e.g. Use a fixed value of EU for the sales region";

function ChangeWithAssistant({
  type,
  edited,
  readOnly,
}: {
  type: ErpTypeDetail;
  edited: ErpTypeVersion;
  readOnly: boolean;
}) {
  return (
    <>
      {/* Real extraction (BE-02), same bar as Field Mapping's chat (BE-13): this reuses
       * that panel as-is, with no field pre-selected — "the field currently open" never
       * applies at the type level, so every request must name one. */}
      <MappingChatPanel
        key={`${type.id}-${edited.version}`}
        typeId={type.id}
        version={edited.version}
        erpShortName={type.shortName}
        readOnly={readOnly}
        fieldLabel={null}
        title={`Change the ${type.name} setup`}
        placeholder={PLACEHOLDER}
        emptyHint={`Describe a change to one of the mapped fields, e.g. "${PLACEHOLDER.replace("e.g. ", "")}."`}
      />
      <Caption as="p">
        {readOnly
          ? `v${edited.version} is live and read-only. Pick the draft to change it.`
          : `This changes every ${type.shortName} connection. To change one connection only, use its page in ERP connections. Every change shows its test examples, and nothing reaches orders until someone approves it.`}
      </Caption>
    </>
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
            {/* Real (BE-01), against the real ERP type document for this erpType — same
             * real/fixture split as the chat panel above: a draft saved through it (or a
             * hand edit, once that's wired) opens a real approval here. */}
            <ApprovalActions kind="erp_type_draft" subjectId={type.id} />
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
