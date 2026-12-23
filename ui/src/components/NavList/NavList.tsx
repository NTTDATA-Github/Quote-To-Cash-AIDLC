import { createLink } from "@tanstack/react-router";
import { clsx } from "clsx";
import { forwardRef, type AnchorHTMLAttributes, type ReactNode } from "react";
import styles from "./NavList.module.css";

/** A list of rows where each row links to a detail view, like the left side of a list and detail screen. */
export function NavList({ label, children }: { label: string; children: ReactNode }) {
  return (
    <nav aria-label={label}>
      <ul className={styles.list}>{children}</ul>
    </nav>
  );
}

const RowAnchor = forwardRef<HTMLAnchorElement, AnchorHTMLAttributes<HTMLAnchorElement>>(function RowAnchor(
  { className, children, ...rest },
  ref,
) {
  return (
    <li>
      <a ref={ref} className={clsx(styles.row, className)} {...rest}>
        {children}
      </a>
    </li>
  );
});

/** One row of a NavList. The router marks the current one with data-status="active" and aria-current. */
export const NavListLink = createLink(RowAnchor);

/** A heading row that groups the rows below it, for example by ERP type. */
export function NavListGroup({ children }: { children: ReactNode }) {
  return <li className={styles.group}>{children}</li>;
}
