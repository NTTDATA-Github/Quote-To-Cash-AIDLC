import styles from "./CodeBlock.module.css";

/** A block of preformatted technical text, such as JSON or a request. Scrolls sideways if needed. */
export function CodeBlock({ children, label }: { children: string; label?: string }) {
  return (
    <pre className={styles.block} aria-label={label}>
      <code>{children}</code>
    </pre>
  );
}
