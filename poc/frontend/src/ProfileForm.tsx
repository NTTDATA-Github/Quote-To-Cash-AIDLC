/* Editable form for one ERP type. The JSON view covers the few rules the form does not show. */
import { useEffect, useState } from "react";
import type { LivePreview } from "./api";
import { Hint, JsonEditor } from "./components";
import { RequestPreview } from "./RequestPreview";

// Loosely typed on purpose: the profile may be half-edited. The backend validates it.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type P = Record<string, any>;

const API_STYLES: [string, string, string][] = [
  ["REST_JSON", "REST (JSON)", "Standard HTTP requests with JSON request and response bodies."],
  [
    "SAP_ODATA_V2",
    "SAP OData V2",
    "For SAP S/4HANA. Adds the CSRF token handshake, unwraps the \"d\" response envelope and converts SAP date values.",
  ],
];

const LOGINS: [string, string, string][] = [
  ["NONE", "None", "No authentication. Test systems only."],
  ["BASIC", "Basic (user name and password)", "Per instance: user name. Password held in the secret store."],
  ["BEARER_TOKEN", "Bearer token", "Static token held in the secret store."],
  ["OAUTH2_CLIENT_CREDENTIALS", "OAuth 2.0 client credentials", "Per instance: token URL and client ID. Client secret held in the secret store."],
  ["OAUTH1_HMAC_SHA256", "OAuth 1.0a request signing", "Token-based authentication as used by NetSuite. Each request is signed."],
];

const OPERATIONS: {
  key: string;
  label: string;
  help: string;
  required: boolean;
  needs: string[];
  path: string;
  query: [string, string];
  field: [string, string];
}[] = [
  {
    key: "find_existing",
    label: "Duplicate check",
    help: "Runs before Create sales order. If the order already exists in the ERP, it is not created again.",
    required: false,
    needs: ["erp_order_id"],
    path: "e.g. /api/sales-orders",
    query: ["e.g. externalRef", "e.g. {order_id}"],
    field: ["e.g. erp_order_id", "e.g. data[0].id"],
  },
  {
    key: "submit",
    label: "Create sales order",
    help: "Sends the order to the ERP and reads back the ERP order ID.",
    required: true,
    needs: ["erp_order_id"],
    path: "e.g. /api/sales-orders",
    query: ["e.g. company", "e.g. {settings.company_id}"],
    field: ["e.g. erp_order_id", "e.g. d.SalesOrder"],
  },
  {
    key: "fetch_status",
    label: "Read status",
    help: "Reads the order's current status. The values it returns are evaluated by the status mapping.",
    required: true,
    needs: [],
    path: "e.g. /api/sales-orders/{erp_order_id}",
    query: ["e.g. $select", "e.g. SalesOrder,OverallSDProcessStatus"],
    field: ["e.g. status", "e.g. status.refName"],
  },
];

const STATUSES: [string, string][] = [
  ["CONFIRMED", "Confirmed"],
  ["CLOSED", "Closed"],
  ["CANCELLED", "Cancelled"],
  ["NO_CHANGE", "No change"],
];

const obj = (v: unknown): P => (v && typeof v === "object" && !Array.isArray(v) ? (v as P) : {});
const arr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);

/** Comma-separated values in one input. Keeps the raw text while typing. */
function ListInput({
  value,
  onChange,
  numbers = false,
  label,
  placeholder,
}: {
  value: unknown[];
  onChange: (next: (string | number)[]) => void;
  numbers?: boolean;
  label: string;
  placeholder?: string;
}) {
  const joined = value.map(String).join(", ");
  const [text, setText] = useState(joined);
  const parse = (t: string) =>
    t
      .split(",")
      .map((s) => s.trim())
      .filter((s) => s !== "")
      .map((s) => (numbers && /^\d+$/.test(s) ? Number(s) : s));
  useEffect(() => {
    if (parse(text).map(String).join(", ") !== joined) setText(joined);
    // Only react to changes coming from outside this input.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [joined]);
  return (
    <input
      className="mono"
      aria-label={label}
      placeholder={placeholder}
      value={text}
      onChange={(e) => {
        setText(e.target.value);
        onChange(parse(e.target.value));
      }}
    />
  );
}

/** Editable name/value rows. */
function PairsEditor({
  value,
  onChange,
  keyLabel,
  valueLabel,
  addLabel,
  lockedKeys = [],
  emptyText,
  keyPlaceholder,
  valuePlaceholder,
}: {
  value: P;
  onChange: (next: P) => void;
  keyLabel: string;
  valueLabel: string;
  addLabel: string;
  lockedKeys?: string[];
  emptyText: string;
  keyPlaceholder?: string;
  valuePlaceholder?: string;
}) {
  const rows = Object.entries(value);
  const put = (next: [string, unknown][]) => onChange(Object.fromEntries(next));
  return (
    <>
      <table className="table">
        <thead>
          <tr>
            <th>{keyLabel}</th>
            <th>{valueLabel}</th>
            <th className="col-action">
              <span className="sr-only">Remove</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && (
            <tr>
              <td colSpan={3} className="muted">
                {emptyText}
              </td>
            </tr>
          )}
          {rows.map(([k, v], i) => {
            const locked = lockedKeys.includes(k);
            const advanced = typeof v !== "string";
            return (
              <tr key={i}>
                <td>
                  <input
                    className="mono"
                    aria-label={`${keyLabel} ${i + 1}`}
                    placeholder={keyPlaceholder}
                    value={k}
                    readOnly={locked}
                    title={locked ? "Required by this operation" : undefined}
                    onChange={(e) => {
                      const next = [...rows];
                      next[i] = [e.target.value, v];
                      put(next);
                    }}
                  />
                </td>
                <td>
                  {advanced ? (
                    <span className="muted">
                      <span className="mono">{JSON.stringify(v)}</span> (edit in JSON view)
                    </span>
                  ) : (
                    <input
                      className="mono"
                      aria-label={`${valueLabel} ${i + 1}`}
                      placeholder={valuePlaceholder}
                      value={String(v)}
                      onChange={(e) => {
                        const next = [...rows];
                        next[i] = [k, e.target.value];
                        put(next);
                      }}
                    />
                  )}
                </td>
                <td className="col-action">
                  {locked ? (
                    <span className="muted small">Required</span>
                  ) : (
                    <button className="btn btn--small" onClick={() => put(rows.filter((_, j) => j !== i))}>
                      Remove
                    </button>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="actions">
        <button className="btn btn--small" onClick={() => put([...rows, ["", ""]])}>
          {addLabel}
        </button>
      </div>
    </>
  );
}

export function ProfileForm({
  profile,
  onChange,
  revision,
  previews = {},
}: {
  profile: P;
  onChange: (next: P) => void;
  /** Live example request per operation, built against an example instance. */
  previews?: Record<string, LivePreview | null>;
  /** Changes when a different profile is loaded, so the request-body editors reload. */
  revision: number;
}) {
  const [highlight, setHighlight] = useState<string | null>(null);
  const usage = previews.submit?.settings_usage ?? {};
  const edit = (fn: (p: P) => void) => {
    const next = structuredClone(profile);
    fn(next);
    onChange(next);
  };

  const auth = obj(profile.auth);
  const allowed = arr(auth.allowed_methods).map(String);
  const settings = obj(profile.instance_settings);
  const operations = obj(profile.operations);
  const statusInputs = Object.keys(obj(obj(operations.fetch_status).extract));
  const rules = arr(profile.status_rules).map(obj);
  const errors = obj(profile.errors);

  return (
    <div className="stack">
      {/* 1. General */}
      <div className="panel">
        <h3 className="panel__title">1. General</h3>
        <div className="grid">
          <label className="field">
            <span className="field__label">Name</span>
            <input placeholder="e.g. SAP S/4HANA" value={String(profile.name ?? "")} onChange={(e) => edit((p) => (p.name = e.target.value))} />
            <Hint>Display name. Can be changed at any time.</Hint>
          </label>
          <label className="field">
            <span className="field__label">Code</span>
            <input className="mono" value={String(profile.erp_type ?? "")} readOnly />
            <Hint>Permanent identifier referenced by instances. Read-only.</Hint>
          </label>
        </div>
        <span className="field__label">API type</span>
        {API_STYLES.map(([value, label, help]) => (
          <label key={value} className={`choice ${profile.api_style === value ? "is-active" : ""}`}>
            <input
              type="radio"
              name="api_style"
              checked={profile.api_style === value}
              onChange={() =>
                edit((p) => {
                  p.api_style = value;
                  if (value === "SAP_ODATA_V2" && !p.sap_odata) p.sap_odata = { csrf_fetch_path: "" };
                  if (value !== "SAP_ODATA_V2") delete p.sap_odata;
                })
              }
            />
            <span>
              <strong>{label}</strong>
              <span className="field__hint">{help}</span>
            </span>
          </label>
        ))}
        {profile.api_style === "SAP_ODATA_V2" && (
          <label className="field">
            <span className="field__label">CSRF token path</span>
            <input
              className="mono"
              placeholder="e.g. /sap/opu/odata/sap/API_SALES_ORDER_SRV/"
              value={String(obj(profile.sap_odata).csrf_fetch_path ?? "")}
              onChange={(e) => edit((p) => (p.sap_odata = { csrf_fetch_path: e.target.value }))}
            />
            <Hint>Path used to fetch the token before create and update requests. Usually the service root.</Hint>
          </label>
        )}
      </div>

      {/* 2. Authentication */}
      <div className="panel">
        <h3 className="panel__title">2. Authentication</h3>
        <p className="muted">Select the methods this ERP supports. Each instance uses one of them; the default is preselected.</p>
        <table className="table">
          <thead>
            <tr>
              <th className="col-action">Allowed</th>
              <th>Method</th>
              <th className="col-action">Default</th>
            </tr>
          </thead>
          <tbody>
            {LOGINS.map(([value, label, help]) => {
              const on = allowed.includes(value);
              return (
                <tr key={value}>
                  <td className="col-action">
                    <input
                      type="checkbox"
                      aria-label={`Allow ${label}`}
                      checked={on}
                      disabled={on && allowed.length === 1}
                      title={on && allowed.length === 1 ? "At least one method is required" : undefined}
                      onChange={() =>
                        edit((p) => {
                          const next = on ? allowed.filter((m) => m !== value) : [...allowed, value];
                          p.auth = { allowed_methods: next, default: next.includes(String(auth.default)) ? auth.default : next[0] };
                        })
                      }
                    />
                  </td>
                  <td>
                    {label}
                    <Hint>{help}</Hint>
                  </td>
                  <td className="col-action">
                    <input
                      type="radio"
                      name="default_login"
                      aria-label={`Default: ${label}`}
                      checked={auth.default === value}
                      disabled={!on}
                      onChange={() => edit((p) => (p.auth = { allowed_methods: allowed, default: value }))}
                    />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* 3. Instance settings */}
      <div className="panel">
        <h3 className="panel__title">3. Instance settings</h3>
        <p className="muted">
          Values that differ per installation, such as an SAP sales organization. Each instance is
          asked for these. Authentication fields are added automatically.
        </p>
        <table className="table">
          <thead>
            <tr>
              <th>Key</th>
              <th>Label</th>
              <th>Default</th>
              <th className="col-action">Required</th>
              <th>Query parameter</th>
              <th>Used in</th>
              <th className="col-action">
                <span className="sr-only">Remove</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {Object.keys(settings).length === 0 && (
              <tr>
                <td colSpan={7} className="muted">
                  No settings. Instances need only a base URL and credentials.
                </td>
              </tr>
            )}
            {Object.entries(settings).map(([key, raw], i) => {
              const s = obj(raw);
              const rows = Object.entries(settings);
              const putRow = (k: string, v: P) =>
                edit((p) => {
                  p.instance_settings = Object.fromEntries(rows.map(([rk, rv], j) => (j === i ? [k, v] : [rk, rv])));
                });
              const setField = (field: string, value: unknown) => {
                const v = { ...s };
                if (value === "" || value === false || value === undefined) delete v[field];
                else v[field] = value;
                putRow(key, v);
              };
              return (
                <tr key={i} onFocusCapture={() => setHighlight(`settings.${key}`)}>
                  <td>
                    <input className="mono" aria-label={`Key ${i + 1}`} placeholder="e.g. sales_org" value={key} onChange={(e) => putRow(e.target.value, s)} />
                  </td>
                  <td>
                    <input aria-label={`Label ${i + 1}`} placeholder="e.g. Sales organization" value={String(s.label ?? "")} onChange={(e) => setField("label", e.target.value)} />
                  </td>
                  <td>
                    <input
                      className="mono"
                      placeholder="e.g. 1710"
                      aria-label={`Default ${i + 1}`}
                      value={String(s.default ?? "")}
                      onChange={(e) =>
                        setField("default", key === "timeout_seconds" && /^\d+$/.test(e.target.value) ? Number(e.target.value) : e.target.value)
                      }
                    />
                  </td>
                  <td className="col-action">
                    <input type="checkbox" aria-label={`Required ${i + 1}`} checked={Boolean(s.required)} onChange={(e) => setField("required", e.target.checked)} />
                  </td>
                  <td>
                    <input
                      className="mono"
                      aria-label={`Query parameter ${i + 1}`}
                      placeholder="e.g. sap-client"
                      value={String(s.query_param ?? "")}
                      onChange={(e) => setField("query_param", e.target.value)}
                    />
                  </td>
                  <td className="used-in">
                    {(usage[key] ?? []).length === 0 ? (
                      <span>Not used yet</span>
                    ) : (
                      <ul>
                        {usage[key].map((u) => (
                          <li key={u}>{u}</li>
                        ))}
                      </ul>
                    )}
                  </td>
                  <td className="col-action">
                    <button
                      className="btn btn--small"
                      onClick={() => edit((p) => (p.instance_settings = Object.fromEntries(rows.filter((_, j) => j !== i))))}
                    >
                      Remove
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <div className="actions">
          <button
            className="btn btn--small"
            onClick={() => edit((p) => (p.instance_settings = { ...settings, [`setting_${Object.keys(settings).length + 1}`]: { label: "" } }))}
          >
            Add setting
          </button>
        </div>
        <Hint>
          Query parameter: appended to every request URL, e.g. <span className="mono">sap-client</span>. Reference a
          setting in a path as <span className="mono">{"{settings.key}"}</span> or in a request body as{" "}
          <span className="mono">{"\"from\": \"settings.key\""}</span>.
        </Hint>
      </div>

      {/* 4. Operations */}
      <div className="panel">
        <h3 className="panel__title">4. Operations</h3>
        <p className="muted">
          The requests the portal sends to this ERP. Paths are relative to each instance&apos;s base URL.
          Placeholders: <span className="mono">{"{order_id}"}</span>, <span className="mono">{"{erp_order_id}"}</span>,{" "}
          <span className="mono">{"{client_reference}"}</span>, <span className="mono">{"{settings.key}"}</span>.
        </p>
        {OPERATIONS.map((meta) => {
          const op = operations[meta.key] ? obj(operations[meta.key]) : null;
          const setOp = (fn: (o: P) => void) =>
            edit((p) => {
              const o = obj(p.operations[meta.key]);
              fn(o);
              p.operations[meta.key] = o;
            });
          const toggle = (on: boolean) =>
            edit((p) => {
              p.operations = obj(p.operations);
              if (on) p.operations[meta.key] = { method: "GET", path: "", extract: Object.fromEntries(meta.needs.map((n) => [n, ""])) };
              else delete p.operations[meta.key];
            });
          const readCount = Object.keys(obj(op?.extract)).length;
          return (
            <details key={meta.key} className="op">
              <summary className="op__summary">
                <span className="op__name">{meta.label}</span>
                {meta.required ? (
                  <span className="badge badge--neutral">Required</span>
                ) : op ? (
                  <span className="badge badge--success">Enabled</span>
                ) : (
                  <span className="badge badge--neutral">Disabled</span>
                )}
                <span className="op__request mono">{op ? `${op.method ?? ""} ${op.path || "(no path)"}` : "Not configured"}</span>
                {op && <span className="op__meta muted">{readCount} value{readCount === 1 ? "" : "s"} read</span>}
              </summary>
              <div className="op__body stack stack--tight">
                <p className="field__hint">{meta.help}</p>
                {!meta.required && (
                  <label className="inline-check">
                    <input type="checkbox" checked={Boolean(op)} onChange={(e) => toggle(e.target.checked)} />
                    Enable this operation
                  </label>
                )}
                {op && (
                  <>
                    <RequestPreview
                      compact
                      title="Example request (example instance, sample order)"
                      preview={previews[meta.key] ?? null}
                      highlight={highlight}
                    />
                    <div className="request-row" onFocusCapture={() => setHighlight("path")}>
                      <label className="field">
                        <span className="field__label">Method</span>
                        <select value={String(op.method ?? "GET")} onChange={(e) => setOp((o) => (o.method = e.target.value))}>
                          {["GET", "POST", "PUT", "PATCH", "DELETE"].map((m) => (
                            <option key={m}>{m}</option>
                          ))}
                        </select>
                      </label>
                      <label className="field field--grow">
                        <span className="field__label">Path</span>
                        <input
                          className="mono"
                          placeholder={meta.path}
                          value={String(op.path ?? "")}
                          onChange={(e) => setOp((o) => (o.path = e.target.value))}
                        />
                      </label>
                      <label className="field">
                        <span className="field__label">Not-found status</span>
                        <input
                          className="mono narrow"
                          placeholder="e.g. 404"
                          value={op.not_found_status ?? ""}
                          onChange={(e) =>
                            setOp((o) => (/^\d+$/.test(e.target.value) ? (o.not_found_status = Number(e.target.value)) : delete o.not_found_status))
                          }
                        />
                      </label>
                    </div>
                    <Hint>Not-found status: the HTTP code that means the record does not exist. Treated as a normal result, not an error.</Hint>

                    <div>
                      <span className="field__label">Query parameters</span>
                      <PairsEditor
                        value={obj(op.query)}
                        onChange={(q) => setOp((o) => (Object.keys(q).length ? (o.query = q) : delete o.query))}
                        keyLabel="Parameter"
                        valueLabel="Value"
                        addLabel="Add parameter"
                        emptyText="No query parameters."
                        keyPlaceholder={meta.query[0]}
                        valuePlaceholder={meta.query[1]}
                      />
                    </div>

                    <div>
                      <span className="field__label">Response fields</span>
                      <Hint>
                        Values read from the response. Path uses dot notation, e.g. <span className="mono">d.SalesOrder</span>.
                        {meta.key === "fetch_status" && " These names are used by the status mapping."}
                      </Hint>
                      <PairsEditor
                        value={obj(op.extract)}
                        onChange={(x) => setOp((o) => (o.extract = x))}
                        keyLabel="Name"
                        valueLabel="Response path"
                        addLabel="Add field"
                        lockedKeys={meta.needs}
                        emptyText="No response fields."
                        keyPlaceholder={meta.field[0]}
                        valuePlaceholder={meta.field[1]}
                      />
                    </div>

                    {(meta.key === "submit" || op.body) && (
                      <JsonEditor
                        key={`${meta.key}-body-${revision}`}
                        label="Request body mapping"
                        hint={
                          <>
                            Maps order fields to the ERP&apos;s request body. Each ERP field takes a rule, e.g.{" "}
                            <span className="mono">{"{\"from\": \"client_reference\"}"}</span>. Supported:{" "}
                            <span className="mono">required</span>, <span className="mono">lookup</span>,{" "}
                            <span className="mono">value_map</span>, <span className="mono">format</span>,{" "}
                            <span className="mono">max_length</span>, <span className="mono">each</span> (per line). Verify with Dry run.
                          </>
                        }
                        initial={op.body ?? {}}
                        onChange={(b) => setOp((o) => (o.body = b))}
                        rows={12}
                      />
                    )}
                  </>
                )}
              </div>
            </details>
          );
        })}
      </div>

      {/* 5. Status mapping */}
      <div className="panel">
        <h3 className="panel__title">5. Status mapping</h3>
        <p className="muted">
          Rules are evaluated top to bottom; the first match sets the order status. If no rule
          matches, the status is unchanged. Comparison ignores case.
          {statusInputs.length === 0 && " Add a response field to Read status first."}
        </p>
        <table className="table">
          <thead>
            <tr>
              <th className="num">#</th>
              <th>Condition</th>
              <th>Status</th>
              <th className="col-action">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rules.map((rule, i) => {
              const conditions = Object.entries(obj(rule.when));
              const putRule = (r: P) =>
                edit((p) => {
                  p.status_rules[i] = r;
                });
              const putConditions = (c: [string, unknown][]) => putRule({ ...rule, when: Object.fromEntries(c) });
              return (
                <tr key={i}>
                  <td className="num">{i + 1}</td>
                  <td>
                    {conditions.map(([field, values], c) => (
                      <div key={c} className="condition">
                        <span className="muted condition__joiner">{c === 0 ? "If" : "and"}</span>
                        <select
                          aria-label={`Rule ${i + 1} field ${c + 1}`}
                          value={field}
                          onChange={(e) => {
                            const next = [...conditions];
                            next[c] = [e.target.value, values];
                            putConditions(next);
                          }}
                        >
                          {!statusInputs.includes(field) && <option value={field}>{field || "select…"}</option>}
                          {statusInputs.map((s) => (
                            <option key={s}>{s}</option>
                          ))}
                        </select>
                        <span className="muted">is any of</span>
                        <ListInput
                          label={`Rule ${i + 1} values ${c + 1}`}
                          placeholder="e.g. cancelled, canceled"
                          value={arr(values)}
                          onChange={(v) => {
                            const next = [...conditions];
                            next[c] = [field, v];
                            putConditions(next);
                          }}
                        />
                        {conditions.length > 1 && (
                          <button className="btn btn--small" onClick={() => putConditions(conditions.filter((_, j) => j !== c))}>
                            Remove
                          </button>
                        )}
                      </div>
                    ))}
                    <button
                      className="btn btn--small"
                      disabled={statusInputs.length === 0}
                      onClick={() => putConditions([...conditions, [statusInputs.find((s) => !(s in obj(rule.when))) ?? statusInputs[0], []]])}
                    >
                      Add condition
                    </button>
                  </td>
                  <td>
                    <select aria-label={`Rule ${i + 1} status`} value={String(rule.then ?? "")} onChange={(e) => putRule({ ...rule, then: e.target.value })}>
                      {STATUSES.map(([v, l]) => (
                        <option key={v} value={v}>
                          {l}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="col-action">
                    <div className="actions actions--tight">
                      <button
                        className="btn btn--small"
                        disabled={i === 0}
                        aria-label={`Move rule ${i + 1} up`}
                        onClick={() => edit((p) => ([p.status_rules[i - 1], p.status_rules[i]] = [p.status_rules[i], p.status_rules[i - 1]]))}
                      >
                        Up
                      </button>
                      <button
                        className="btn btn--small"
                        disabled={i === rules.length - 1}
                        aria-label={`Move rule ${i + 1} down`}
                        onClick={() => edit((p) => ([p.status_rules[i + 1], p.status_rules[i]] = [p.status_rules[i], p.status_rules[i + 1]]))}
                      >
                        Down
                      </button>
                      <button className="btn btn--small" onClick={() => edit((p) => p.status_rules.splice(i, 1))}>
                        Remove
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <div className="actions">
          <button
            className="btn btn--small"
            disabled={statusInputs.length === 0}
            onClick={() =>
              edit((p) => {
                p.status_rules = [...arr(p.status_rules), { when: { [statusInputs[0]]: [] }, then: "CONFIRMED" }];
              })
            }
          >
            Add rule
          </button>
        </div>
      </div>

      {/* 6. Error handling */}
      <div className="panel">
        <h3 className="panel__title">6. Error handling</h3>
        <p className="muted">
          Retryable errors are sent again later. Non-retryable errors reject the order. Enter HTTP
          status codes separated by commas; <span className="mono">TIMEOUT</span> and{" "}
          <span className="mono">CONNECTION</span> cover requests that get no response.
        </p>
        <div className="grid">
          <label className="field">
            <span className="field__label">Retryable</span>
            <ListInput
              label="Retryable error codes"
              numbers
              placeholder="e.g. 429, 500, 503, TIMEOUT"
              value={arr(errors.transient)}
              onChange={(v) => edit((p) => (p.errors = { ...obj(p.errors), transient: v }))}
            />
          </label>
          <label className="field">
            <span className="field__label">Non-retryable</span>
            <ListInput
              label="Non-retryable error codes"
              numbers
              placeholder="e.g. 400, 404, 422"
              value={arr(errors.terminal)}
              onChange={(v) => edit((p) => (p.errors = { ...obj(p.errors), terminal: v }))}
            />
          </label>
        </div>
        {arr(errors.body_rules).length > 0 && (
          <Hint>
            {arr(errors.body_rules).length} response-content rule{arr(errors.body_rules).length === 1 ? "" : "s"} also apply. Edit them in the JSON view.
          </Hint>
        )}
      </div>
    </div>
  );
}
