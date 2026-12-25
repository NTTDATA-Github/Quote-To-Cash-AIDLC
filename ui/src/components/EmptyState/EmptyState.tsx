import type { ReactNode } from "react";
import styles from "./EmptyState.module.css";

/**
 * A designed "there's nothing here yet" moment: icon, short heading, one line of
 * explanation, and an optional primary action (e.g. "Clear filters", "Add subsidiary").
 * Use it in place of a bare "No X" sentence.
 */
export function EmptyState({
  icon = "∅",
  heading,
  children,
  action,
}: {
  /** A single glyph, matching the rest of the app's icon-free, Unicode-glyph convention. */
  icon?: string;
  heading: ReactNode;
  /** One line of explanation. */
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className={styles.empty}>
      <span className={styles.icon} aria-hidden="true">
        {icon}
      </span>
      <p className={styles.heading}>{heading}</p>
      {children && <p className={styles.text}>{children}</p>}
      {action && <div className={styles.action}>{action}</div>}
    </div>
  );
}
