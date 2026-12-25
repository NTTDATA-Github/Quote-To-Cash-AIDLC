import { TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "../Button/Button";
import styles from "./ErrorState.module.css";

/**
 * "Something didn't load": icon + heading + the underlying error detail collapsed behind
 * a disclosure (operators troubleshooting a connection will want it; a first-time user
 * doesn't need it in their face) + an optional retry action.
 */
export function ErrorState({
  heading = "Something didn't load",
  detail,
  onRetry,
}: {
  heading?: ReactNode;
  /** The underlying error message, shown only once the disclosure is opened. */
  detail?: string;
  onRetry?: () => void;
}) {
  return (
    <div role="alert" className={styles.error}>
      <TriangleAlert className={styles.icon} size={24} aria-hidden="true" />
      <p className={styles.heading}>{heading}</p>
      {detail && (
        <details className={styles.details}>
          <summary className={styles.summary}>Error detail</summary>
          <p className={styles.detail}>{detail}</p>
        </details>
      )}
      {onRetry && (
        <Button size="small" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
}
