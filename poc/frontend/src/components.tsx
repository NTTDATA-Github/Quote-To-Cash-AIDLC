import { useState, type ReactNode } from "react";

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
  standard: "ERP type",
  Standard: "ERP type",
  Overridden: "This instance",
  Removed: "Removed for this instance",
};

export function Badge({ value }: { value: string }) {
  const role = ROLE[value] ?? "progress";
  return <span className={`badge badge--${role}`}>{WORD[value] ?? value}</span>;
}

/** A JSON text area that reports parse errors as you type. It starts from `initial`; give it
 * a new React `key` to load a different object. */
/** One line of help under a field. */
export function Hint({ children }: { children: ReactNode }) {
  return <span className="field__hint">{children}</span>;
}

export function JsonEditor({
  label,
  hint,
  initial,
  onChange,
  rows = 18,
}: {
  label: string;
  hint?: ReactNode;
  initial: unknown;
  onChange: (parsed: unknown) => void;
  rows?: number;
}) {
  const [text, setText] = useState(() => JSON.stringify(initial, null, 2));
  const [error, setError] = useState<string | null>(null);

  return (
    <label className="field">
      <span className="field__label">{label}</span>
      {hint && <Hint>{hint}</Hint>}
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

/** Page title with the page's actions next to it, always visible. */
export function PageHeader({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div>
        <h2 className="page-header__title">{title}</h2>
        <p className="muted page-header__text">{description}</p>
      </div>
      <div className="actions">{children}</div>
    </div>
  );
}

/** A button that stays visible when it cannot be used, and says why underneath. */
export function ActionButton({
  label,
  onClick,
  variant = "secondary",
  disabledReason,
}: {
  label: string;
  onClick: () => void;
  variant?: "primary" | "secondary" | "danger";
  disabledReason?: string | null;
}) {
  const className = variant === "secondary" ? "btn" : `btn btn--${variant}`;
  return (
    <span className="action">
      <button className={className} onClick={onClick} disabled={Boolean(disabledReason)}>
        {label}
      </button>
      {disabledReason && <span className="action__reason">{disabledReason}</span>}
    </span>
  );
}

type Table = Record<string, string>;

/** Edits lookup lists as tables: our code on the left, the ERP's code on the right. */
export function LookupEditor({
  value,
  required,
  onChange,
}: {
  value: Record<string, Table>;
  required: string[];
  onChange: (next: Record<string, Table>) => void;
}) {
  const names = Array.from(new Set([...required, ...Object.keys(value)]));
  const [newList, setNewList] = useState("");

  const setRows = (name: string, rows: [string, string][]) =>
    onChange({ ...value, [name]: Object.fromEntries(rows) });

  if (names.length === 0) {
    return <p className="muted">This ERP type does not use lookup lists.</p>;
  }

  return (
    <div className="stack stack--tight">
      {names.map((name) => {
        const rows = Object.entries(value[name] ?? {});
        const isRequired = required.includes(name);
        return (
          <div key={name}>
            <h4 className="panel__subtitle">
              List <span className="mono">{name}</span>
              {isRequired && <span className="muted"> (the ERP type needs this list)</span>}
            </h4>
            <table className="table">
              <thead>
                <tr>
                  <th>Our product code (in orders)</th>
                  <th>The same product in this ERP</th>
                  <th className="col-action">
                    <span className="sr-only">Remove</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.length === 0 && (
                  <tr>
                    <td colSpan={3} className="muted">
                      No products yet. Click Add product. An order with a product that is not
                      listed is stopped.
                    </td>
                  </tr>
                )}
                {rows.map(([ours, theirs], index) => (
                  <tr key={index}>
                    <td>
                      <input
                        className="mono"
                        aria-label={`${name} row ${index + 1}, our code`}
                        value={ours}
                        onChange={(e) => {
                          const next = [...rows];
                          next[index] = [e.target.value, theirs];
                          setRows(name, next);
                        }}
                      />
                    </td>
                    <td>
                      <input
                        className="mono"
                        aria-label={`${name} row ${index + 1}, ERP code`}
                        value={theirs}
                        onChange={(e) => {
                          const next = [...rows];
                          next[index] = [ours, e.target.value];
                          setRows(name, next);
                        }}
                      />
                    </td>
                    <td className="col-action">
                      <button
                        className="btn btn--small"
                        onClick={() => setRows(name, rows.filter((_, i) => i !== index))}
                      >
                        Remove
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="actions">
              <button className="btn btn--small" onClick={() => setRows(name, [...rows, ["", ""]])}>
                Add product
              </button>
            </div>
          </div>
        );
      })}
      <Hint>Most instances need only the lists above. Add another only if you changed the ERP type to use it.</Hint>
      <div className="inline-form">
        <input
          className="mono"
          aria-label="New lookup list name"
          placeholder="name of another list"
          value={newList}
          onChange={(e) => setNewList(e.target.value.trim())}
        />
        <button
          className="btn btn--small"
          disabled={!newList || names.includes(newList)}
          onClick={() => {
            onChange({ ...value, [newList]: {} });
            setNewList("");
          }}
        >
          Add lookup list
        </button>
      </div>
    </div>
  );
}
