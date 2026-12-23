import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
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
  TextInput,
} from "@/components";
import { connectionsApi } from "@/data/connections/api";
import type { ConnectionDetail, OwnChange } from "@/data/connections/types";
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
  const propose = useMutation({ mutationFn: connectionsApi.proposeConnectionChange });
  const add = useUpdateConnection(connectionsApi.addProposedChange);
  const proposal = propose.data;
  return (
    <div className={styles.assistant}>
      <h3 className={styles.assistantTitle}>Fix something for this connection</h3>
      <AssistantPrompt
        label={`Describe the change for ${connection.name}`}
        placeholder={`e.g. ${connection.typeShortName} rejects orders without a shipping condition here. Send 01.`}
        submitLabel="Propose change"
        pending={propose.isPending}
        onSubmit={(request) => {
          add.reset();
          propose.mutate({ connectionId: connection.id, request });
        }}
      />
      {propose.error && (
        <p role="alert">
          <ErrorText>{propose.error.message}</ErrorText>
        </p>
      )}
      {proposal && (
        <section className={styles.proposal} aria-label="Proposed change">
          <p>
            I'll add <Code>{proposal.field}</Code> = <Code>{proposal.value}</Code> to orders sent to{" "}
            <strong>{proposal.connectionName} only</strong>. Other {proposal.typeShortName} connections are not
            affected.
          </p>
          <code className={styles.diff}>{proposal.diff}</code>
          <ul className={styles.proposalChecks} aria-label="Checks on the proposal">
            {proposal.checks.map((c) => (
              <li key={c.label}>
                <span className={c.passed ? styles.ok : styles.bad} aria-hidden="true">
                  {c.passed ? "✓" : "✕"}
                </span>{" "}
                <span className="visually-hidden">{c.passed ? "Passed:" : "Failed:"}</span> {c.label}
              </li>
            ))}
          </ul>
          {add.error && (
            <p role="alert">
              <ErrorText>Couldn't add it. {add.error.message}</ErrorText>
            </p>
          )}
          <Cluster>
            <Button
              variant="primary"
              disabled={add.isPending}
              onClick={() => {
                add.mutate(
                  { proposalId: proposal.id },
                  {
                    onSuccess: () => {
                      propose.reset();
                    },
                  },
                );
              }}
            >
              Add as a change for this connection
            </Button>
            <Button
              onClick={() => {
                propose.reset();
              }}
            >
              Discard
            </Button>
          </Cluster>
        </section>
      )}
      {add.isSuccess && !proposal && (
        <p role="status">Added to its own changes. It waits for approval before orders use it.</p>
      )}
      <Caption as="p">The assistant proposes; you decide. Changes wait for approval before orders use them.</Caption>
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
