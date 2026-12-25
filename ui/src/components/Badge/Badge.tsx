import { clsx } from "clsx";
import { Check, Circle, CircleDot, TriangleAlert, X } from "lucide-react";
import type { ReactNode } from "react";
import styles from "./Badge.module.css";

export type Tone = "neutral" | "progress" | "success" | "warning" | "danger";

/** The one icon per tone used everywhere a tone is shown: badges, the order timeline,
 * and anywhere else a status needs a glyph, not colour alone. */
export const TONE_ICON: Record<Tone, typeof Circle> = {
  neutral: Circle,
  progress: CircleDot,
  success: Check,
  warning: TriangleAlert,
  danger: X,
};

/** A status badge. Every badge has a word and an icon, never colour alone. */
export function Badge({ tone, size, children }: { tone: Tone; size?: "large"; children: ReactNode }) {
  const Icon = TONE_ICON[tone];
  return (
    <span className={clsx(styles.badge, styles[tone], size === "large" && styles.large)}>
      <Icon aria-hidden="true" size={12} />
      {children}
    </span>
  );
}
