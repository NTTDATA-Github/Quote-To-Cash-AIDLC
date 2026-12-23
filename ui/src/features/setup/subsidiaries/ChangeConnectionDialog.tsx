import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Button, Cluster, Dialog, ErrorText, Field, QueryState, Select, TextInput } from "@/components";
import { subsidiariesApi } from "@/data/subsidiaries/api";
import { keys, queries } from "@/data/subsidiaries/queries";
import type { SubsidiaryDetail } from "@/data/subsidiaries/types";
import { todayIso } from "./dates";
import { moveSchema, type MoveFormValues } from "./moveSchema";
import styles from "./Subsidiaries.module.css";

export function ChangeConnectionDialog({
  subsidiary,
  onClose,
}: {
  subsidiary: SubsidiaryDetail;
  onClose: () => void;
}) {
  const connections = useQuery(queries.connections());
  const queryClient = useQueryClient();
  const today = todayIso();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<MoveFormValues>({
    resolver: zodResolver(moveSchema(today)),
    defaultValues: { toConnectionId: "", switchOverOn: today, note: "" },
  });

  const move = useMutation({
    mutationFn: (values: MoveFormValues) =>
      subsidiariesApi.requestMove({ subsidiaryId: subsidiary.id, ...values }),
    onSuccess: (saved) => {
      queryClient.setQueryData(keys.detail(saved.id), saved);
      onClose();
    },
  });

  return (
    <Dialog
      title="Change where orders go"
      description={`${subsidiary.name} uses ${subsidiary.connection.name}. The move needs approval and happens on the switch-over date. Orders already in progress keep reading from the old connection.`}
      onClose={onClose}
    >
      <QueryState query={connections}>
        {(list) => (
          <form
            className={styles.dialogForm}
            noValidate
            onSubmit={(e) => {
              void handleSubmit((values) => {
                move.mutate(values);
              })(e);
            }}
          >
            <Field label="Move to" hint={errors.toConnectionId?.message}>
              <Select aria-invalid={Boolean(errors.toConnectionId)} {...register("toConnectionId")}>
                <option value="">Pick a connection</option>
                {list
                  .filter((c) => c.id !== subsidiary.connection.id)
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
              </Select>
            </Field>
            <Field label="Switch-over date" hint={errors.switchOverOn?.message ?? "Today or later"}>
              <TextInput
                type="date"
                min={today}
                aria-invalid={Boolean(errors.switchOverOn)}
                {...register("switchOverOn")}
              />
            </Field>
            <Field label="Note for the approver" hint={errors.note?.message ?? "Optional"}>
              <TextInput maxLength={500} {...register("note")} />
            </Field>
            {move.error && (
              <p role="alert">
                <ErrorText>Couldn't send it. {move.error.message}</ErrorText>
              </p>
            )}
            <Cluster>
              <Button type="submit" variant="primary" disabled={move.isPending}>
                {move.isPending ? "Sending…" : "Send for approval"}
              </Button>
              <Button onClick={onClose}>Cancel</Button>
            </Cluster>
          </form>
        )}
      </QueryState>
    </Dialog>
  );
}
