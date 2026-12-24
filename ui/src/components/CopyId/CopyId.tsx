import { useState } from "react";
import { Button } from "../Button/Button";
import { Code } from "../Text/Text";
import styles from "./CopyId.module.css";

/** A raw internal ID, tucked behind a disclosure instead of shown at full visual weight. */
export function CopyId({ label, id }: { label: string; id: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <details className={styles.details}>
      <summary className={styles.summary}>{label} ID</summary>
      <span className={styles.row}>
        <Code>{id}</Code>
        <Button
          size="small"
          onClick={() => {
            void navigator.clipboard.writeText(id).then(() => {
              setCopied(true);
              setTimeout(() => {
                setCopied(false);
              }, 1500);
            });
          }}
        >
          {copied ? "Copied" : "Copy"}
        </Button>
      </span>
    </details>
  );
}
