import { clsx } from "clsx";
import type { ElementType, ReactNode } from "react";
import styles from "./Text.module.css";

interface TextProps {
  as?: ElementType;
  children: ReactNode;
}

/** Small secondary text. */
export function Caption({ as: Tag = "span", children }: TextProps) {
  return <Tag className={styles.caption}>{children}</Tag>;
}

/** Normal-size text in the muted colour. */
export function Muted({ as: Tag = "span", children }: TextProps) {
  return <Tag className={styles.muted}>{children}</Tag>;
}

/** Small uppercase label above a value. */
export function Label({ as: Tag = "span", children }: TextProps) {
  return <Tag className={styles.label}>{children}</Tag>;
}

/** Text that the user should read as an error. */
export function ErrorText({ as: Tag = "span", children }: TextProps) {
  return <Tag className={styles.error}>{children}</Tag>;
}

export type CodeTone = "plain" | "field" | "value" | "bare";

/**
 * Monospace text for technical names and values.
 * "field" marks an ERP or order field, "value" a literal value, "plain" a neutral chip.
 */
export function Code({ tone = "bare", children }: { tone?: CodeTone; children: ReactNode }) {
  return <code className={clsx(styles.code, tone !== "bare" && styles[tone])}>{children}</code>;
}
