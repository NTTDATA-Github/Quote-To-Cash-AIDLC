import { clsx } from "clsx";
import styles from "./SparkleIcon.module.css";

/** Marks every AI-assisted entry point with the same icon, in the assistant accent color
 * (PL-04) — the ERP type Overview change box, the connection-level "Propose change" box,
 * and Field Mapping's "Ask about this mapping" panel. */
export function SparkleIcon({ className }: { className?: string }) {
  return (
    <svg
      className={clsx(styles.icon, className)}
      width="14"
      height="14"
      viewBox="0 0 16 16"
      fill="currentColor"
      aria-hidden="true"
    >
      <path d="M8 1c.3 2.1 1 3.6 2.1 4.6C11.2 6.7 12.6 7.3 15 7.5c-2.4.2-3.8.8-4.9 1.9-1.1 1-1.8 2.5-2.1 4.6-.3-2.1-1-3.6-2.1-4.6C4.8 8.3 3.4 7.7 1 7.5c2.4-.2 3.8-.8 4.9-1.9C7 4.6 7.7 3.1 8 1z" />
    </svg>
  );
}
