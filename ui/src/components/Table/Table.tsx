import { clsx } from "clsx";
import type { ReactNode } from "react";
import styles from "./Table.module.css";

/**
 * A bordered, horizontally scrollable data table.
 * `label` names the table for assistive technology. Pass a visually hidden header for
 * action columns, for example `<span className="visually-hidden">Actions</span>`.
 * Pass `stickyHeader` for a table whose rows can exceed one screen height, so the column
 * labels stay visible while its body scrolls.
 */
export function Table({
  label,
  headers,
  stickyHeader,
  children,
}: {
  label: string;
  headers: ReactNode[];
  stickyHeader?: boolean;
  children: ReactNode;
}) {
  return (
    <div className={clsx(styles.wrap, stickyHeader && styles.scrolling)}>
      <table className={styles.table} aria-label={label}>
        <thead className={clsx(stickyHeader && styles.stickyHead)}>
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
