import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Button, Cluster, ErrorText, Field, Panel, TextInput } from "@/components";
import { connectionsApi } from "@/data/connections/api";
import type { ConnectionDetail } from "@/data/connections/types";
import { plural } from "@/lib/format";
import styles from "./Connections.module.css";
import { requestLimitSchema, type RequestLimitValues } from "./schemas";
import { useUpdateConnection } from "./useUpdateConnection";
import { describeLimit, describePolling } from "./wording";

function LimitForm({ connection, onDone }: { connection: ConnectionDetail; onDone: () => void }) {
  const save = useUpdateConnection(connectionsApi.setRequestLimit);
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<RequestLimitValues>({
    resolver: zodResolver(requestLimitSchema),
    defaultValues: { maxConcurrent: connection.requestLimit.maxConcurrent },
  });
  return (
    <form
      className={styles.limitForm}
      noValidate
      onSubmit={(e) => {
        void handleSubmit(({ maxConcurrent }) => {
          save.mutate({ connectionId: connection.id, maxConcurrent }, { onSuccess: onDone });
        })(e);
      }}
    >
      <Field label="Requests at once" hint={errors.maxConcurrent?.message ?? "Between 1 and 20"}>
        <TextInput
          type="number"
          min={1}
          max={20}
          className={styles.narrow}
          aria-invalid={Boolean(errors.maxConcurrent)}
          {...register("maxConcurrent", { valueAsNumber: true })}
        />
      </Field>
      <Cluster>
        <Button type="submit" variant="primary" disabled={save.isPending}>
          {save.isPending ? "Saving…" : "Save limit"}
        </Button>
        <Button onClick={onDone}>Cancel</Button>
      </Cluster>
      {save.error && (
        <p role="alert">
          <ErrorText>Couldn't save. {save.error.message}</ErrorText>
        </p>
      )}
    </form>
  );
}

export function RequestLimitPanel({ connection }: { connection: ConnectionDetail }) {
  const [editing, setEditing] = useState(false);
  const { requestLimit, polling } = connection;
  return (
    <Panel
      title="Request limit and status checks"
      actions={
        !editing && (
          <Button
            onClick={() => {
              setEditing(true);
            }}
          >
            Change limit
          </Button>
        )
      }
    >
      <p className={styles.text}>
        At most <strong>{plural(requestLimit.maxConcurrent, "request")} at once</strong> to this {connection.typeShortName}{" "}
        system (your setting). Now: {describeLimit(requestLimit)}.
      </p>
      {editing && (
        <LimitForm
          connection={connection}
          onDone={() => {
            setEditing(false);
          }}
        />
      )}
      <p className={styles.polling}>
        <strong>Status checks:</strong> {describePolling(polling)}
      </p>
    </Panel>
  );
}
