/* Live request preview: rebuilds the request as the operator types and shows, for every part
 * of the URL and body, where its value comes from. The field being edited is highlighted. */
import { useEffect, useState, type ReactNode } from "react";
import { describeError, type LivePreview } from "./api";

export const OPERATION_LABELS: Record<string, string> = {
  submit: "Create sales order",
  fetch_status: "Read status",
  find_existing: "Duplicate check",
};

/** Plain-language name of a source, used in tooltips and the legend. */
export function describeSource(source: string): string {
  if (source === "base_url") return "Instance base URL";
  if (source === "path") return "ERP type: operation path or parameter";
  if (source === "const") return "ERP type: fixed value";
  if (source === "auth") return "Authentication method";
  if (source === "today") return "Current date";
  if (source === "erp_order_id") return "ERP order ID returned by Create sales order";
  if (source.startsWith("settings.")) return `Instance setting: ${source.slice(9)}`;
  if (source.startsWith("order.")) return `Order field: ${source.slice(6)}`;
  if (source.startsWith("lookup:")) return `Product mapping list: ${source.slice(7)}`;
  return source;
}

function kind(source: string): string {
  if (source === "base_url" || source.startsWith("settings.") || source === "auth") return "instance";
  if (source.startsWith("order.") || source === "today" || source === "erp_order_id") return "order";
  return "type";
}

/** Fetches a preview whenever `input` changes, after a short pause in typing. */
export function useLivePreview(
  fetcher: (() => Promise<LivePreview>) | null,
  input: unknown,
): { preview: LivePreview | null; error: string | null; loading: boolean } {
  const [preview, setPreview] = useState<LivePreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const key = JSON.stringify(input);
  useEffect(() => {
    if (!fetcher) return;
    let cancelled = false;
    setLoading(true);
    const timer = setTimeout(() => {
      fetcher()
        .then((p) => {
          if (!cancelled) {
            setPreview(p);
            setError(null);
          }
        })
        .catch((e) => !cancelled && setError(describeError(e).join(" ")))
        .finally(() => !cancelled && setLoading(false));
    }, 250);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // `key` captures every change to the input.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, Boolean(fetcher)]);
  return { preview, error, loading };
}

const isMarker = (v: unknown) => typeof v === "string" && v.includes("‹");

/** JSON pretty-printer that highlights the fields in `highlight` (paths like a.b[].c). */
function JsonView({ value, highlight, sources }: { value: unknown; highlight: Set<string>; sources: Map<string, string> }) {
  const lines: ReactNode[] = [];
  let n = 0;
  const pad = (depth: number) => "  ".repeat(depth);

  const scalar = (v: unknown) => (
    <span className={isMarker(v) ? "json-missing" : typeof v === "string" ? "json-string" : "json-number"}>
      {JSON.stringify(v)}
    </span>
  );

  const walk = (v: unknown, path: string, depth: number, label: string | null, comma: boolean) => {
    const keyPart = label !== null ? <span className="json-key">{JSON.stringify(label)}: </span> : null;
    const tail = comma ? "," : "";
    const lit = highlight.has(path);
    const src = sources.get(path);
    if (Array.isArray(v)) {
      lines.push(
        <div key={n++} className="json-line">
          {pad(depth)}
          {keyPart}[
        </div>,
      );
      v.forEach((item, i) => walk(item, `${path}[]`, depth + 1, null, i < v.length - 1));
      lines.push(<div key={n++} className="json-line">{pad(depth)}]{tail}</div>);
    } else if (v && typeof v === "object") {
      lines.push(
        <div key={n++} className="json-line">
          {pad(depth)}
          {keyPart}
          {"{"}
        </div>,
      );
      const entries = Object.entries(v as Record<string, unknown>);
      entries.forEach(([k, child], i) => walk(child, path ? `${path}.${k}` : k, depth + 1, k, i < entries.length - 1));
      lines.push(<div key={n++} className="json-line">{pad(depth)}{"}"}{tail}</div>);
    } else {
      lines.push(
        <div
          key={n++}
          className={`json-line ${lit ? "is-lit" : ""} ${src ? `src-${kind(src)}` : ""}`}
          title={src ? describeSource(src) : undefined}
        >
          {pad(depth)}
          {keyPart}
          {scalar(v)}
          {tail}
        </div>,
      );
    }
  };
  walk(value, "", 0, null, false);
  return <pre className="code json">{lines}</pre>;
}

export function RequestPreview({
  preview,
  highlight,
  error,
  loading,
  compact = false,
  title = "Request preview",
  operations,
  operation,
  onOperation,
}: {
  preview: LivePreview | null;
  highlight: string | null;
  error?: string | null;
  loading?: boolean;
  compact?: boolean;
  title?: string;
  operations?: string[];
  operation?: string;
  onOperation?: (op: string) => void;
}) {
  const lit = (source: string, lookup?: string | null) =>
    highlight !== null && (source === highlight || (highlight.startsWith("lookup:") && lookup === highlight.slice(7)));

  const bodyHighlight = new Set<string>();
  const bodySources = new Map<string, string>();
  for (const f of preview?.body_fields ?? []) {
    bodySources.set(f.target, f.lookup ? `lookup:${f.lookup}` : f.source);
    if (lit(f.source, f.lookup)) bodyHighlight.add(f.target);
  }

  return (
    <div className={`preview ${compact ? "preview--compact" : ""}`}>
      <div className="preview__head">
        <strong>{title}</strong>
        {loading && <span className="muted small">Updating…</span>}
      </div>
      {operations && onOperation && (
        <div className="preview__ops" role="tablist" aria-label="Operation">
          {operations.map((op) => (
            <button
              key={op}
              role="tab"
              aria-selected={op === operation}
              className={`btn btn--small ${op === operation ? "is-active" : ""}`}
              onClick={() => onOperation(op)}
            >
              {OPERATION_LABELS[op] ?? op}
            </button>
          ))}
        </div>
      )}
      {error && <p className="field__error">{error}</p>}
      {preview && !preview.available && (
        <p className="muted">{preview.issues.length ? preview.issues.join(" ") : "This operation is not configured."}</p>
      )}
      {preview?.available && (
        <>
          {!compact && (preview.steps_before?.length ?? 0) > 0 && (
            <ul className="preview__steps">
              {preview.steps_before!.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ul>
          )}
          <div className="preview__url mono">
            <span className="method">{preview.method}</span>{" "}
            {preview.url_parts!.map((p, i) => (
              <span
                key={i}
                className={`url-part src-${kind(p.source)} ${p.missing ? "is-missing" : ""} ${lit(p.source) ? "is-lit" : ""}`}
                title={describeSource(p.source)}
              >
                {p.text}
              </span>
            ))}
          </div>
          {!compact && (
            <table className="table table--compact">
              <tbody>
                {preview.headers!.map((h) => (
                  <tr key={h.name} className={lit(h.source) ? "is-lit-row" : ""}>
                    <th className="mono">{h.name}</th>
                    <td className="mono">{h.value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {preview.body !== null && preview.body !== undefined && (
            <JsonView value={preview.body} highlight={bodyHighlight} sources={bodySources} />
          )}
          {!compact && preview.reads && Object.keys(preview.reads).length > 0 && (
            <p className="field__hint">
              Reads from the response:{" "}
              {Object.entries(preview.reads).map(([k, v], i) => (
                <span key={k}>
                  {i > 0 && ", "}
                  <span className="mono">{k}</span> ← <span className="mono">{typeof v === "string" ? v : JSON.stringify(v)}</span>
                </span>
              ))}
            </p>
          )}
          {preview.issues.length > 0 && (
            <div className="preview__issues">
              <strong>Incomplete</strong>
              <ul>
                {preview.issues.map((i) => (
                  <li key={i}>{i}</li>
                ))}
              </ul>
            </div>
          )}
          <div className="legend">
            <span className="legend__item src-instance">Instance</span>
            <span className="legend__item src-type">ERP type</span>
            <span className="legend__item src-order">Order</span>
            <span className="legend__item is-lit">Field you are editing</span>
            <span className="muted small">Hover any part to see its source.</span>
          </div>
        </>
      )}
    </div>
  );
}
