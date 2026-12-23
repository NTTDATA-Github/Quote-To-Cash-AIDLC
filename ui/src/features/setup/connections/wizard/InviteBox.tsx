import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Button, ErrorText, TextInput } from "@/components";
import { connectionsApi } from "@/data/connections/api";
import { inviteSchema, type InviteValues } from "./schemas";
import styles from "./Wizard.module.css";

/**
 * Invites a colleague to finish the sign-in step. It is not a <form> of its own, so it can
 * sit inside a step's form; Enter sends the invite instead of submitting the step.
 */
export function InviteBox({ draftId }: { draftId: string }) {
  const invite = useMutation({ mutationFn: connectionsApi.sendSignInInvite });
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<InviteValues>({ resolver: zodResolver(inviteSchema), defaultValues: { email: "" } });
  const send = handleSubmit(({ email }) => {
    invite.mutate({ draftId, email });
  });
  return (
    <div className={styles.inviteBox}>
      <div className={styles.inviteRow}>
        <TextInput
          type="email"
          placeholder="it.admin@example.com"
          aria-label="Colleague's email"
          aria-invalid={Boolean(errors.email)}
          className={styles.grow}
          {...register("email", {
            onChange: () => {
              invite.reset();
            },
          })}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              void send(e);
            }
          }}
        />
        <Button
          disabled={invite.isPending}
          onClick={(e) => {
            void send(e);
          }}
        >
          {invite.isPending ? "Sending…" : "Send invite"}
        </Button>
      </div>
      {errors.email && <ErrorText>{errors.email.message}</ErrorText>}
      {invite.error && (
        <p role="alert">
          <ErrorText>Couldn't send it. {invite.error.message}</ErrorText>
        </p>
      )}
      {invite.data && (
        <p role="status" className={styles.ok}>
          Invite sent to {invite.data.email}. The link opens only the sign-in step and expires after 72 hours.
        </p>
      )}
    </div>
  );
}
