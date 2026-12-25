import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { Dialog, NavList, NavListLink, TabLink, TabNav } from "@/components";
import { queries } from "@/data/queries";
import { ProfileMenu } from "./ProfileMenu";
import { SearchBox } from "./SearchBox";
import styles from "./TopBar.module.css";

const SETUP_TABS = [
  { to: "/setup/erp-types", label: "ERP types" },
  { to: "/setup/connections", label: "ERP connections" },
  { to: "/setup/subsidiaries", label: "Subsidiaries" },
  { to: "/setup/resellers", label: "Resellers" },
] as const;

function countLabel(n: number): string {
  return n > 99 ? "99+" : String(n);
}

export function TopBar({ inSetup }: { inSetup: boolean }) {
  const counts = useQuery(queries.consoleCounts());
  const open = counts.data?.openConflicts ?? 0;
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <header className={styles.bar}>
      <div className={styles.row}>
        <Link to="/conflicts" className={styles.brand}>
          <span className={styles.logo} aria-hidden="true">
            <svg
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M8 7h11l-3-3M16 17H5l3 3" />
            </svg>
          </span>
          <span className={styles.brandText}>
            <span className={styles.brandName}>Order-to-Cash</span>
            <span className={styles.brandSub}>Admin console</span>
          </span>
        </Link>

        <nav aria-label="Main" className={styles.mainNav}>
          <Link to="/conflicts" className={styles.mainLink}>
            Conflicts
            {open > 0 && (
              <span className={styles.count} aria-label={`${open} open`}>
                {countLabel(open)}
              </span>
            )}
          </Link>
          <Link to="/orders" className={styles.mainLink}>
            Orders
          </Link>
          <Link to="/setup" className={styles.mainLink}>
            Setup
          </Link>
        </nav>

        <div className={styles.end}>
          <button
            type="button"
            className={styles.menuButton}
            aria-label="Open navigation menu"
            aria-expanded={menuOpen}
            onClick={() => {
              setMenuOpen(true);
            }}
          >
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              aria-hidden="true"
            >
              <path d="M4 7h16M4 12h16M4 17h16" />
            </svg>
          </button>
          <SearchBox />
          <ProfileMenu />
        </div>
      </div>

      {inSetup && (
        <div className={styles.setupNav}>
          <TabNav label="Setup" bare>
            {SETUP_TABS.map((t) => (
              <TabLink key={t.to} to={t.to}>
                {t.label}
              </TabLink>
            ))}
          </TabNav>
        </div>
      )}

      {menuOpen && (
        <Dialog
          title="Menu"
          onClose={() => {
            setMenuOpen(false);
          }}
        >
          <NavList label="Main">
            <NavListLink
              to="/conflicts"
              onClick={() => {
                setMenuOpen(false);
              }}
            >
              Conflicts
              {open > 0 && (
                <span className={styles.count} aria-label={`${open} open`}>
                  {countLabel(open)}
                </span>
              )}
            </NavListLink>
            <NavListLink
              to="/orders"
              onClick={() => {
                setMenuOpen(false);
              }}
            >
              Orders
            </NavListLink>
            <NavListLink
              to="/setup"
              onClick={() => {
                setMenuOpen(false);
              }}
            >
              Setup
            </NavListLink>
            {SETUP_TABS.map((t) => (
              <NavListLink
                key={t.to}
                to={t.to}
                className={styles.drawerSubLink}
                onClick={() => {
                  setMenuOpen(false);
                }}
              >
                {t.label}
              </NavListLink>
            ))}
          </NavList>
        </Dialog>
      )}
    </header>
  );
}
