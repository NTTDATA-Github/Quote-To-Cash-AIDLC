import { clsx } from "clsx";
import { useId, type ReactNode } from "react";
import styles from "./Panel.module.css";

interface PanelProps {
  title?: ReactNode;
  actions?: ReactNode;
  /** Remove padding, for panels whose content is a full-width list. */
  flush?: boolean;
  children: ReactNode;
}

/** A titled card section. The title labels the section for assistive technology. */
export function Panel({ title, actions, flush, children }: PanelProps) {
  const titleId = useId();
  return (
    <section
      className={clsx(styles.panel, flush && styles.flush)}
      aria-labelledby={title ? titleId : undefined}
    >
      {(title ?? actions) && (
        <div className={styles.head}>
          {title && <h2 id={titleId}>{title}</h2>}
          {actions && <div className={styles.actions}>{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}
