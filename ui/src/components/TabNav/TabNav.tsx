import { createLink } from "@tanstack/react-router";
import { clsx } from "clsx";
import { forwardRef, type AnchorHTMLAttributes, type ReactNode } from "react";
import styles from "./TabNav.module.css";

/** A row of section links. The router marks the current one with data-status="active". */
export function TabNav({ label, bare, children }: { label: string; bare?: boolean; children: ReactNode }) {
  return (
    <nav aria-label={label} className={clsx(styles.nav, bare && styles.bare)}>
      {children}
    </nav>
  );
}

const TabAnchor = forwardRef<HTMLAnchorElement, AnchorHTMLAttributes<HTMLAnchorElement>>(function TabAnchor(
  { className, children, ...rest },
  ref,
) {
  return (
    <a ref={ref} className={clsx(styles.tab, className)} {...rest}>
      {children}
    </a>
  );
});

export const TabLink = createLink(TabAnchor);
