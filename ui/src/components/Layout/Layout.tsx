import { clsx } from "clsx";
import type { ElementType, ReactNode } from "react";
import styles from "./Layout.module.css";

export type Gap = "xs" | "sm" | "md" | "lg";

const GAP: Record<Gap, string | undefined> = {
  xs: styles.gapXs,
  sm: styles.gapSm,
  md: styles.gapMd,
  lg: styles.gapLg,
};

interface BoxProps {
  as?: ElementType;
  gap?: Gap;
  className?: string;
  children: ReactNode;
}

/** The page body under the top bar. */
export function Page({ children }: { children: ReactNode }) {
  return <main className={styles.page}>{children}</main>;
}

/** Children in a column. */
export function Stack({ as: Tag = "div", gap = "md", className, children }: BoxProps) {
  return <Tag className={clsx(styles.stack, GAP[gap], className)}>{children}</Tag>;
}

/** Children in a wrapping row. */
export function Cluster({
  as: Tag = "div",
  gap = "sm",
  justify,
  align,
  className,
  children,
}: BoxProps & { justify?: "between"; align?: "start" }) {
  return (
    <Tag
      className={clsx(
        styles.cluster,
        GAP[gap],
        justify === "between" && styles.between,
        align === "start" && styles.alignStart,
        className,
      )}
    >
      {children}
    </Tag>
  );
}

/** A wide main column and a narrower side column that wraps below on small screens. */
export function Split({ main, side, wideSide }: { main: ReactNode; side: ReactNode; wideSide?: boolean }) {
  return (
    <div className={styles.split}>
      <div className={styles.main}>{main}</div>
      <div className={clsx(styles.side, wideSide && styles.sideWide)}>{side}</div>
    </div>
  );
}

/** Children separated by hairlines. */
export function Divided({ children }: { children: ReactNode }) {
  return <div className={styles.divided}>{children}</div>;
}
