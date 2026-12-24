import { clsx } from "clsx";
import styles from "./Segmented.module.css";

export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
}

interface SegmentedProps<T extends string> {
  label: string;
  options: readonly SegmentedOption<T>[];
  value: T;
  onChange: (value: T) => void;
  size?: "small";
  disabled?: boolean;
  className?: string;
}

/** A small set of mutually exclusive choices shown as joined toggle buttons. */
export function Segmented<T extends string>({
  label,
  options,
  value,
  onChange,
  size,
  disabled,
  className,
}: SegmentedProps<T>) {
  return (
    <div
      role="group"
      aria-label={label}
      className={clsx(styles.group, size === "small" && styles.small, className)}
    >
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          className={styles.option}
          aria-pressed={o.value === value}
          disabled={disabled}
          onClick={() => {
            onChange(o.value);
          }}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
