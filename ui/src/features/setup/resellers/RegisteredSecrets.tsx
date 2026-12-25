import { TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Button, Code, Label } from "@/components";
import type { RegisteredReseller } from "@/data/resellers/types";
import styles from "./Resellers.module.css";

type CopyState = "idle" | "copied" | "failed";

function SecretRow({ label, value }: { label: string; value: string }) {
  const [state, setState] = useState<CopyState>("idle");
  return (
    <div className={styles.secret}>
      <Label>{label}</Label>
      <div className={styles.secretRow}>
        <span className={styles.secretValue}>
          <Code tone="plain">{value}</Code>
        </span>
        <Button
          size="small"
          aria-label={`Copy ${label}`}
          onClick={() => {
            navigator.clipboard.writeText(value).then(
              () => {
                setState("copied");
              },
              () => {
                setState("failed");
              },
            );
          }}
        >
          Copy
        </Button>
      </div>
      {state !== "idle" && (
        <span role="status" className={state === "copied" ? styles.ok : styles.bad}>
          {state === "copied" ? `${label} copied.` : "Couldn't copy. Select it and copy it by hand."}
        </span>
      )}
    </div>
  );
}

/** The API key and signing secret, shown once right after registration. */
export function RegisteredSecrets({ result, onDone }: { result: RegisteredReseller; onDone: () => void }) {
  return (
    <div className={styles.done}>
      <p className={styles.warning} role="note">
        <TriangleAlert aria-hidden="true" size={14} className={styles.warningIcon} />
        This is the only time you can see them. We keep only a fingerprint, so if they are lost you have to
        create new ones.
      </p>
      {result.apiKey && <SecretRow label="API key" value={result.apiKey} />}
      {result.signingSecrets.map((s) => (
        <SecretRow key={s.url} label={`Signing secret for ${s.url}`} value={s.secret} />
      ))}
      <div className={styles.footer}>
        <Button variant="primary" onClick={onDone}>
          Done
        </Button>
      </div>
    </div>
  );
}
