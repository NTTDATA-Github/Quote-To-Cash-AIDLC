import type { ReactNode } from "react";
import styles from "./Table.module.css";

/**
 * A bordered, horizontally scrollable data table.
 * `label` names the table for assistive technology. Pass a visually hidden header for
 * action columns, for example `<span className="visually-hidden">Actions</span>`.
 */
export function Table({
  label,
  headers,
  children,
}: {
  label: string;
  headers: ReactNode[];
  children: ReactNode;
}) {
  return (
    <div className={styles.wrap}>
      <table className={styles.table} aria-label={label}>
        <thead>
          <tr>
            {headers.map((h, i) => (
              // Headers are fixed per table, so their position is a stable key.
              <th key={i} scope="col">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
