import { clsx } from "clsx";
import { useId, type ReactNode } from "react";
import styles from "./Panel.module.css";

interface PanelProps {
  title?: ReactNode;
  actions?: ReactNode;
  /** Remove padding, for panels whose content is a full-width list. */
  flush?: boolean;
  /** The one consistent accent treatment for every AI-assisted box (PL-04) — a tinted
   * background and border in the `--acc`/`--accs` tokens, distinct from an ordinary panel. */
  accent?: boolean;
  children: ReactNode;
}

/** A titled card section. The title labels the section for assistive technology. */
export function Panel({ title, actions, flush, accent, children }: PanelProps) {
  const titleId = useId();
  return (
    <section
      className={clsx(styles.panel, flush && styles.flush, accent && styles.accent)}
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
