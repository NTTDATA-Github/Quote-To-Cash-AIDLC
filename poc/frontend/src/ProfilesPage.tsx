import { useCallback, useEffect, useState } from "react";
import { api, describeError, type Json, type ProfileSummary } from "./api";
import { ActionButton, Badge, Hint, Issues, JsonEditor, Notice, PageHeader } from "./components";

const OPERATION_WORDS: Record<string, string> = {
  find_existing: "Duplicate check",
  submit: "Create sales order",
  fetch_status: "Read status",
  fetch_shipments: "Read deliveries",
};

/** "Acme ERP 2" -> "ACME_ERP_2". Codes must start with a letter. */
const toCode = (text: string) => {
  const code = text
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 40);
  return /^[0-9]/.test(code) ? `ERP_${code}` : code;
};

const LOGIN_WORDS: Record<string, string> = {
  NONE: "None",
  BASIC: "User name and password",
  BEARER_TOKEN: "Bearer token",
  OAUTH2_CLIENT_CREDENTIALS: "OAuth 2 client credentials",
  OAUTH1_HMAC_SHA256: "Request signing (OAuth 1.0a)",
};

const API_STYLE_WORDS: Record<string, string> = {
  REST_JSON: "REST with JSON",
  SAP_ODATA_V2: "SAP OData V2 (handles SAP's CSRF token, response wrapper and dates)",
};

const asObject = <T,>(value: unknown): Record<string, T> =>
  value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, T>) : {};

const describeWhen = (when: unknown) =>
  Object.entries(asObject<unknown>(when))
    .map(([field, values]) => `${field} is ${Array.isArray(values) ? values.join(" or ") : String(values)}`)
    .join(" and ");

/** Read-only tables of a profile. The profile may be half-edited, so read it defensively. */
function ProfileTables({ profile }: { profile: Json }) {
  const auth = asObject<unknown>(profile.auth);
  const methods = Array.isArray(auth.allowed_methods)
    ? auth.allowed_methods.map((m) => LOGIN_WORDS[String(m)] ?? String(m)).join(", ")
    : "";
  const style = String(profile.api_style ?? "");
  const settings = asObject<Json>(profile.instance_settings);
  const operations = asObject<Json>(profile.operations);
  const rules = (Array.isArray(profile.status_rules) ? profile.status_rules : []) as Json[];

  return (
    <>
      <div className="panel">
        <h3 className="panel__title">{String(profile.name ?? "")}</h3>
        <dl className="facts">
          <dt>Code (permanent ID)</dt>
          <dd className="mono">{String(profile.erp_type ?? "")}</dd>
          <dt>How it talks</dt>
          <dd>{API_STYLE_WORDS[style] ?? style}</dd>
          <dt>Login methods its instances may use</dt>
          <dd>{methods}</dd>
        </dl>
      </div>

      <div className="panel">
        <h3 className="panel__title">Settings each instance fills in</h3>
        <p className="muted">
          When someone adds an instance of this ERP type, the form asks for these. A default is
          used when the instance leaves the setting empty.
        </p>
        <table className="table">
          <thead>
            <tr>
              <th>Setting ID</th>
              <th>Shown as</th>
              <th>Default</th>
              <th>Must be filled in</th>
              <th>Added to every web address as</th>
            </tr>
          </thead>
          <tbody>
            {Object.keys(settings).length === 0 && (
              <tr>
                <td colSpan={5} className="muted">
                  None. Instances only need a web address and a login.
                </td>
              </tr>
            )}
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
        <h3 className="panel__title">What the portal asks this ERP to do</h3>
        <p className="muted">
          Each row is one request. Words in {"{braces}"} are filled in from the order or the
          instance when the request is built.
        </p>
        <table className="table">
          <thead>
            <tr>
              <th>Action</th>
              <th>Request</th>
              <th>Values it reads from the ERP&apos;s answer</th>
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
        <h3 className="panel__title">How the ERP&apos;s status becomes our status</h3>
        <p className="muted">
          Checked from the top. The first rule that matches decides. If none matches, the order
          does not move.
        </p>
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
    </>
  );
}

type Mode = { kind: "none" } | { kind: "view"; code: string } | { kind: "new" };

export function ProfilesPage({ onAddInstance }: { onAddInstance: (erpType: string) => void }) {
  const [list, setList] = useState<ProfileSummary[]>([]);
  const [mode, setMode] = useState<Mode>({ kind: "none" });
  const [saved, setSaved] = useState<Json | null>(null);
  const [draft, setDraft] = useState<unknown>(null);
  const [loadCount, setLoadCount] = useState(0);
  const [issues, setIssues] = useState<string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);

  // "Add ERP type" form
  const [start, setStart] = useState<"blank" | "copy">("blank");
  const [copyFrom, setCopyFrom] = useState("");
  const [newCode, setNewCode] = useState("");
  const [newName, setNewName] = useState("");
  const [codeEdited, setCodeEdited] = useState(false);
  const [draftReady, setDraftReady] = useState(false);

  const refresh = useCallback(() => {
    api.profiles().then(setList).catch((e) => setIssues(describeError(e)));
  }, []);
  useEffect(refresh, [refresh]);

  const reset = () => {
    setIssues([]);
    setNotice(null);
  };

  const open = (code: string, message: string | null = null) => {
    reset();
    api
      .profile(code)
      .then((profile) => {
        setMode({ kind: "view", code });
        setSaved(profile);
        setDraft(profile);
        setLoadCount((n) => n + 1);
        setNotice(message);
      })
      .catch((e) => setIssues(describeError(e)));
  };

  const startNew = (copySource: string | null) => {
    reset();
    setMode({ kind: "new" });
    setStart(copySource ? "copy" : "blank");
    setCopyFrom(copySource ?? list[0]?.erp_type ?? "");
    setNewCode("");
    setNewName("");
    setCodeEdited(false);
    setDraftReady(false);
    setSaved(null);
    setDraft(null);
  };

  const prepareDraft = () => {
    reset();
    api
      .draftProfile(newCode, newName, start === "copy" ? copyFrom : null)
      .then((profile) => {
        setSaved(profile);
        setDraft(profile);
        setLoadCount((n) => n + 1);
        setDraftReady(true);
      })
      .catch((e) => setIssues(describeError(e)));
  };

  const validate = () => {
    reset();
    api
      .validateProfile(draft)
      .then(() => setNotice("The profile is valid."))
      .catch((e) => setIssues(describeError(e)));
  };

  const create = () => {
    reset();
    api
      .createProfile(draft)
      .then((profile) => {
        refresh();
        open(String(profile.erp_type), "ERP type created. Next: add its first instance.");
      })
      .catch((e) => setIssues(describeError(e)));
  };

  const save = () => {
    if (mode.kind !== "view") return;
    reset();
    api
      .saveProfile(mode.code, draft)
      .then((profile) => {
        setSaved(profile);
        setNotice("Saved. Every instance of this ERP type still validates.");
        refresh();
      })
      .catch((e) => setIssues(describeError(e)));
  };

  const remove = () => {
    if (mode.kind !== "view") return;
    if (!window.confirm(`Delete the ERP type ${mode.code}? This cannot be undone.`)) return;
    reset();
    api
      .deleteProfile(mode.code)
      .then(() => {
        setMode({ kind: "none" });
        setSaved(null);
        setDraft(null);
        refresh();
        setNotice(`ERP type ${mode.code} deleted.`);
      })
      .catch((e) => setIssues(describeError(e)));
  };

  const shown = (draft && typeof draft === "object" ? draft : saved) as Json | null;
  const current = mode.kind === "view" ? list.find((p) => p.erp_type === mode.code) : undefined;

  return (
    <>
      <PageHeader
        title="ERP types"
        description="Set up once per kind of ERP, for example SAP S/4HANA. It says how to build requests, how our fields map to the ERP's, how its statuses map to ours, and what each instance must fill in."
      >
        <ActionButton label="Add ERP type" variant="primary" onClick={() => startNew(null)} />
      </PageHeader>

      <div className="split">
        <aside className="panel list">
          <h3 className="panel__title">All ERP types</h3>
          {list.length === 0 && (
            <div className="empty">
              <p className="muted">No ERP types yet.</p>
              <button className="btn btn--primary" onClick={() => startNew(null)}>
                Add ERP type
              </button>
            </div>
          )}
          {list.map((p) => (
            <button
              key={p.erp_type}
              className={`list__item ${mode.kind === "view" && p.erp_type === mode.code ? "is-active" : ""}`}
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
          {mode.kind === "none" && (
            <>
              <Notice text={notice} />
              <Issues issues={issues} title="Something went wrong" />
              <p className="muted">
                Choose an ERP type on the left to see and edit it, or click Add ERP type.
              </p>
            </>
          )}

          {mode.kind === "new" && (
            <div className="panel">
              <h3 className="panel__title">Add ERP type</h3>
              <ol className="steps">
                <li>Choose where to start, and give it a name.</li>
                <li>Click Prepare. A draft appears below: check it and change what you need.</li>
                <li>Click Create ERP type. Nothing is saved before that.</li>
              </ol>
              <label className={`choice ${start === "blank" ? "is-active" : ""}`}>
                <input type="radio" checked={start === "blank"} onChange={() => setStart("blank")} />
                <span>
                  <strong>Start from a blank skeleton</strong>
                  <br />
                  <span className="muted">
                    The smallest working profile: create an order, read its status, three status
                    rules. Use this for an ERP nothing like the ones you have.
                  </span>
                </span>
              </label>
              <label className={`choice ${start === "copy" ? "is-active" : ""}`}>
                <input
                  type="radio"
                  checked={start === "copy"}
                  disabled={list.length === 0}
                  onChange={() => setStart("copy")}
                />
                <span>
                  <strong>Copy an existing ERP type</strong>
                  <br />
                  <span className="muted">
                    {list.length === 0
                      ? "There is no ERP type to copy yet."
                      : "For a variant of an ERP you already have, e.g. another SAP edition."}
                  </span>
                </span>
              </label>
              {start === "copy" && list.length > 0 && (
                <label className="field">
                  <span className="field__label">Copy from</span>
                  <select value={copyFrom} onChange={(e) => setCopyFrom(e.target.value)}>
                    {list.map((p) => (
                      <option key={p.erp_type} value={p.erp_type}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <div className="grid">
                <label className="field">
                  <span className="field__label">Name</span>
                  <Hint>What people see in lists and menus. You can change it later.</Hint>
                  <input
                    placeholder="e.g. Acme ERP"
                    value={newName}
                    onChange={(e) => {
                      setNewName(e.target.value);
                      if (!codeEdited) setNewCode(toCode(e.target.value));
                    }}
                  />
                </label>
                <label className="field">
                  <span className="field__label">Code (permanent ID)</span>
                  <Hint>
                    Filled in from the name. Instances use it to point at this ERP type, so it
                    cannot be changed after you create it. Capitals, digits and _ only.
                  </Hint>
                  <input
                    className="mono"
                    placeholder="e.g. ACME_ERP"
                    value={newCode}
                    onChange={(e) => {
                      setCodeEdited(true);
                      setNewCode(toCode(e.target.value));
                    }}
                  />
                </label>
              </div>
              {!draftReady && <Issues issues={issues} />}
              <div className="actions">
                <ActionButton
                  label="Prepare"
                  variant="primary"
                  onClick={prepareDraft}
                  disabledReason={!newName.trim() ? "Give it a name first." : !newCode ? "The code is empty." : null}
                />
                <ActionButton label="Cancel" onClick={() => setMode({ kind: "none" })} />
              </div>
            </div>
          )}

          {shown && (mode.kind === "view" || draftReady) && (
            <>
              {mode.kind === "view" && (
                <div className="panel">
                  <h3 className="panel__title">What you can do with this ERP type</h3>
                  <Notice text={notice} />
                  <div className="actions">
                    <ActionButton
                      label="Add an instance of this type"
                      variant="primary"
                      onClick={() => onAddInstance(mode.code)}
                    />
                    <ActionButton label="Copy this type" onClick={() => startNew(mode.code)} />
                    <ActionButton
                      label="Delete ERP type"
                      variant="danger"
                      onClick={remove}
                      disabledReason={
                        current && current.instances > 0
                          ? `Used by ${current.instances} instance${current.instances === 1 ? "" : "s"}. Delete them first.`
                          : null
                      }
                    />
                  </div>
                </div>
              )}
              {mode.kind === "new" && (
                <div className="callout callout--info">
                  Draft of <strong>{newName}</strong> (<span className="mono">{newCode}</span>),
                  not saved yet. Check it below, then click Create ERP type at the bottom.
                </div>
              )}

              <ProfileTables profile={shown} />

              <div className="panel">
                <h3 className="panel__title">Edit this ERP type</h3>
                <p className="muted">
                  Everything above comes from this configuration. Change it here and the tables
                  above update as you type. Click Validate to check it.
                  {mode.kind === "view" &&
                    " Saving is refused if the change would break an existing instance of this ERP type."}
                </p>
                <Issues issues={issues} />
                {mode.kind === "new" && <Notice text={notice} />}
                <JsonEditor
                  key={`${mode.kind}-${loadCount}`}
                  label="Configuration (JSON)"
                  hint={
                    <>
                      Keep <span className="mono">erp_type</span> as it is: it is the permanent ID.
                      You can change <span className="mono">name</span>.
                    </>
                  }
                  initial={saved}
                  onChange={setDraft}
                  rows={24}
                />
                <div className="actions">
                  <ActionButton label="Validate" onClick={validate} />
                  {mode.kind === "view" ? (
                    <ActionButton label="Save changes" variant="primary" onClick={save} />
                  ) : (
                    <>
                      <ActionButton label="Create ERP type" variant="primary" onClick={create} />
                      <ActionButton label="Cancel" onClick={() => setMode({ kind: "none" })} />
                    </>
                  )}
                </div>
              </div>
            </>
          )}
        </section>
      </div>
    </>
  );
}
