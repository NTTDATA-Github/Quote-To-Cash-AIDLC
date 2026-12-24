import { useEffect, useId, useRef, type ReactNode } from "react";
import styles from "./Dialog.module.css";

interface DialogProps {
  title: string;
  description?: ReactNode;
  onClose: () => void;
  /** Called before Escape closes the dialog; return false to keep it open. */
  confirmClose?: () => boolean;
  children: ReactNode;
}

/**
 * A modal dialog on the native <dialog> element: focus is trapped, Escape closes it and
 * the page behind is inert. Render it only while it should be open.
 */
export function Dialog({ title, description, onClose, confirmClose, children }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const triggerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    triggerRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const dialog = ref.current;
    if (!dialog) return;
    // jsdom has no showModal; the dialog is still rendered open there.
    if (typeof dialog.showModal === "function" && !dialog.open) dialog.showModal();
    return () => {
      if (typeof dialog.close === "function") dialog.close();
      triggerRef.current?.focus();
    };
  }, []);

  return (
    <dialog
      ref={ref}
      open
      className={styles.dialog}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        if (confirmClose && !confirmClose()) return;
        onClose();
      }}
    >
      <div className={styles.head}>
        <div>
          <h2 id={titleId}>{title}</h2>
          {description && <p className={styles.description}>{description}</p>}
        </div>
        <button type="button" className={styles.close} aria-label="Close" onClick={onClose}>
          ×
        </button>
      </div>
      {children}
    </dialog>
  );
}
