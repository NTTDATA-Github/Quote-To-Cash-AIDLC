import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { clsx } from "clsx";
import { Check, TriangleAlert, X } from "lucide-react";
import { useEffect, useId, useState } from "react";
import { Button, Caption, CodeBlock, ErrorText } from "@/components";
import { connectionsApi } from "@/data/connections/api";
import { connectionKeys } from "@/data/connections/queries";
import type { DryRunCheck } from "@/data/connections/types";
import { toWizardStep } from "./search";
import type { StepProps } from "./useStepSave";
import styles from "./Wizard.module.css";
import { WizardFooter } from "./WizardFooter";

const MARK: Record<DryRunCheck["outcome"], { icon: typeof Check; word: string; className?: string }> = {
  passed: { icon: Check, word: "Passed:" },
  warning: { icon: TriangleAlert, word: "Warning:", className: styles.checkWarning },
  failed: { icon: X, word: "Failed:", className: styles.checkFailed },
};

export function StepTestGoLive({ draft, type }: StepProps) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [showRequest, setShowRequest] = useState(false);
  const receivesId = useId();
  const dryRun = useMutation({ mutationFn: connectionsApi.dryRun });
  const { mutate: runDryRun } = dryRun;
  const goLive = useMutation({
    mutationFn: connectionsApi.goLive,
    onSuccess: (detail) => {
      queryClient.setQueryData(connectionKeys.detail(detail.id), detail);
      queryClient.removeQueries({ queryKey: connectionKeys.draft(draft.id) });
      void queryClient.invalidateQueries({ queryKey: connectionKeys.list });
      void navigate({ to: "/setup/connections/$connectionId", params: { connectionId: detail.id } });
    },
  });

  useEffect(() => {
    runDryRun(draft.id);
  }, [runDryRun, draft.id]);

  const result = dryRun.data;
  const blocked = !result || result.checks.some((c) => c.outcome === "failed");
  const erp = type.shortName;

  return (
    <form
      className={styles.stepForm}
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        if (!blocked) goLive.mutate(draft.id);
      }}
    >
      <div>
        <h1 className={styles.stepTitle}>Try it with a test order</h1>
        <p className={styles.stepIntro}>
          We walk a sample order through every step. Nothing reaches your {erp}.
        </p>
      </div>
      {dryRun.isPending && (
        <Caption as="p">
          <span role="status">Running the test order…</span>
        </Caption>
      )}
      {dryRun.error && (
        <p role="alert">
          <ErrorText>The test order couldn't run. {dryRun.error.message}</ErrorText>
        </p>
      )}
      {result && (
        <>
          <ol className={styles.checklist} aria-label="Test order checks">
            {result.checks.map((check) => {
              const mark = MARK[check.outcome];
              const Icon = mark.icon;
              const fixStep = check.fixStep === undefined ? undefined : toWizardStep(check.fixStep);
              return (
                <li key={check.label} className={clsx(styles.checkItem, mark.className)}>
                  <span className={styles.checkMark} aria-hidden="true">
                    <Icon size={14} />
                  </span>
                  <span>
                    <span className="visually-hidden">{mark.word} </span>
                    {check.label}
                    {fixStep && check.outcome !== "passed" && (
                      <>
                        {" "}
                        <Link to="/setup/connections/new" search={{ step: fixStep, draftId: draft.id }}>
                          Fix it
                        </Link>
                      </>
                    )}
                  </span>
                </li>
              );
            })}
          </ol>
          <section className={styles.receives} aria-labelledby={receivesId}>
            <h2 id={receivesId} className={styles.receivesTitle}>
              What your {erp} will receive
            </h2>
            <dl className={styles.receivesGrid}>
              {result.receives.map((r) => {
                const fromStep = r.fromStep === undefined ? undefined : toWizardStep(r.fromStep);
                return (
                  <div key={r.label}>
                    <dt>{r.label}</dt>
                    <dd>
                      {r.value}
                      {fromStep && (
                        <Link
                          to="/setup/connections/new"
                          search={{ step: fromStep, draftId: draft.id }}
                          className={styles.fromStep}
                        >
                          from step {fromStep}
                        </Link>
                      )}
                    </dd>
                  </div>
                );
              })}
            </dl>
            <button
              type="button"
              className={styles.linkButton}
              aria-expanded={showRequest}
              onClick={() => {
                setShowRequest(!showRequest);
              }}
            >
              {showRequest ? "Hide the technical request" : "Show the technical request"}
            </button>
            {showRequest && (
              <div className={styles.request}>
                <CodeBlock label="Technical request">{result.request}</CodeBlock>
              </div>
            )}
          </section>
          <div className={styles.row}>
            <Button
              size="small"
              disabled={dryRun.isPending}
              onClick={() => {
                runDryRun(draft.id);
              }}
            >
              Run the test order again
            </Button>
            {blocked && <Caption>Fix the failed checks to go live.</Caption>}
          </div>
        </>
      )}
      <WizardFooter
        step={6}
        draftId={draft.id}
        pending={goLive.isPending}
        error={goLive.error ? `Couldn't go live. ${goLive.error.message}` : undefined}
        submitLabel="Go live"
        pendingLabel="Going live…"
        disabled={blocked}
      />
    </form>
  );
}
