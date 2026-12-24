import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, ButtonLink, Caption, Cluster, Code, ErrorText, Panel, TextInput } from "@/components";
import { resellersApi } from "@/data/resellers/api";
import { MAX_ENDPOINTS, type Endpoint, type ResellerDetail } from "@/data/resellers/types";
import styles from "./Resellers.module.css";
import { useSaveReseller } from "./useSaveReseller";
import { urlSchema } from "./validation";
import { endpointBadge, endpointLine, testResultText } from "./wording";

/** A one-field https URL form, used to edit and to add an endpoint. */
function UrlForm({
  label,
  initial,
  submitLabel,
  pending,
  serverError,
  onSubmit,
  onCancel,
}: {
  label: string;
  initial: string;
  submitLabel: string;
  pending: boolean;
  serverError: string | undefined;
  onSubmit: (url: string) => void;
  onCancel: () => void;
}) {
  const [url, setUrl] = useState(initial);
  const [problem, setProblem] = useState<string | null>(null);
  const message = problem ?? serverError;
  return (
    <form
      className={styles.inlineForm}
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        const parsed = urlSchema.safeParse(url);
        if (!parsed.success) {
          setProblem(parsed.error.issues[0]?.message ?? "Check the address.");
          return;
        }
        onSubmit(parsed.data);
      }}
    >
      <TextInput
        mono
        className={styles.grow}
        aria-label={label}
        aria-invalid={problem !== null}
        placeholder="https://reseller.example/webhooks/orders"
        maxLength={2000}
        value={url}
        onChange={(e) => {
          setUrl(e.target.value);
          setProblem(null);
        }}
      />
      <Button type="submit" variant="primary" disabled={pending}>
        {submitLabel}
      </Button>
      <Button onClick={onCancel}>Cancel</Button>
      {message && (
        <span role="alert" className={styles.fullRow}>
          <ErrorText>{message}</ErrorText>
        </span>
      )}
    </form>
  );
}

function EndpointCard({ resellerId, endpoint }: { resellerId: string; endpoint: Endpoint }) {
  const save = useSaveReseller();
  const [editing, setEditing] = useState(false);
  const ref = { resellerId, endpointId: endpoint.id };
  const test = useMutation({ mutationFn: () => resellersApi.testEndpoint(ref) });
  const pause = useMutation({
    mutationFn: (paused: boolean) => resellersApi.setEndpointPaused({ ...ref, paused }),
    onSuccess: save,
  });
  const edit = useMutation({
    mutationFn: (url: string) => resellersApi.updateEndpoint({ ...ref, url }),
    onSuccess: (saved) => {
      save(saved);
      setEditing(false);
    },
  });
  const badge = endpointBadge(endpoint.state);
  const paused = endpoint.state.kind === "paused";

  return (
    <li className={styles.endpoint} aria-label={endpoint.url}>
      <div className={styles.endpointHead}>
        <Code>{endpoint.url}</Code>
        <Badge tone={badge.tone}>{badge.label}</Badge>
      </div>
      <p>{endpointLine(endpoint.state)}</p>
      {editing ? (
        <UrlForm
          label="Endpoint URL"
          initial={endpoint.url}
          submitLabel="Save"
          pending={edit.isPending}
          serverError={edit.error?.message}
          onSubmit={(url) => {
            edit.mutate(url);
          }}
          onCancel={() => {
            setEditing(false);
          }}
        />
      ) : (
        <Cluster>
          <Button
            disabled={test.isPending}
            onClick={() => {
              test.mutate();
            }}
          >
            {test.isPending ? "Sending…" : "Send a test update"}
          </Button>
          <Button
            onClick={() => {
              edit.reset();
              setEditing(true);
            }}
          >
            Edit
          </Button>
          <Button
            disabled={pause.isPending}
            onClick={() => {
              pause.mutate(!paused);
            }}
          >
            {paused ? "Resume endpoint" : "Pause endpoint"}
          </Button>
          {endpoint.state.kind === "failing" && <ButtonLink to="/conflicts">See in Conflicts</ButtonLink>}
        </Cluster>
      )}
      {test.data && (
        <p role="status" className={test.data.ok ? styles.ok : styles.bad}>
          {testResultText(test.data)}
        </p>
      )}
      {(test.error ?? pause.error) && (
        <p role="alert">
          <ErrorText>{(test.error ?? pause.error)?.message}</ErrorText>
        </p>
      )}
    </li>
  );
}

export function EndpointsPanel({ reseller }: { reseller: ResellerDetail }) {
  const save = useSaveReseller();
  const [adding, setAdding] = useState(false);
  const add = useMutation({
    mutationFn: (url: string) => resellersApi.addEndpoint({ resellerId: reseller.id, url }),
    onSuccess: (saved) => {
      save(saved);
      setAdding(false);
    },
  });
  const full = reseller.endpoints.length >= MAX_ENDPOINTS;

  return (
    <Panel
      title="Where we send updates"
      actions={
        <Button
          disabled={full || adding}
          onClick={() => {
            add.reset();
            setAdding(true);
          }}
        >
          Add endpoint
        </Button>
      }
    >
      {reseller.endpoints.length === 0 && !adding && (
        <Caption as="p">No endpoints yet. They get no updates until you add one.</Caption>
      )}
      {reseller.endpoints.length > 0 && (
        <ul className={styles.endpoints} aria-label="Endpoints">
          {reseller.endpoints.map((e) => (
            <EndpointCard key={e.id} resellerId={reseller.id} endpoint={e} />
          ))}
        </ul>
      )}
      {adding && (
        <UrlForm
          label="New endpoint URL"
          initial=""
          submitLabel="Add"
          pending={add.isPending}
          serverError={add.error?.message}
          onSubmit={(url) => {
            add.mutate(url);
          }}
          onCancel={() => {
            setAdding(false);
          }}
        />
      )}
      <Caption as="p">
        {full && `Up to ${MAX_ENDPOINTS} endpoints. `}Every update is signed (HMAC-SHA256
        {reseller.signingSecretEnding && <>, secret ending ••{reseller.signingSecretEnding}</>}). Endpoints
        that fail for 24 hours are paused, and you are told.
      </Caption>
    </Panel>
  );
}
