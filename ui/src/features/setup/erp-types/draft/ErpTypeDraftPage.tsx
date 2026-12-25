import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { clsx } from "clsx";
import { Check, FileJson, FileText } from "lucide-react";
import { useState } from "react";
import {
  AssistantPrompt,
  Badge,
  Button,
  Caption,
  Cluster,
  Dialog,
  Page,
  PageHeader,
  Panel,
  QueryState,
  SparkleIcon,
  Split,
  Stack,
} from "@/components";
import { queries } from "@/data/queries";
import type { AssistantDraft, AssistantDraftItem } from "@/data/types";
import { ApprovalActions } from "@/features/approvals/ApprovalActions";
import { plural } from "@/lib/format";
import styles from "./ErpTypeDraftPage.module.css";

const PROGRESS_STEPS = [
  "Share the documents",
  "Assistant drafts the setup",
  "You check it",
  "Ready to connect",
] as const;

// This screen is always reached at "You check it" (step 3 of 4): sharing documents and
// drafting the setup already happened to produce the draft shown here, and connecting
// comes only after the draft is approved.
const CURRENT_STEP = 2;

const STEP_MARK_WORD = { done: "done", current: "current step", next: "not started" } as const;

function ProgressSteps() {
  return (
    <ol className={styles.progress} aria-label="Progress">
      {PROGRESS_STEPS.map((label, i) => {
        const mark = i < CURRENT_STEP ? "done" : i === CURRENT_STEP ? "current" : "next";
        return (
          <li
            key={label}
            className={clsx(styles.progressStep, styles[mark])}
            aria-current={mark === "current" ? "step" : undefined}
          >
            <span className={styles.progressMark} aria-hidden="true">
              {mark === "done" ? <Check size={14} /> : i + 1}
            </span>
            <span>{label}</span>
            <span className="visually-hidden">({STEP_MARK_WORD[mark]})</span>
          </li>
        );
      })}
    </ol>
  );
}

type ItemDecision = { kind: "approved" } | { kind: "changed"; note: string };

function DraftItemCard({
  item,
  decision,
  onApprove,
  onChange,
}: {
  item: AssistantDraftItem;
  decision?: ItemDecision;
  onApprove: () => void;
  onChange: (note: string) => void;
}) {
  const [changing, setChanging] = useState(false);
  const [showSource, setShowSource] = useState(false);
  const pending = item.needsCheck && !decision;

  const badge = !item.needsCheck
    ? { tone: "success" as const, label: "Sure" }
    : pending
      ? { tone: "warning" as const, label: "Please check" }
      : decision?.kind === "changed"
        ? { tone: "progress" as const, label: "Changed" }
        : { tone: "success" as const, label: "Checked" };

  return (
    <li className={clsx(styles.item, pending && styles.itemPending)}>
      <Badge tone={badge.tone}>{badge.label}</Badge>
      <div className={styles.itemBody}>
        <h3 className={styles.itemTitle}>{item.title}</h3>
        <p className={styles.itemSummary}>{item.summary}</p>
        {decision?.kind === "changed" && (
          <p className={styles.note}>
            <strong>Your note:</strong> {decision.note}
          </p>
        )}
        {pending && (
          <>
            <p className={styles.question}>{item.question}</p>
            {changing ? (
              <AssistantPrompt
                label={`Describe the change for "${item.title}"`}
                placeholder="What should this be instead?"
                submitLabel="Save note"
                onSubmit={(note) => {
                  onChange(note);
                  setChanging(false);
                }}
              />
            ) : (
              <Cluster gap="xs">
                <Button size="small" onClick={onApprove}>
                  Looks right
                </Button>
                <Button
                  size="small"
                  onClick={() => {
                    setChanging(true);
                  }}
                >
                  Change it
                </Button>
                <Button
                  size="small"
                  onClick={() => {
                    setShowSource((s) => !s);
                  }}
                >
                  {showSource ? "Hide where this came from" : "See where this came from"}
                </Button>
              </Cluster>
            )}
            {showSource && <Caption as="p">From: {item.source}</Caption>}
          </>
        )}
      </div>
    </li>
  );
}

function DocumentRow({ doc }: { doc: AssistantDraft["documents"][number] }) {
  const Icon = doc.kind === "pdf" ? FileText : FileJson;
  return (
    <li className={styles.document}>
      <span className={styles.documentKind} aria-hidden="true">
        <Icon size={16} />
      </span>
      {doc.label}
    </li>
  );
}

function DiscardDraftDialog({ typeName, onClose }: { typeName: string; onClose: () => void }) {
  const navigate = useNavigate();
  return (
    <Dialog
      title="Discard this draft?"
      description={`${typeName} won't be set up. You can start again with the assistant any time.`}
      onClose={onClose}
    >
      <Cluster>
        <Button
          variant="danger"
          onClick={() => {
            void navigate({ to: "/setup/erp-types" });
          }}
        >
          Discard draft
        </Button>
        <Button onClick={onClose}>Keep it</Button>
      </Cluster>
    </Dialog>
  );
}

function DraftView({ draft }: { draft: AssistantDraft }) {
  const [decisions, setDecisions] = useState<Record<string, ItemDecision>>({});
  const [discarding, setDiscarding] = useState(false);
  const left = draft.items.filter((it) => it.needsCheck && !decisions[it.id]).length;

  return (
    <Stack gap="lg">
      <Cluster justify="between" align="start">
        <Link to="/setup/erp-types" className={styles.backLink}>
          ← All ERP types
        </Link>
        <Button
          variant="danger"
          onClick={() => {
            setDiscarding(true);
          }}
        >
          Discard draft
        </Button>
      </Cluster>
      <Badge tone="success">Drafted by the assistant</Badge>
      <PageHeader
        title={draft.typeName}
        description="The assistant read the documents below and worked out how to send orders to this ERP. Check the highlighted points, then use it for your connections."
        actions={
          <Cluster gap="sm" align="start">
            <Button disabled title="Connect a test system first, from ERP connections.">
              Try a test order
            </Button>
            {/* FE-09/BE-01's shared approve/reject pattern, the same component the ERP
             * type Overview draft and a subsidiary move use — never a one-off button here.
             * It shows nothing until a real `erp_type_draft` request exists for this
             * subject: creating a brand-new type from scratch has no backend path yet
             * (see the ticket's resolution notes), so this stays fixture-mocked content
             * with a genuinely real approval control. */}
            <ApprovalActions kind="erp_type_draft" subjectId={draft.typeId} />
          </Cluster>
        }
      />
      <ProgressSteps />
      <Split
        main={
          <Panel
            title={
              <span className={styles.title}>
                <SparkleIcon />
                What the assistant worked out
              </span>
            }
            actions={
              <span className={left ? styles.toCheck : styles.allChecked}>
                {left ? `${plural(left, "thing")} to check` : "All checked. Ready to approve"}
              </span>
            }
            accent
          >
            <ul className={styles.items} aria-label="What the assistant worked out">
              {draft.items.map((item) => (
                <DraftItemCard
                  key={item.id}
                  item={item}
                  decision={decisions[item.id]}
                  onApprove={() => {
                    setDecisions((d) => ({ ...d, [item.id]: { kind: "approved" } }));
                  }}
                  onChange={(note) => {
                    setDecisions((d) => ({ ...d, [item.id]: { kind: "changed", note } }));
                  }}
                />
              ))}
            </ul>
          </Panel>
        }
        side={
          <Stack gap="md">
            <Panel title="What the assistant read">
              <ul className={styles.documents}>
                {draft.documents.map((doc) => (
                  <DocumentRow key={doc.id} doc={doc} />
                ))}
                <li className={clsx(styles.document, styles.documentNone)}>
                  <span className={styles.documentKind} aria-hidden="true">
                    —
                  </span>
                  No test system connected
                </li>
              </ul>
            </Panel>
            <Panel title="Each connection will need">
              <ul className={styles.credentials}>
                {draft.credentialFields.map((field) => (
                  <li key={field}>{field}</li>
                ))}
              </ul>
            </Panel>
            <Caption as="p">
              The assistant never sees passwords or customer data. Nothing it drafts is used until you approve
              it.
            </Caption>
          </Stack>
        }
      />
      {discarding && (
        <DiscardDraftDialog
          typeName={draft.typeName}
          onClose={() => {
            setDiscarding(false);
          }}
        />
      )}
    </Stack>
  );
}

export function ErpTypeDraftPage() {
  const draft = useQuery(queries.erpTypeAssistantDraft());
  return (
    <Page>
      <QueryState query={draft}>{(d) => <DraftView draft={d} />}</QueryState>
    </Page>
  );
}
