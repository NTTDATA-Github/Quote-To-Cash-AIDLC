import { useCallback, useEffect, useState } from "react";
import { api, describeError, type Json, type ProfileSummary } from "./api";
import { Badge, Issues, JsonEditor, Notice } from "./components";

interface Operation {
  method: string;
  path: string;
  extract?: Record<string, unknown>;
}
interface Rule {
  when: Record<string, string[]>;
  then: string;
}
interface Setting {
  label: string;
  default?: string | number;
  required?: boolean;
  query_param?: string;
}

const OPERATION_WORDS: Record<string, string> = {
  find_existing: "Duplicate check",
  submit: "Create sales order",
  fetch_status: "Read status",
  fetch_shipments: "Read deliveries",
};

export function ProfilesPage() {
  const [list, setList] = useState<ProfileSummary[]>([]);
  const [code, setCode] = useState<string | null>(null);
  const [saved, setSaved] = useState<Json | null>(null);
  const [draft, setDraft] = useState<unknown>(null);
  const [loadCount, setLoadCount] = useState(0);
  const [issues, setIssues] = useState<string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(() => {
    api.profiles().then(setList).catch((e) => setIssues(describeError(e)));
  }, []);
  useEffect(refresh, [refresh]);

  const open = (next: string) => {
    setIssues([]);
    setNotice(null);
    api
      .profile(next)
      .then((profile) => {
        setCode(next);
        setSaved(profile);
        setDraft(profile);
        setLoadCount((n) => n + 1);
      })
      .catch((e) => setIssues(describeError(e)));
  };

  const validate = () => {
    setNotice(null);
    api
      .validateProfile(draft)
      .then(() => {
        setIssues([]);
        setNotice("The profile is valid.");
      })
      .catch((e) => setIssues(describeError(e)));
  };

  const save = () => {
    if (!code) return;
    setNotice(null);
    api
      .saveProfile(code, draft)
      .then((profile) => {
        setIssues([]);
        setSaved(profile);
        setNotice("Saved. Every instance of this ERP type still validates.");
        refresh();
      })
      .catch((e) => setIssues(describeError(e)));
  };

  // The draft may be half-edited, so read it defensively; Validate reports the real problems.
  const shown = (draft && typeof draft === "object" ? draft : saved) as Json | null;
  const asObject = <T,>(value: unknown): Record<string, T> =>
    value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, T>) : {};
  const operations = asObject<Operation>(shown?.operations);
  const rules = (Array.isArray(shown?.status_rules) ? shown.status_rules : []) as Rule[];
  const settings = asObject<Setting>(shown?.instance_settings);
  const describeWhen = (when: unknown) =>
    Object.entries(asObject<unknown>(when))
      .map(([field, values]) => `${field} is ${Array.isArray(values) ? values.join(" or ") : String(values)}`)
      .join(" and ");

  return (
    <div className="split">
      <aside className="panel list">
        <h2 className="panel__title">ERP types</h2>
        {list.map((p) => (
          <button
            key={p.erp_type}
            className={`list__item ${p.erp_type === code ? "is-active" : ""}`}
            onClick={() => open(p.erp_type)}
          >
            <span className="list__name">{p.name}</span>
            <span className="mono muted">
              {p.erp_type} · {p.instances} instance{p.instances === 1 ? "" : "s"}
            </span>
          </button>
        ))}
      </aside>

      <section className="stack">
        {!shown && <p className="muted">Choose an ERP type to see and edit its profile.</p>}
        {shown && (
          <>
            <div className="panel">
              <h2 className="panel__title">{String(shown.name)}</h2>
              <dl className="facts">
                <dt>API style</dt>
                <dd className="mono">{String(shown.api_style)}</dd>
                <dt>Login methods instances may use</dt>
                <dd className="mono">
                  {(() => {
                    const methods = asObject<unknown>(shown.auth).allowed_methods;
                    return Array.isArray(methods) ? methods.join(", ") : String(methods ?? "");
                  })()}
                </dd>
              </dl>
            </div>

            <div className="panel">
              <h3 className="panel__title">Settings each instance fills in</h3>
              <table className="table">
                <thead>
                  <tr>
                    <th>Key</th>
                    <th>Label</th>
                    <th>Default</th>
                    <th>Required</th>
                    <th>Added to every URL as</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(settings).map(([key, s]) => (
                    <tr key={key}>
                      <td className="mono">{key}</td>
                      <td>{String(s?.label ?? "")}</td>
                      <td className="mono">{String(s?.default ?? "—")}</td>
                      <td>{s?.required ? "Yes" : "No"}</td>
                      <td className="mono">{String(s?.query_param ?? "—")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="panel">
              <h3 className="panel__title">Operations</h3>
              <table className="table">
                <thead>
                  <tr>
                    <th>Operation</th>
                    <th>Request</th>
                    <th>Reads from the answer</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(operations).map(([name, op]) => (
                    <tr key={name}>
                      <td>{OPERATION_WORDS[name] ?? name}</td>
                      <td className="mono">
                        {String(op?.method ?? "")} {String(op?.path ?? "")}
                      </td>
                      <td className="mono">{Object.keys(asObject(op?.extract)).join(", ") || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="panel">
              <h3 className="panel__title">Status rules (top to bottom, first match wins)</h3>
              <table className="table">
                <thead>
                  <tr>
                    <th className="num">#</th>
                    <th>When the ERP says</th>
                    <th>Our status</th>
                  </tr>
                </thead>
                <tbody>
                  {rules.map((rule, index) => (
                    <tr key={index}>
                      <td className="num">{index + 1}</td>
                      <td className="mono">{describeWhen(rule?.when)}</td>
                      <td>
                        <Badge value={String(rule?.then ?? "")} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="panel">
              <h3 className="panel__title">Edit the profile</h3>
              <p className="muted">
                The tables above follow your edits. Saving is refused if the change would break an
                existing instance of this ERP type.
              </p>
              <Issues issues={issues} />
              <Notice text={notice} />
              <JsonEditor
                key={`${code}-${loadCount}`}
                label="Profile JSON"
                initial={saved}
                onChange={setDraft}
                rows={24}
              />
              <div className="actions">
                <button className="btn" onClick={validate}>
                  Validate
                </button>
                <button className="btn btn--primary" onClick={save}>
                  Save profile
                </button>
              </div>
            </div>
          </>
        )}
        {!shown && <Issues issues={issues} title="Something went wrong" />}
      </section>
    </div>
  );
}
