/* The editable form for one ERP type. Every part of the profile can be changed here; the JSON
 * view is only for the few advanced rules a form cannot show well. */
import { useEffect, useState } from "react";
import { Hint, JsonEditor } from "./components";

// The profile is loosely typed on purpose: it may be half-edited. The backend validates it.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type P = Record<string, any>;

const API_STYLES: [string, string, string][] = [
  ["REST_JSON", "REST with JSON", "Most modern ERPs: plain web requests that send and receive JSON."],
  [
    "SAP_ODATA_V2",
    "SAP OData V2",
    "SAP S/4HANA. Also handles what every SAP system needs: the CSRF token before each change, the {\"d\": …} wrapper around answers, and SAP's date format.",
  ],
];

const LOGINS: [string, string, string][] = [
  ["NONE", "None", "Only for test systems."],
  ["BASIC", "User name and password", "The instance gives a user name; the password is kept in the secret store."],
  ["BEARER_TOKEN", "Bearer token", "A fixed token, kept in the secret store."],
  ["OAUTH2_CLIENT_CREDENTIALS", "OAuth 2 client credentials", "The instance gives a token URL and client ID; the client secret is kept in the secret store."],
  ["OAUTH1_HMAC_SHA256", "Request signing (OAuth 1.0a)", "Used by NetSuite. Every request is signed."],
];

const OPERATIONS: { key: string; label: string; help: string; required: boolean; needs: string[] }[] = [
  {
    key: "find_existing",
    label: "Duplicate check",
    help: "Before creating an order, look for one we already sent, so a retry never creates it twice. Optional, but recommended.",
    required: false,
    needs: ["erp_order_id"],
  },
  {
    key: "submit",
    label: "Create sales order",
    help: "Sends our order to the ERP. Every ERP type needs this.",
    required: true,
    needs: ["erp_order_id"],
  },
  {
    key: "fetch_status",
    label: "Read status",
    help: "Reads the order's status from the ERP. Every ERP type needs this. The values it reads are what the status rules below look at.",
    required: true,
    needs: [],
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

/** A comma-separated list in one text box, e.g. "A, B, C". Keeps what you type while typing. */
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
    // Only react to changes coming from outside this box.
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

/** Key/value rows, e.g. query parameters or the values read from an answer. */
function PairsEditor({
  value,
  onChange,
  keyLabel,
  valueLabel,
  addLabel,
  lockedKeys = [],
  emptyText,
}: {
  value: P;
  onChange: (next: P) => void;
  keyLabel: string;
  valueLabel: string;
  addLabel: string;
  lockedKeys?: string[];
  emptyText: string;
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
                    value={k}
                    readOnly={locked}
                    onChange={(e) => {
                      const next = [...rows];
                      next[i] = [e.target.value, v];
                      put(next);
                    }}
                  />
                  {locked && <Hint>Needed, cannot be renamed.</Hint>}
                </td>
                <td>
                  {advanced ? (
                    <span className="muted">
                      Advanced rule (<span className="mono">{JSON.stringify(v)}</span>). Edit it in the JSON view.
                    </span>
                  ) : (
                    <input
                      className="mono"
                      aria-label={`${valueLabel} ${i + 1}`}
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
                  {!locked && (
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
}: {
  profile: P;
  onChange: (next: P) => void;
  /** Changes when a different profile is loaded, so the request-body boxes reload. */
  revision: number;
}) {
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
      {/* 1. Basics */}
      <div className="panel">
        <h3 className="panel__title">1. Basics</h3>
        <div className="grid">
          <label className="field">
            <span className="field__label">Name</span>
            <Hint>What people see. You can change it any time.</Hint>
            <input value={String(profile.name ?? "")} onChange={(e) => edit((p) => (p.name = e.target.value))} />
          </label>
          <label className="field">
            <span className="field__label">Code (permanent ID)</span>
            <Hint>Set when the ERP type was created. Instances point at it, so it cannot change.</Hint>
            <input className="mono" value={String(profile.erp_type ?? "")} readOnly />
          </label>
        </div>
        <span className="field__label">How the ERP talks</span>
        <Hint>The kind of API the ERP has. Pick the one its API documentation describes.</Hint>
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
              <br />
              <span className="muted">{help}</span>
            </span>
          </label>
        ))}
        {profile.api_style === "SAP_ODATA_V2" && (
          <label className="field">
            <span className="field__label">Where to fetch the CSRF token</span>
            <Hint>Usually the service root, e.g. /sap/opu/odata/sap/API_SALES_ORDER_SRV/</Hint>
            <input
              className="mono"
              value={String(obj(profile.sap_odata).csrf_fetch_path ?? "")}
              onChange={(e) => edit((p) => (p.sap_odata = { csrf_fetch_path: e.target.value }))}
            />
          </label>
        )}
      </div>

      {/* 2. Login */}
      <div className="panel">
        <h3 className="panel__title">2. Login methods</h3>
        <p className="muted">
          Tick every way this ERP lets you log in. Each instance then picks one of them. The default
          is pre-selected when someone adds an instance.
        </p>
        <table className="table">
          <thead>
            <tr>
              <th>Allowed</th>
              <th>Login method</th>
              <th>Default</th>
            </tr>
          </thead>
          <tbody>
            {LOGINS.map(([value, label, help]) => {
              const on = allowed.includes(value);
              return (
                <tr key={value}>
                  <td>
                    <input
                      type="checkbox"
                      aria-label={`Allow ${label}`}
                      checked={on}
                      disabled={on && allowed.length === 1}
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
                  <td>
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
        <Hint>At least one must stay ticked.</Hint>
      </div>

      {/* 3. Instance settings */}
      <div className="panel">
        <h3 className="panel__title">3. Settings each instance fills in</h3>
        <p className="muted">
          The extra details every system of this ERP has its own value for, e.g. SAP&apos;s sales
          organization. The Add instance form asks for exactly these. The details a login method
          needs (e.g. user name) are asked for automatically: do not add them here.
        </p>
        <table className="table">
          <thead>
            <tr>
              <th>Setting ID</th>
              <th>Shown as</th>
              <th>Default (optional)</th>
              <th>Required</th>
              <th>Add to every web address as (optional)</th>
              <th className="col-action">
                <span className="sr-only">Remove</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {Object.keys(settings).length === 0 && (
              <tr>
                <td colSpan={6} className="muted">
                  None. Instances will only be asked for a web address and a login.
                </td>
              </tr>
            )}
            {Object.entries(settings).map(([key, raw], i) => {
              const s = obj(raw);
              const rows = Object.entries(settings);
              const putRow = (k: string, v: P) =>
                edit((p) => {
                  const next = rows.map(([rk, rv], j) => (j === i ? [k, v] : [rk, rv]));
                  p.instance_settings = Object.fromEntries(next);
                });
              const setField = (field: string, value: unknown) => {
                const v = { ...s };
                if (value === "" || value === false || value === undefined) delete v[field];
                else v[field] = value;
                putRow(key, v);
              };
              return (
                <tr key={i}>
                  <td>
                    <input className="mono" aria-label={`Setting ID ${i + 1}`} value={key} onChange={(e) => putRow(e.target.value, s)} />
                  </td>
                  <td>
                    <input aria-label={`Shown as ${i + 1}`} value={String(s.label ?? "")} onChange={(e) => setField("label", e.target.value)} />
                  </td>
                  <td>
                    <input
                      className="mono"
                      aria-label={`Default ${i + 1}`}
                      value={String(s.default ?? "")}
                      onChange={(e) =>
                        setField("default", key === "timeout_seconds" && /^\d+$/.test(e.target.value) ? Number(e.target.value) : e.target.value)
                      }
                    />
                  </td>
                  <td>
                    <input type="checkbox" aria-label={`Required ${i + 1}`} checked={Boolean(s.required)} onChange={(e) => setField("required", e.target.checked)} />
                  </td>
                  <td>
                    <input
                      className="mono"
                      aria-label={`Web address parameter ${i + 1}`}
                      placeholder="e.g. sap-client"
                      value={String(s.query_param ?? "")}
                      onChange={(e) => setField("query_param", e.target.value)}
                    />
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
            onClick={() => edit((p) => (p.instance_settings = { ...settings, [`setting_${Object.keys(settings).length + 1}`]: { label: "New setting" } }))}
          >
            Add setting
          </button>
        </div>
        <Hint>
          Use a setting in a request as {"{settings.<Setting ID>}"}, e.g. {"{settings.sales_org}"}, or map it into the
          request body with {"\"from\": \"settings.<Setting ID>\""}.
        </Hint>
      </div>

      {/* 4. Requests */}
      <div className="panel">
        <h3 className="panel__title">4. What the portal asks this ERP to do</h3>
        <p className="muted">
          One block per request. The path is added after each instance&apos;s web address. Words in
          braces are filled in when the request is built: {"{order_id}"} is our order number,{" "}
          {"{erp_order_id}"} is the ERP&apos;s, {"{client_reference}"} is the reseller&apos;s PO number,
          and {"{settings.xxx}"} is an instance setting.
        </p>
        {OPERATIONS.map((meta) => {
          const op = operations[meta.key] ? obj(operations[meta.key]) : null;
          const setOp = (fn: (o: P) => void) =>
            edit((p) => {
              const o = obj(p.operations[meta.key]);
              fn(o);
              p.operations[meta.key] = o;
            });
          return (
            <div key={meta.key} className="subpanel">
              <label className="subpanel__head">
                <input
                  type="checkbox"
                  checked={Boolean(op)}
                  disabled={meta.required}
                  aria-label={`Use ${meta.label}`}
                  onChange={(e) =>
                    edit((p) => {
                      p.operations = obj(p.operations);
                      if (e.target.checked)
                        p.operations[meta.key] = { method: "GET", path: "", extract: Object.fromEntries(meta.needs.map((n) => [n, ""])) };
                      else delete p.operations[meta.key];
                    })
                  }
                />
                <strong>{meta.label}</strong>
                {meta.required && <span className="muted"> (required)</span>}
              </label>
              <Hint>{meta.help}</Hint>
              {op && (
                <div className="stack stack--tight subpanel__body">
                  <div className="request-row">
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
                        placeholder="/api/sales-orders/{erp_order_id}"
                        value={String(op.path ?? "")}
                        onChange={(e) => setOp((o) => (o.path = e.target.value))}
                      />
                    </label>
                  </div>

                  <div>
                    <span className="field__label">Extra parameters in the web address (optional)</span>
                    <PairsEditor
                      value={obj(op.query)}
                      onChange={(q) => setOp((o) => (Object.keys(q).length ? (o.query = q) : delete o.query))}
                      keyLabel="Parameter"
                      valueLabel="Value"
                      addLabel="Add parameter"
                      emptyText="None."
                    />
                  </div>

                  <div>
                    <span className="field__label">Values to read from the ERP&apos;s answer</span>
                    <Hint>
                      Name on the left, where it is in the answer on the right, e.g. <span className="mono">id</span> or{" "}
                      <span className="mono">d.SalesOrder</span> (dots go into nested objects).
                      {meta.needs.length > 0 && <> This request must read <span className="mono">{meta.needs.join(", ")}</span>.</>}
                      {meta.key === "fetch_status" && " The status rules below use these names."}
                    </Hint>
                    <PairsEditor
                      value={obj(op.extract)}
                      onChange={(x) => setOp((o) => (o.extract = x))}
                      keyLabel="Name"
                      valueLabel="Where in the answer"
                      addLabel="Add value"
                      lockedKeys={meta.needs}
                      emptyText="Nothing is read yet."
                    />
                  </div>

                  <label className="field">
                    <span className="field__label">Answer code that means &quot;not found&quot; (optional)</span>
                    <Hint>E.g. 404. For the duplicate check, &quot;not found&quot; means it is safe to create the order.</Hint>
                    <input
                      className="mono narrow"
                      value={op.not_found_status ?? ""}
                      onChange={(e) =>
                        setOp((o) => (/^\d+$/.test(e.target.value) ? (o.not_found_status = Number(e.target.value)) : delete o.not_found_status))
                      }
                    />
                  </label>

                  {(meta.key === "submit" || op.body) && (
                    <JsonEditor
                      key={`${meta.key}-body-${revision}`}
                      label="What to send (request body)"
                      hint={
                        <>
                          Which of our order fields go where in the ERP&apos;s request. For each ERP field, give a rule such as{" "}
                          <span className="mono">{"{\"from\": \"client_reference\"}"}</span>. Other rules:{" "}
                          <span className="mono">required</span>, <span className="mono">lookup</span> (product list),{" "}
                          <span className="mono">value_map</span>, <span className="mono">format</span>, <span className="mono">max_length</span>, and{" "}
                          <span className="mono">each</span> to repeat per order line. Use Dry run to see the result.
                        </>
                      }
                      initial={op.body ?? {}}
                      onChange={(b) => setOp((o) => (o.body = b))}
                      rows={12}
                    />
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* 5. Status rules */}
      <div className="panel">
        <h3 className="panel__title">5. How the ERP&apos;s status becomes our status</h3>
        <p className="muted">
          Checked from the top; the first rule that matches decides. If none matches, the order does
          not move. The values come from Read status above
          {statusInputs.length > 0 ? (
            <>
              : <span className="mono">{statusInputs.join(", ")}</span>.
            </>
          ) : (
            ". Add a value there first."
          )}{" "}
          Upper or lower case does not matter.
        </p>
        <table className="table">
          <thead>
            <tr>
              <th className="num">#</th>
              <th>When the ERP says</th>
              <th>Our status</th>
              <th className="col-action">
                <span className="sr-only">Move or remove</span>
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
                        {c > 0 && <span className="muted">and</span>}
                        <select
                          aria-label={`Rule ${i + 1} value ${c + 1}`}
                          value={field}
                          onChange={(e) => {
                            const next = [...conditions];
                            next[c] = [e.target.value, values];
                            putConditions(next);
                          }}
                        >
                          {!statusInputs.includes(field) && <option value={field}>{field || "choose…"}</option>}
                          {statusInputs.map((s) => (
                            <option key={s}>{s}</option>
                          ))}
                        </select>
                        <span className="muted">is one of</span>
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
                      Add &quot;and&quot; condition
                    </button>
                  </td>
                  <td>
                    <select aria-label={`Rule ${i + 1} result`} value={String(rule.then ?? "")} onChange={(e) => putRule({ ...rule, then: e.target.value })}>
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

      {/* 6. Errors */}
      <div className="panel">
        <h3 className="panel__title">6. When the ERP answers with an error</h3>
        <p className="muted">
          Temporary problems are tried again later; permanent ones reject the order and tell the
          reseller. Give HTTP answer codes, separated by commas. TIMEOUT and CONNECTION mean the ERP
          did not answer at all.
        </p>
        <div className="grid">
          <label className="field">
            <span className="field__label">Temporary: try again later</span>
            <ListInput
              label="Temporary error codes"
              numbers
              placeholder="429, 500, 503, TIMEOUT"
              value={arr(errors.transient)}
              onChange={(v) => edit((p) => (p.errors = { ...obj(p.errors), transient: v }))}
            />
          </label>
          <label className="field">
            <span className="field__label">Permanent: reject the order</span>
            <ListInput
              label="Permanent error codes"
              numbers
              placeholder="400, 404, 422"
              value={arr(errors.terminal)}
              onChange={(v) => edit((p) => (p.errors = { ...obj(p.errors), terminal: v }))}
            />
          </label>
        </div>
        {arr(errors.body_rules).length > 0 && (
          <Hint>
            Plus {arr(errors.body_rules).length} rule(s) that look at the text of the ERP&apos;s answer. Edit those in the JSON view.
          </Hint>
        )}
      </div>
    </div>
  );
}
