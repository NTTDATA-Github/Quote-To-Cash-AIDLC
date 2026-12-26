/*
 * Pieces shared by the Subsidiaries and Resellers list and detail screens.
 */
import { useId, type ReactNode } from "react";
import { Button, Caption } from "@/components";
import { pageCaption } from "./listing";
import styles from "./parts.module.css";

/** A list on the left and the selected item's detail on the right. */
export function ListDetail({ list, detail }: { list: ReactNode; detail: ReactNode }) {
  return (
    <div className={styles.listDetail}>
      <aside className={styles.list}>{list}</aside>
      <div className={styles.detail}>{detail}</div>
    </div>
  );
}

/** The detail view's title card: name, badges, a line of facts and actions. */
export function DetailHeader({
  title,
  badges,
  subtitle,
  actions,
}: {
  title: string;
  badges: ReactNode;
  subtitle: ReactNode;
  actions: ReactNode;
}) {
  const titleId = useId();
  return (
    <section className={styles.header} aria-labelledby={titleId}>
      <div>
        <div className={styles.titleRow}>
          <h2 id={titleId} className={styles.title}>
            {title}
          </h2>
          {badges}
        </div>
        <div className={styles.subtitle}>{subtitle}</div>
      </div>
      <div className={styles.actions}>{actions}</div>
    </section>
  );
}

/** A filter that is either on or off. */
export function ToggleChip({
  pressed,
  onToggle,
  children,
}: {
  pressed: boolean;
  onToggle: () => void;
  children: ReactNode;
}) {
  return (
    <button type="button" className={styles.chip} aria-pressed={pressed} onClick={onToggle}>
      {children}
    </button>
  );
}

/** "1–8 of 8 subsidiaries" with previous and next page buttons. */
export function Pager({
  page,
  pageSize,
  total,
  noun,
  onPage,
}: {
  page: number;
  pageSize: number;
  total: number;
  noun: string;
  onPage: (page: number) => void;
}) {
  const lastPage = Math.max(0, Math.ceil(total / pageSize) - 1);
  return (
    <div className={styles.pager}>
      <Caption>{pageCaption(page, pageSize, total, noun)}</Caption>
      <span className={styles.pagerButtons}>
        <Button
          size="small"
          aria-label="Previous page"
          disabled={page <= 0}
          onClick={() => {
            onPage(page - 1);
          }}
        >
          ‹
        </Button>
        <Button
          size="small"
          aria-label="Next page"
          disabled={page >= lastPage}
          onClick={() => {
            onPage(page + 1);
          }}
        >
          ›
        </Button>
      </span>
    </div>
  );
}

/** Name and caption inside a NavList row. */
export function RowText({ name, badges, sub }: { name: string; badges: ReactNode; sub: string }) {
  return (
    <>
      <span className={styles.rowTop}>
        <span className={styles.rowName}>{name}</span>
        <span className={styles.rowBadges}>{badges}</span>
      </span>
      <span className={styles.rowSub}>{sub}</span>
    </>
  );
}
