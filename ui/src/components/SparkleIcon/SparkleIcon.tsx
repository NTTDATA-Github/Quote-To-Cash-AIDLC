import { clsx } from "clsx";
import { Sparkles } from "lucide-react";
import styles from "./SparkleIcon.module.css";

/** Marks every AI-assisted entry point with the same icon, in the assistant accent color
 * (PL-04) — the ERP type Overview change box, the connection-level "Propose change" box,
 * and Field Mapping's "Ask about this mapping" panel. Uses the app's icon set (PL-07)
 * rather than a bespoke glyph, so it reads as one more member of that set, not an outlier. */
export function SparkleIcon({ className }: { className?: string }) {
  return <Sparkles className={clsx(styles.icon, className)} size={14} aria-hidden="true" />;
}
