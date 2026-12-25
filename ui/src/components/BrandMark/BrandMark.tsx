import styles from "./BrandMark.module.css";

/** The product's logo mark and name - the same lockup everywhere it appears, from the
 * authenticated shell's nav to pre-shell screens like `/login`. */
export function BrandMark() {
  return (
    <span className={styles.lockup}>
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
      <span className={styles.text}>
        <span className={styles.name}>Order-to-Cash</span>
        <span className={styles.sub}>Admin console</span>
      </span>
    </span>
  );
}
