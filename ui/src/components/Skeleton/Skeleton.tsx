import { clsx } from "clsx";
import styles from "./Skeleton.module.css";

/** Cycles through a few widths so a block of bars doesn't look like one repeated tile. */
const WIDTHS = [styles.w85, styles.w55, styles.w70, styles.w40];

function Bar({ index }: { index: number }) {
  return <span className={clsx(styles.bar, WIDTHS[index % WIDTHS.length])} />;
}

/**
 * Rows of shimmer bars shaped like a `Table`'s rows. Render in place of `Table`'s
 * `children` while a query is in flight: `<Table ...>{loading ? <TableSkeleton columns={5} /> : rows}</Table>`.
 */
export function TableSkeleton({ columns, rows = 5 }: { columns: number; rows?: number }) {
  return (
    <>
      <tr>
        <td colSpan={columns}>
          <span className="visually-hidden" role="status">
            Loading…
          </span>
        </td>
      </tr>
      {Array.from({ length: rows }, (_, r) => (
        <tr key={r} aria-hidden="true">
          {Array.from({ length: columns }, (_, c) => (
            <td key={c}>
              <Bar index={r + c} />
            </td>
          ))}
        </tr>
      ))}
    </>
  );
}

/** A shimmer block shaped like a detail panel's label/value rows. Render inside a `Panel`. */
export function CardSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className={styles.card}>
      <span className="visually-hidden" role="status">
        Loading…
      </span>
      <span className={clsx(styles.bar, styles.title)} aria-hidden="true" />
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className={styles.cardRow} aria-hidden="true">
          <Bar index={i} />
        </div>
      ))}
    </div>
  );
}
