import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Button, Cluster, Dialog, ErrorText, Field, Stack, TextInput } from "@/components";
import { connectionsApi } from "@/data/connections/api";
import type { ConnectionDetail } from "@/data/connections/types";
import { secretSchema, type SecretValues } from "./schemas";
import { useUpdateConnection } from "./useUpdateConnection";

/** Replaces a connection's secret. The secret is sent once and never shown again. */
export function UpdateSignInDialog({ connection, onClose }: { connection: ConnectionDetail; onClose: () => void }) {
  // gcTime 0: the mutation's variables (the secret) don't linger in the cache.
  const save = useUpdateConnection(connectionsApi.updateSignIn, { gcTime: 0 });
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<SecretValues>({ resolver: zodResolver(secretSchema), defaultValues: { secret: "" } });
  const label = connection.signIn.method === "password" ? "New password" : "New app secret";
  return (
    <Dialog
      title="Update sign-in"
      description={`Replace the secret ${connection.name} uses to sign in to ${connection.typeShortName}.`}
      onClose={onClose}
    >
      <form
        noValidate
        onSubmit={(e) => {
          void handleSubmit(({ secret }) => {
            save.mutate({ connectionId: connection.id, secret }, { onSuccess: onClose });
          })(e);
        }}
      >
        <Stack>
          <Field
            label={label}
            hint={
              errors.secret?.message ??
              "It goes straight into a secure vault. Once saved, nobody can view it, including our support team. You can only replace it."
            }
          >
            <TextInput
              type="password"
              autoComplete="new-password"
              aria-invalid={Boolean(errors.secret)}
              {...register("secret")}
            />
          </Field>
          {save.error && (
            <p role="alert">
              <ErrorText>Couldn't save. {save.error.message}</ErrorText>
            </p>
          )}
          <Cluster>
            <Button type="submit" variant="primary" disabled={save.isPending}>
              {save.isPending ? "Saving…" : "Save secret"}
            </Button>
            <Button onClick={onClose}>Cancel</Button>
          </Cluster>
        </Stack>
      </form>
    </Dialog>
  );
}
