import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Check, X } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import {
  AssistantPrompt,
  Button,
  Caption,
  Cluster,
  Code,
  Dialog,
  ErrorText,
  Field,
  Panel,
  SparkleIcon,
  TextInput,
} from "@/components";
import { connectionsApi } from "@/data/connections/api";
import type {
  ChatTurn,
  ConnectionChangeProposal,
  ConnectionDetail,
  OwnChange,
} from "@/data/connections/types";
import { describeRule } from "@/data/mapping/api";
import styles from "./Connections.module.css";
import { changeDescriptionSchema, type ChangeDescriptionValues } from "./schemas";
import { useUpdateConnection } from "./useUpdateConnection";
import { changeCaption } from "./wording";

function EditChangeForm({
  change,
  connectionId,
  onDone,
}: {
  change: OwnChange;
  connectionId: string;
  onDone: () => void;
}) {
  const save = useUpdateConnection(connectionsApi.updateOwnChange);
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<ChangeDescriptionValues>({
    resolver: zodResolver(changeDescriptionSchema),
    defaultValues: { description: change.description },
  });
  return (
    <form
      className={styles.changeForm}
      noValidate
      onSubmit={(e) => {
        void handleSubmit(({ description }) => {
          save.mutate({ connectionId, changeId: change.id, description }, { onSuccess: onDone });
        })(e);
      }}
    >
      <Field
        label="Change description"
        hint={errors.description?.message ?? "Saving sends the change for approval again."}
      >
        <TextInput maxLength={200} aria-invalid={Boolean(errors.description)} {...register("description")} />
      </Field>
      {save.error && (
        <p role="alert">
          <ErrorText>Couldn't save. {save.error.message}</ErrorText>
        </p>
      )}
      <Cluster>
        <Button type="submit" variant="primary" disabled={save.isPending}>
          {save.isPending ? "Saving…" : "Save"}
        </Button>
        <Button onClick={onDone}>Cancel</Button>
      </Cluster>
    </form>
  );
}

function RemoveChangeDialog({
  change,
  connection,
  onClose,
}: {
  change: OwnChange;
  connection: ConnectionDetail;
  onClose: () => void;
}) {
  const remove = useUpdateConnection(connectionsApi.removeOwnChange);
  return (
    <Dialog
      title="Remove this change?"
      description={`"${change.description}" stops applying to ${connection.name}. Orders use the standard ${connection.typeName} setup for it again.`}
      onClose={onClose}
    >
      {remove.error && (
        <p role="alert">
          <ErrorText>Couldn't remove it. {remove.error.message}</ErrorText>
        </p>
      )}
      <Cluster>
        <Button
          variant="danger"
          disabled={remove.isPending}
          onClick={() => {
            remove.mutate({ connectionId: connection.id, changeId: change.id }, { onSuccess: onClose });
          }}
        >
          {remove.isPending ? "Removing…" : "Remove"}
        </Button>
        <Button onClick={onClose}>Keep it</Button>
      </Cluster>
    </Dialog>
  );
}

function FixWithAssistant({ connection }: { connection: ConnectionDetail }) {
  // Real extraction (BE-02): every message goes to the operator GraphQL API's
  // connection-override chat extraction, against the real, currently-effective field
  // overrides for this connection — shown below, never applied until "Add as a change" is
  // clicked — or an honest clarifying question when it can't. `history` gives a
  // clarification's answer context (e.g. "no cost center" -> "what value?" -> "1000")
  // without turning this box into a chat transcript (FE-14 keeps its inline-review shape).
  const [history, setHistory] = useState<ChatTurn[]>([]);
  const [savedNote, setSavedNote] = useState<string | null>(null);
  const propose = useMutation({
    mutationFn: (request: string) =>
      connectionsApi.proposeConnectionChange({ connectionId: connection.id, request, history }),
    onSuccess: (reply, request) => {
      const clarification = reply.clarification;
      if (clarification) {
        setHistory((prev) => [
          ...prev,
          { role: "user", text: request },
          { role: "assistant", text: clarification },
        ]);
      }
    },
  });
  const add = useMutation({
    mutationFn: (change: ConnectionChangeProposal) =>
      connectionsApi.addProposedChange({ connectionId: connection.id, change }),
    onSuccess: () => {
      setSavedNote("Saved as a draft for this connection. It waits for approval before orders use it.");
      setHistory([]);
      propose.reset();
    },
  });
  const proposal = propose.data?.proposal ?? null;
  const clarification = propose.data?.clarification ?? null;
  return (
    <div className={styles.assistant}>
      <h3 className={styles.assistantTitle}>
        <SparkleIcon />
        Fix something for this connection
      </h3>
      <AssistantPrompt
        label={`Describe the change for ${connection.name}`}
        placeholder={`e.g. ${connection.typeShortName} rejects orders without a shipping condition here. Send 01.`}
        submitLabel="Propose change"
        pending={propose.isPending}
        onSubmit={(request) => {
          add.reset();
          setSavedNote(null);
          propose.mutate(request);
        }}
      />
      {propose.isError && (
        <p role="alert">
          <ErrorText>{propose.error.message}</ErrorText>
        </p>
      )}
      {clarification && !proposal && <p role="status">{clarification}</p>}
      {proposal && (
        <section className={styles.proposal} aria-label="Proposed change">
          <p>
            Change <Code>{proposal.target}</Code> for <strong>{proposal.connectionName} only</strong>: from{" "}
            <Code>{describeRule(proposal.oldTransform, proposal.oldRule)}</Code> to{" "}
            <Code>{describeRule(proposal.newTransform, proposal.newRule)}</Code>. Other{" "}
            {proposal.typeShortName} connections are not affected.
          </p>
          <Caption as="p">
            {proposal.why} (confidence {proposal.confidence}%)
          </Caption>
          {proposal.overridesLiveChange && (
            <p role="alert">
              <ErrorText>
                This connection's current override is already live — saving edits a new draft only; it won't
                reach real orders until that draft is approved again.
              </ErrorText>
            </p>
          )}
          {proposal.checks.length > 0 && (
            <ul className={styles.proposalChecks} aria-label="Checks on the proposal">
              {proposal.checks.map((c) => (
                <li key={c.label}>
                  <span className={c.passed ? styles.ok : styles.bad} aria-hidden="true">
                    {c.passed ? <Check size={14} /> : <X size={14} />}
                  </span>{" "}
                  <span className="visually-hidden">{c.passed ? "Passed:" : "Failed:"}</span> {c.label}
                </li>
              ))}
            </ul>
          )}
          {add.isError && (
            <p role="alert">
              <ErrorText>Couldn't add it. {add.error.message}</ErrorText>
            </p>
          )}
          <Cluster>
            <Button
              variant="primary"
              disabled={add.isPending}
              onClick={() => {
                add.mutate(proposal);
              }}
            >
              {add.isPending ? "Saving…" : "Add as a change for this connection"}
            </Button>
            <Button
              onClick={() => {
                propose.reset();
                setHistory([]);
              }}
            >
              Discard
            </Button>
          </Cluster>
        </section>
      )}
      {savedNote && <p role="status">{savedNote}</p>}
      <Caption as="p">
        The assistant proposes; you decide. Changes wait for approval before orders use them.
      </Caption>
    </div>
  );
}

type Action = { kind: "none" } | { kind: "edit"; changeId: string } | { kind: "remove"; change: OwnChange };

export function OwnChanges({ connection }: { connection: ConnectionDetail }) {
  const [action, setAction] = useState<Action>({ kind: "none" });
  const close = () => {
    setAction({ kind: "none" });
  };
  return (
    <Panel title="Its own changes">
      <p className={styles.text}>
        This connection runs the{" "}
        <Link to="/setup/erp-types/$typeId" params={{ typeId: connection.typeId }}>
          {connection.typeName} setup
        </Link>{" "}
        (v{connection.typeVersion}), shared by all {connection.typeShortName} connections
        {connection.ownChanges.length > 0
          ? `, with these changes on top. They apply to ${connection.name} only.`
          : ". It has no changes of its own."}
      </p>
      {connection.ownChanges.length > 0 && (
        <ul className={styles.changes} aria-label={`Changes for ${connection.name}`}>
          {connection.ownChanges.map((change) => (
            <li key={change.id} className={styles.change}>
              {action.kind === "edit" && action.changeId === change.id ? (
                <EditChangeForm change={change} connectionId={connection.id} onDone={close} />
              ) : (
                <>
                  <div>
                    <div className={styles.changeTitle}>{change.description}</div>
                    <Caption>{changeCaption(change)}</Caption>
                  </div>
                  <Cluster gap="xs">
                    <Button
                      aria-label={`Edit: ${change.description}`}
                      onClick={() => {
                        setAction({ kind: "edit", changeId: change.id });
                      }}
                    >
                      Edit
                    </Button>
                    <Button
                      aria-label={`Remove: ${change.description}`}
                      onClick={() => {
                        setAction({ kind: "remove", change });
                      }}
                    >
                      Remove
                    </Button>
                  </Cluster>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      {action.kind === "remove" && (
        <RemoveChangeDialog change={action.change} connection={connection} onClose={close} />
      )}
      <FixWithAssistant key={connection.id} connection={connection} />
    </Panel>
  );
}
