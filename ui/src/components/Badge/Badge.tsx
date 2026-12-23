import { clsx } from "clsx";
import type { ReactNode } from "react";
import styles from "./Badge.module.css";

export type Tone = "neutral" | "progress" | "success" | "warning" | "danger";

const GLYPH: Record<Tone, string> = {
  neutral: "○",
  progress: "◐",
  success: "✓",
  warning: "▲",
  danger: "✕",
};

/** A status badge. Every badge has a word and a glyph, never colour alone. */
export function Badge({ tone, size, children }: { tone: Tone; size?: "large"; children: ReactNode }) {
  return (
    <span className={clsx(styles.badge, styles[tone], size === "large" && styles.large)}>
      <span aria-hidden="true">{GLYPH[tone]}</span>
      {children}
    </span>
  );
}
