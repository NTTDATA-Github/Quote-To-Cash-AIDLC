import { useState } from "react";

export function Issues({ issues, title }: { issues: string[]; title?: string }) {
  if (issues.length === 0) return null;
  return (
    <div className="callout callout--danger" role="alert">
      <strong>{title ?? "Fix these before saving"}</strong>
      <ul>
        {issues.map((issue) => (
          <li key={issue}>{issue}</li>
        ))}
      </ul>
    </div>
  );
}

export function Notice({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <div className="callout callout--success" role="status">
      {text}
    </div>
  );
}

const ROLE: Record<string, string> = {
  Standard: "neutral",
  Overridden: "warning",
  Removed: "danger",
  CONFIRMED: "success",
  CLOSED: "neutral",
  CANCELLED: "danger",
  NO_CHANGE: "neutral",
  instance: "warning",
  standard: "neutral",
};

const WORD: Record<string, string> = {
  CONFIRMED: "Confirmed",
  CLOSED: "Closed",
  CANCELLED: "Cancelled",
  NO_CHANGE: "No change",
  instance: "This instance",
  standard: "Standard",
};

export function Badge({ value }: { value: string }) {
  const role = ROLE[value] ?? "progress";
  return <span className={`badge badge--${role}`}>{WORD[value] ?? value}</span>;
}

/** A JSON text area that reports parse errors as you type. It starts from `initial`; give it
 * a new React `key` to load a different object. */
export function JsonEditor({
  label,
  initial,
  onChange,
  rows = 18,
}: {
  label: string;
  initial: unknown;
  onChange: (parsed: unknown) => void;
  rows?: number;
}) {
  const [text, setText] = useState(() => JSON.stringify(initial, null, 2));
  const [error, setError] = useState<string | null>(null);

  return (
    <label className="field">
      <span className="field__label">{label}</span>
      <textarea
        className="code"
        rows={rows}
        spellCheck={false}
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          try {
            onChange(JSON.parse(event.target.value));
            setError(null);
          } catch (e) {
            setError(`Not valid JSON yet: ${(e as Error).message}`);
          }
        }}
      />
      {error && <span className="field__error">{error}</span>}
    </label>
  );
}

export function Pre({ value }: { value: unknown }) {
  return <pre className="code">{JSON.stringify(value, null, 2)}</pre>;
}
