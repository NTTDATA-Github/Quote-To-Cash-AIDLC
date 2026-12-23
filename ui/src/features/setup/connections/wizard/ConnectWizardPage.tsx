import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getRouteApi, Link, useNavigate } from "@tanstack/react-router";
import { useId, useState } from "react";
import { Button, Caption, Cluster, Dialog, ErrorText, Page, Panel, QueryState } from "@/components";
import { connectionsApi } from "@/data/connections/api";
import { connectionQueries, connectionKeys } from "@/data/connections/queries";
import type { ConnectionDraft, WizardErpType } from "@/data/connections/types";
import { InviteBox } from "./InviteBox";
import type { WizardStep } from "./search";
import { StepChooseErp } from "./StepChooseErp";
import { StepList } from "./StepList";
import { StepMapping } from "./StepMapping";
import { StepNameAddress } from "./StepNameAddress";
import { StepProducts } from "./StepProducts";
import { StepSignIn } from "./StepSignIn";
import { StepSubsidiaries } from "./StepSubsidiaries";
import { shownStep, STEP_INFO, tipFor } from "./steps";
import { StepTestGoLive } from "./StepTestGoLive";
import styles from "./Wizard.module.css";

const route = getRouteApi("/setup/connections/new");

function CancelSetup({ draftId }: { draftId?: string }) {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const leave = () => {
    void navigate({ to: "/setup/connections" });
  };
  const remove = useMutation({
    mutationFn: connectionsApi.deleteDraft,
    onSuccess: (_, id) => {
      queryClient.removeQueries({ queryKey: connectionKeys.draft(id) });
      leave();
    },
  });
  return (
    <>
      <Button
        onClick={() => {
          setOpen(true);
        }}
      >
        Cancel setup
      </Button>
      {open && (
        <Dialog
          title="Cancel this setup?"
          description="What you entered so far is deleted. No connection is created and nothing is sent to your ERP."
          onClose={() => {
            setOpen(false);
          }}
        >
          {remove.error && (
            <p role="alert">
              <ErrorText>Couldn't cancel it. {remove.error.message}</ErrorText>
            </p>
          )}
          <Cluster>
            <Button
              variant="danger"
              disabled={remove.isPending}
              onClick={() => {
                if (draftId) remove.mutate(draftId);
                else leave();
              }}
            >
              {remove.isPending ? "Cancelling…" : "Cancel setup"}
            </Button>
            <Button
              onClick={() => {
                setOpen(false);
              }}
            >
              Keep going
            </Button>
          </Cluster>
        </Dialog>
      )}
    </>
  );
}

function Stuck({ draftId }: { draftId?: string }) {
  const [open, setOpen] = useState(false);
  const titleId = useId();
  return (
    <section className={styles.card} aria-labelledby={titleId}>
      <h2 id={titleId} className={styles.cardTitle}>
        Stuck?
      </h2>
      <p className={styles.cardText}>Invite a colleague from IT to finish the technical steps.</p>
      {draftId ? (
        <button
          type="button"
          className={styles.linkButton}
          onClick={() => {
            setOpen(true);
          }}
        >
          Invite a colleague
        </button>
      ) : (
        <Caption>Pick your ERP first, then you can invite a colleague.</Caption>
      )}
      {open && draftId && (
        <Dialog
          title="Invite a colleague"
          description="They get a one-time link to this setup. It expires after 72 hours."
          onClose={() => {
            setOpen(false);
          }}
        >
          <InviteBox draftId={draftId} />
        </Dialog>
      )}
    </section>
  );
}

function StepBody({
  step,
  draft,
  types,
}: {
  step: WizardStep;
  draft: ConnectionDraft | undefined;
  types: WizardErpType[];
}) {
  const type = draft ? types.find((t) => t.id === draft.typeId) : undefined;
  if (step === 1 || !draft || !type) return <StepChooseErp draft={draft} types={types} />;
  const props = { draft, type };
  switch (step) {
    case 2:
      return <StepNameAddress {...props} />;
    case 3:
      return <StepSignIn {...props} />;
    case 4:
      return <StepSubsidiaries {...props} />;
    case 5:
      return <StepMapping {...props} />;
    case 6:
      return <StepProducts {...props} />;
    case 7:
      return <StepTestGoLive {...props} />;
  }
}

function Wizard({
  requested,
  draft,
  types,
}: {
  requested: WizardStep | undefined;
  draft: ConnectionDraft | undefined;
  types: WizardErpType[];
}) {
  const step = shownStep(requested, draft?.reachedStep);
  const type = draft ? types.find((t) => t.id === draft.typeId) : undefined;
  const tipId = useId();
  return (
    <div className={styles.layout}>
      <StepList current={step} reached={draft?.reachedStep ?? 1} draftId={draft?.id} typeName={type?.name} />
      <section className={styles.main} aria-label={`Step ${step}: ${STEP_INFO[step].label}`}>
        <p className={styles.stepCount}>Step {step} of 7</p>
        <StepBody key={`${draft?.id ?? "new"}-${step}`} step={step} draft={draft} types={types} />
      </section>
      <aside className={styles.aside} aria-label="Help">
        <section className={styles.card} aria-labelledby={tipId}>
          <h2 id={tipId} className={styles.cardTitle}>
            Good to know
          </h2>
          <p className={styles.cardText}>{tipFor(step, type?.shortName ?? "SAP")}</p>
        </section>
        <Stuck draftId={draft?.id} />
      </aside>
    </div>
  );
}

export function ConnectWizardPage() {
  const { step, draftId } = route.useSearch();
  const types = useQuery(connectionQueries.wizardTypes());
  const draft = useQuery({ ...connectionQueries.draft(draftId ?? ""), enabled: draftId !== undefined });
  return (
    <Page>
      <div className={styles.topRow}>
        <Link to="/setup/connections" className={styles.backLink}>
          ← ERP connections
        </Link>
        <span className={styles.saved}>
          <Caption>Progress is saved as you go</Caption>
          <CancelSetup draftId={draft.data?.id} />
        </span>
      </div>
      <QueryState query={types}>
        {(typeList) => {
          if (!draftId) return <Wizard requested={step} draft={undefined} types={typeList} />;
          if (draft.isError) {
            return (
              <Panel title="This setup can't be found">
                <p role="alert">
                  <ErrorText>{draft.error.message}</ErrorText>
                </p>
                <Link to="/setup/connections/new">Start a new setup</Link>
              </Panel>
            );
          }
          return (
            <QueryState query={draft}>
              {(d) => <Wizard requested={step} draft={d} types={typeList} />}
            </QueryState>
          );
        }}
      </QueryState>
    </Page>
  );
}
