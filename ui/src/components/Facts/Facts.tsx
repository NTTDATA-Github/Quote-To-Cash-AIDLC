import type { ReactNode } from "react";
import styles from "./Facts.module.css";

export interface Fact {
  term: string;
  value: ReactNode;
}

/** Label and value pairs, laid out in columns that wrap. */
export function Facts({ items, columns = "auto" }: { items: Fact[]; columns?: "auto" | "one" }) {
  return (
    <dl className={columns === "one" ? styles.one : styles.auto}>
      {items.map((f) => (
        <div key={f.term} className={styles.item}>
          <dt>{f.term}</dt>
          <dd>{f.value}</dd>
        </div>
      ))}
    </dl>
  );
}
