import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm, useWatch } from "react-hook-form";
import { Button, ErrorText, Field, Select, TextInput } from "@/components";
import { connectionsApi } from "@/data/connections/api";
import type { ConnectionDraft } from "@/data/connections/types";
import { formatDay } from "@/lib/format";
import { sameDay } from "../wording";
import { InviteBox } from "./InviteBox";
import { secretToTestSchema, signInChanged, signInSchema, toSignInPatch, type SignInValues } from "./schemas";
import { useSetDraft, useStepSave, type StepProps } from "./useStepSave";
import styles from "./Wizard.module.css";
import { WizardFooter } from "./WizardFooter";

function savedText(draft: ConnectionDraft, erp: string): string | null {
  const secret = draft.signIn.secret;
  if (!secret) return null;
  const day = sameDay(new Date(secret.savedAt), new Date()) ? "today" : `on ${formatDay(secret.savedAt)}`;
  const by = secret.savedByYou ? "you" : secret.savedBy;
  return `${erp} accepted the login. Secret saved ${day} by ${by}, ending in ••${secret.last4}.`;
}

export function StepSignIn({ draft, type }: StepProps) {
  const save = useStepSave(3);
  const setDraft = useSetDraft();
  // gcTime 0: the mutation's variables (the secret) don't linger in the cache.
  const test = useMutation({ mutationFn: connectionsApi.testDraftSignIn, gcTime: 0 });
  const {
    register,
    control,
    handleSubmit,
    trigger,
    getValues,
    setValue,
    setError,
    clearErrors,
    formState: { errors },
  } = useForm<SignInValues>({
    resolver: zodResolver(signInSchema),
    defaultValues: {
      method: draft.signIn.method,
      loginUrl: draft.signIn.loginUrl,
      appId: draft.signIn.appId,
      secret: "",
      secretExpiresOn: draft.signIn.secretExpiresOn ?? "",
      secretSaved: draft.signIn.secret !== null,
    },
  });
  const method = useWatch({ control, name: "method" });
  const isApp = method === "oauth_client_credentials";
  const saved = savedText(draft, type.shortName);

  const saveAndTest = async () => {
    const fields = isApp ? (["loginUrl", "appId", "secretExpiresOn"] as const) : (["appId", "secretExpiresOn"] as const);
    const ok = await trigger([...fields]);
    const values = getValues();
    const secret = secretToTestSchema.safeParse(values.secret);
    if (!secret.success) {
      setError("secret", { message: secret.error.issues[0]?.message ?? "Enter the secret." });
      return;
    }
    if (!ok) return;
    const { signIn } = toSignInPatch(values);
    if (!signIn) return;
    test.mutate(
      { draftId: draft.id, secret: secret.data, ...signIn },
      {
        onSuccess: (updated) => {
          setDraft(updated);
          setValue("secret", "");
          setValue("secretSaved", true);
          clearErrors(["secret", "secretSaved"]);
          test.reset();
        },
      },
    );
  };

  return (
    <form
      className={styles.stepForm}
      noValidate
      onSubmit={(e) => {
        void handleSubmit((values) => {
          if (signInChanged(values, draft)) {
            setError("secretSaved", { message: "You changed the sign-in details. Save and test sign-in again." });
            return;
          }
          save.mutate({ draftId: draft.id, patch: toSignInPatch(values) });
        })(e);
      }}
    >
      <div>
        <h1 className={styles.stepTitle}>How should we sign in?</h1>
        <p className={styles.stepIntro}>We sign in as a dedicated integration user, never as a person.</p>
      </div>
      <Field label="Sign-in method" hint={`Your ${type.shortName} team will know which one is set up.`}>
        <Select className={styles.big} {...register("method")}>
          <option value="oauth_client_credentials">App login (recommended for {type.shortName})</option>
          <option value="password">Username and password</option>
        </Select>
      </Field>
      {isApp && (
        <Field label="Login address" hint={errors.loginUrl?.message}>
          <TextInput
            className={styles.big}
            type="url"
            aria-invalid={Boolean(errors.loginUrl)}
            {...register("loginUrl")}
          />
        </Field>
      )}
      <Field label={isApp ? "App ID" : "User name"} hint={errors.appId?.message}>
        <TextInput className={styles.big} aria-invalid={Boolean(errors.appId)} {...register("appId")} />
      </Field>
      <div className={styles.group}>
        <div className={styles.inline}>
          <Field
            label={isApp ? "App secret" : "Password"}
            hint={
              errors.secret?.message ??
              "It goes straight into a secure vault. Once saved, nobody can view it, including our support team. You can only replace it."
            }
          >
            <TextInput
              className={styles.big}
              type="password"
              autoComplete="new-password"
              placeholder={draft.signIn.secret ? `Saved, ending in ••${draft.signIn.secret.last4}` : undefined}
              aria-invalid={Boolean(errors.secret)}
              {...register("secret")}
            />
          </Field>
          <Button
            variant="primary"
            disabled={test.isPending}
            onClick={() => {
              void saveAndTest();
            }}
          >
            {test.isPending ? "Testing…" : "Save and test sign-in"}
          </Button>
        </div>
        {test.error && (
          <p role="alert">
            <ErrorText>Sign-in failed. {test.error.message}</ErrorText>
          </p>
        )}
        {saved && (
          <p role="status" className={styles.success}>
            <span className={styles.successMark} aria-hidden="true">
              ✓
            </span>
            {saved}
          </p>
        )}
        {errors.secretSaved && <ErrorText>{errors.secretSaved.message}</ErrorText>}
      </div>
      <Field
        label="When does this secret expire?"
        hint={errors.secretExpiresOn?.message ?? "Optional. We remind you 14 days before, so orders never stop."}
      >
        <TextInput
          type="date"
          className={styles.date}
          aria-invalid={Boolean(errors.secretExpiresOn)}
          {...register("secretExpiresOn")}
        />
      </Field>
      <div className={styles.invite}>
        <svg
          width="22"
          height="22"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          aria-hidden="true"
          className={styles.inviteIcon}
        >
          <circle cx="9" cy="8" r="3.5" />
          <path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6M18 8v6M15 11h6" />
        </svg>
        <div className={styles.inviteText}>
          <h2 className={styles.inviteTitle}>Someone in IT has the secret?</h2>
          <p className={styles.hint}>
            Invite them. They get a one-time link that opens only this sign-in step, and it expires after 72 hours.
            Nobody else sees what they type.
          </p>
          <InviteBox draftId={draft.id} />
        </div>
      </div>
      <WizardFooter step={3} draftId={draft.id} pending={save.isPending} error={save.error?.message} />
    </form>
  );
}
