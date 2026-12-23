import { clsx } from "clsx";
import type { ReactNode } from "react";
import styles from "./Wizard.module.css";

/** A large toggle button for picking one of a few options. */
export function ChoiceCard({
  selected,
  onSelect,
  title,
  children,
}: {
  selected: boolean;
  onSelect: () => void;
  title: ReactNode;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      className={clsx(styles.choice, selected && styles.choiceOn)}
      onClick={onSelect}
    >
      <span className={styles.choiceTitle}>{title}</span>
      <span className={styles.choiceText}>{children}</span>
    </button>
  );
}
