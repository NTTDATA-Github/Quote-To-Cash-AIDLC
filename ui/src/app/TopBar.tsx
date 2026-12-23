import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { TabLink, TabNav } from "@/components";
import { queries } from "@/data/queries";
import { ProfileMenu } from "./ProfileMenu";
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

function SparkleIcon() {
  return (
    <svg
      className={styles.aiIcon}
      width="15"
      height="15"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12 3l1.8 4.6L18 9l-4.2 1.4L12 15l-1.8-4.6L6 9l4.2-1.4z" />
    </svg>
  );
}

export function TopBar({ inSetup }: { inSetup: boolean }) {
  const counts = useQuery(queries.consoleCounts());
  const open = counts.data?.openConflicts ?? 0;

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
          <Link to="/assistant" className={styles.mainLink}>
            <SparkleIcon />
            Assistant
          </Link>
          <Link to="/setup" className={styles.mainLink}>
            Setup
          </Link>
        </nav>

        <div className={styles.end}>
          <label className={styles.search}>
            <svg
              width="15"
              height="15"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              aria-hidden="true"
            >
              <circle cx="11" cy="11" r="7" />
              <path d="M20 20l-3.5-3.5" />
            </svg>
            <input className={styles.searchInput} aria-label="Search or ask" placeholder="Search or ask" />
            <kbd className={styles.kbd}>Ctrl K</kbd>
          </label>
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
    </header>
  );
}
