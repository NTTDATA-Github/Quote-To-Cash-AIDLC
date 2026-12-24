import styles from "./IntegrationNote.module.css";

/** Signals that a tab holds technical, integration-only detail, not everyday reading. */
export function IntegrationNote() {
  return (
    <p className={styles.note}>
      <strong>For technical/integration setup.</strong> This tab shows raw ERP codes and request details for
      whoever configures the integration, not for everyday use.
    </p>
  );
}
