import { useCallback, useEffect, useState } from "react";
import {
  api,
  describeError,
  type Instance,
  type InstanceForm,
  type InstanceSummary,
  type Json,
  type ProfileSummary,
} from "./api";
import { ActionButton, Hint, Issues, JsonEditor, LookupEditor, Notice, PageHeader, Pre } from "./components";
import { RequestPreview, useLivePreview } from "./RequestPreview";

const LOGIN_WORDS: Record<string, string> = {
  NONE: "None",
  BASIC: "Basic (user name and password)",
  BEARER_TOKEN: "Bearer token",
  OAUTH2_CLIENT_CREDENTIALS: "OAuth 2.0 client credentials",
  OAUTH1_HMAC_SHA256: "OAuth 1.0a request signing",
};

/** Example values shown as placeholders for common settings. */
const SETTING_EXAMPLES: Record<string, string> = {
  username: "PORTAL_COMM_USER",
  token_url: "https://auth.example.com/oauth/token",
  client_id: "portal-client",
  account_id: "1234567",
  consumer_key: "ck-portal",
  token_id: "tk-portal",
  sap_client: "100",
  sales_org: "1710",
  dist_channel: "10",
  division: "00",
  order_type: "OR",
  timeout_seconds: "30",
};

const slug = (text: string) =>
  text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 40);

/** The connection form, generated from the ERP type: login method, its settings, the type's settings. */
function ConnectionForm({
  draft,
  form,
  isNew,
  onChange,
  onFocusSource,
  usage,
}: {
  draft: Instance;
  form: InstanceForm;
  isNew: boolean;
  onChange: (change: Partial<Instance>) => void;
  onFocusSource: (source: string) => void;
  usage: Record<string, string[]>;
}) {
  const loginSettings = form.login_settings[draft.auth_method] ?? {};
  const secret = form.login_secret[draft.auth_method];
  const typeKeys = Object.keys(form.settings).filter((k) => !(k in loginSettings));
  const extraKeys = Object.keys(draft.settings ?? {}).filter(
    (k) => !(k in loginSettings) && !(k in form.settings),
  );

  const setSetting = (key: string, value: string) => {
    const settings = { ...(draft.settings ?? {}) };
    if (value === "") delete settings[key];
    else settings[key] = value;
    onChange({ settings });
  };

  const row = (key: string, label: string, note: string | null, fallback?: string | number) => {
    const isLogin = key in loginSettings;
    const places = isLogin ? ["Authorization header"] : (usage[key] ?? []);
    return (
    <tr key={key}>
      <td>
        {label}
        {note && <span className="muted"> ({note})</span>}
      </td>
      <td>
        <input
          className="mono"
          aria-label={label}
          onFocus={() => onFocusSource(isLogin ? "auth" : `settings.${key}`)}
          value={String(draft.settings?.[key] ?? "")}
          placeholder={
            fallback !== undefined && fallback !== ""
              ? `${fallback} (default)`
              : SETTING_EXAMPLES[key]
                ? `e.g. ${SETTING_EXAMPLES[key]}`
                : "e.g. value for this system"
          }
          onChange={(e) => setSetting(key, e.target.value)}
        />
      </td>
      <td className="mono">{fallback ?? "—"}</td>
      <td className="used-in">
        {places.length === 0 ? (
          <span>Not used by any operation</span>
        ) : (
          <ul>
            {places.map((u) => (
              <li key={u}>{u}</li>
            ))}
          </ul>
        )}
      </td>
    </tr>
    );
  };

  return (
    <div className="panel">
      <h3 className="panel__title">Connection details</h3>
      <p className="muted">
        Fields are defined by the ERP type <strong>{form.name}</strong>.
      </p>
      <div className="grid">
        <label className="field">
          <span className="field__label">Name</span>
          <Hint>Display name, e.g. customer and environment. Can be changed later.</Hint>
          <input
            placeholder="e.g. Northwind SAP, APAC production"
            value={draft.label}
            onChange={(e) =>
              onChange(
                isNew && (draft.instance_id === "" || draft.instance_id === slug(draft.label))
                  ? { label: e.target.value, instance_id: slug(e.target.value) }
                  : { label: e.target.value },
              )
            }
          />
        </label>
        <label className="field">
          <span className="field__label">Instance ID</span>
          <Hint>
            {isNew
              ? "Permanent identifier, generated from the name. Cannot be changed after creation."
              : "Permanent identifier. Referenced by orders."}
          </Hint>
          <input
            className="mono"
            value={draft.instance_id}
            readOnly={!isNew}
            placeholder="e.g. sap-apac-prod"
            onChange={(e) => onChange({ instance_id: e.target.value })}
          />
        </label>
        <label className="field field--wide">
          <span className="field__label">Base URL</span>
          <Hint>Root URL of the ERP API. Operation paths are appended to it.</Hint>
          <input
            className="mono"
            placeholder="e.g. https://my300123-api.s4hana.example.com"
            value={draft.base_url}
            onFocus={() => onFocusSource("base_url")}
            onChange={(e) => onChange({ base_url: e.target.value })}
          />
        </label>
        <label className="field">
          <span className="field__label">Authentication method</span>
          <Hint>Limited to the methods the ERP type allows. Determines the credential fields below.</Hint>
          <select
            value={draft.auth_method}
            onFocus={() => onFocusSource("auth")}
            onChange={(e) => onChange({ auth_method: e.target.value })}
          >
            {form.allowed_methods.map((m) => (
              <option key={m} value={m}>
                {LOGIN_WORDS[m] ?? m}
                {m === form.default_method ? " (default)" : ""}
              </option>
            ))}
          </select>
        </label>
        <div className="field">
          <span className="field__label">Secret</span>
          <span className="field__hint">
            {secret
              ? `${secret}: stored in the secret store, not in this form. Not collected in this POC.`
              : "Not required for this method."}
          </span>
        </div>
      </div>

      <h4 className="panel__subtitle">Settings</h4>
      <p className="field__hint">
        Empty values use the ERP type default.
      </p>
      <table className="table">
        <thead>
          <tr>
            <th>Setting</th>
            <th>Value for this instance</th>
            <th>Default</th>
            <th>Used in</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(loginSettings).map(([key, label]) => row(key, label, "authentication"))}
          {typeKeys.map((key) => {
            const spec = form.settings[key];
            return row(key, spec.label, spec.required ? "required" : null, spec.default);
          })}
          {extraKeys.map((key) => row(key, key, "unused"))}
        </tbody>
      </table>
    </div>
  );
}

type Mode = { kind: "none" } | { kind: "view"; id: string } | { kind: "new" };

export function InstancesPage({
  startNewFor,
  onDryRun,
  onGoToTypes,
}: {
  startNewFor: string | null;
  onDryRun: (id: string) => void;
  onGoToTypes: () => void;
}) {
  const [list, setList] = useState<InstanceSummary[]>([]);
  const [types, setTypes] = useState<ProfileSummary[]>([]);
  const [mode, setMode] = useState<Mode>({ kind: "none" });
  const [draft, setDraft] = useState<Instance | null>(null);
  const [form, setForm] = useState<InstanceForm | null>(null);
  const [differences, setDifferences] = useState<string[]>([]);
  const [effective, setEffective] = useState<Json | null>(null);
  const [loadCount, setLoadCount] = useState(0);
  const [issues, setIssues] = useState<string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [highlight, setHighlight] = useState<string | null>(null);
  const [previewOp, setPreviewOp] = useState("submit");
  const live = useLivePreview(
    draft && form ? () => api.previewInstance(draft, previewOp) : null,
    { draft, previewOp },
  );

  const refresh = useCallback(() => {
    api.instances().then(setList).catch((e) => setIssues(describeError(e)));
    api.profiles().then(setTypes).catch((e) => setIssues(describeError(e)));
  }, []);
  useEffect(refresh, [refresh]);

  const reset = () => {
    setIssues([]);
    setNotice(null);
    setEffective(null);
  };

  const open = async (id: string, message: string | null = null) => {
    reset();
    try {
      const { instance, differences: diff } = await api.instance(id);
      setForm(await api.instanceForm(instance.erp_type));
      setDraft(instance);
      setDifferences(diff);
      setMode({ kind: "view", id });
      setLoadCount((n) => n + 1);
      setNotice(message);
    } catch (e) {
      setIssues(describeError(e));
    }
  };

  const startNew = useCallback(async (erpType: string) => {
    setIssues([]);
    setNotice(null);
    setEffective(null);
    try {
      const nextForm = await api.instanceForm(erpType);
      setForm(nextForm);
      setDraft({
        instance_id: "",
        label: "",
        erp_type: erpType,
        base_url: "",
        auth_method: nextForm.default_method,
        settings: {},
        lookups: Object.fromEntries(nextForm.lookups.map((name) => [name, {}])),
        override: {},
      });
      setDifferences([]);
      setMode({ kind: "new" });
      setLoadCount((n) => n + 1);
    } catch (e) {
      setIssues(describeError(e));
    }
  }, []);

  useEffect(() => {
    if (startNewFor) void startNew(startNewFor);
  }, [startNewFor, startNew]);

  const update = (change: Partial<Instance>) => draft && setDraft({ ...draft, ...change });

  const validate = () => {
    if (!draft) return;
    reset();
    api
      .validateInstance(draft)
      .then(() => setNotice("Validation passed."))
      .catch((e) => setIssues(describeError(e)));
  };

  const create = () => {
    if (!draft) return;
    reset();
    api
      .createInstance(draft)
      .then((created) => {
        refresh();
        void open(created.instance_id, "Instance created. Use Dry run to preview its requests.");
      })
      .catch((e) => setIssues(describeError(e)));
  };

  const save = async () => {
    if (!draft) return;
    reset();
    try {
      await api.saveInstance(draft);
      const { differences: diff } = await api.instance(draft.instance_id);
      setDifferences(diff);
      setNotice("Changes saved.");
      refresh();
    } catch (e) {
      setIssues(describeError(e));
    }
  };

  const remove = () => {
    if (!draft || mode.kind !== "view") return;
    if (!window.confirm(`Delete the instance "${draft.label}"? This cannot be undone.`)) return;
    reset();
    api
      .deleteInstance(draft.instance_id)
      .then(() => {
        setMode({ kind: "none" });
        setDraft(null);
        refresh();
        setNotice(`Instance "${draft.label}" deleted.`);
      })
      .catch((e) => setIssues(describeError(e)));
  };

  const showEffective = () => {
    if (!draft) return;
    api
      .effective(draft.instance_id)
      .then(setEffective)
      .catch((e) => setIssues(describeError(e)));
  };

  const [pickType, setPickType] = useState("");
  const noTypes = types.length === 0;

  return (
    <>
      <PageHeader
        title="ERP instances"
        description="An instance is one connected ERP system, such as a customer's production SAP. It uses an ERP type and adds its own URL, credentials, settings, product mappings and optional overrides."
      >
        <span className="inline-form">
          <select
            aria-label="ERP type for the new instance"
            value={pickType}
            disabled={noTypes}
            onChange={(e) => setPickType(e.target.value)}
          >
            <option value="">Select ERP type…</option>
            {types.map((t) => (
              <option key={t.erp_type} value={t.erp_type}>
                {t.name}
              </option>
            ))}
          </select>
          <ActionButton
            label="Add instance"
            variant="primary"
            onClick={() => void startNew(pickType)}
            disabledReason={
              noTypes ? "Create an ERP type first." : !pickType ? "Select an ERP type." : null
            }
          />
        </span>
      </PageHeader>

      <div className="split">
        <aside className="panel list">
          <h3 className="panel__title">All instances</h3>
          {list.length === 0 && (
            <div className="empty">
              <p className="muted">No instances yet.</p>
              {noTypes && (
                <button className="btn" onClick={onGoToTypes}>
                  Go to ERP types
                </button>
              )}
            </div>
          )}
          {list.map((i) => (
            <button
              key={i.instance_id}
              className={`list__item ${mode.kind === "view" && i.instance_id === mode.id ? "is-active" : ""}`}
              onClick={() => void open(i.instance_id)}
            >
              <span className="list__name">{i.label}</span>
              <span className="mono muted">
                {i.erp_type} · {i.differences} difference{i.differences === 1 ? "" : "s"}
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
                Select an instance to view or edit it.
              </p>
            </>
          )}

          {draft && form && mode.kind !== "none" && (
            <>
              {mode.kind === "view" ? (
                <div className="panel">
                  <h3 className="panel__title">Actions</h3>
                  <Notice text={notice} />
                  <div className="actions">
                    <ActionButton
                      label="Dry run"
                      variant="primary"
                      onClick={() => onDryRun(draft.instance_id)}
                    />
                    <ActionButton
                      label={effective ? "Hide effective configuration" : "Show effective configuration"}
                      onClick={() => (effective ? setEffective(null) : showEffective())}
                    />
                    <ActionButton label="Delete" variant="danger" onClick={remove} />
                  </div>
                  {effective && (
                    <>
                      <h4 className="panel__subtitle">
                        Effective configuration: ERP type with this instance&apos;s overrides applied (last saved)
                      </h4>
                      <Pre value={effective} />
                    </>
                  )}
                </div>
              ) : (
                <div className="callout callout--info">
                  New instance of <strong>{form.name}</strong>. Not saved until you select Create instance.
                </div>
              )}

              <div className="editor">
              <div className="stack">
              <ConnectionForm
                draft={draft}
                form={form}
                isNew={mode.kind === "new"}
                onChange={update}
                onFocusSource={setHighlight}
                usage={live.preview?.settings_usage ?? {}}
              />

              <div
                className="panel"
                onFocusCapture={(e) => {
                  const list = (e.target as HTMLElement).dataset.list;
                  if (list) setHighlight(`lookup:${list}`);
                }}
              >
                <h3 className="panel__title">Product mapping</h3>
                <p className="muted">
                  Maps portal product codes to this ERP&apos;s codes. Orders containing an unmapped product are rejected.
                </p>
                <LookupEditor
                  value={draft.lookups ?? {}}
                  required={form.lookups}
                  onChange={(lookups) => update({ lookups })}
                />
              </div>

              <div className="panel" onFocusCapture={() => setHighlight(null)}>
                <h3 className="panel__title">Overrides (advanced)</h3>
                <p className="muted">
                  Instance-specific changes to the ERP type. Leave <span className="mono">{"{}"}</span> if none are needed. Allowed: request body, query parameters, response fields and additional status rules. Paths, authentication and error handling are defined on the ERP type.
                </p>
                <details className="examples">
                  <summary>Examples</summary>
                  <p className="field__hint">Add a field to the request body:</p>
                  <Pre value={{ operations: { submit: { body: { YY1_EndCustomer_SDH: { from: "parties.end_customer_name" } } } } }} />
                  <p className="field__hint">Remove a field (null):</p>
                  <Pre value={{ operations: { submit: { body: { shipAddress: null } } } }} />
                  <p className="field__hint">Add a status rule, evaluated before the ERP type rules:</p>
                  <Pre value={{ status_rules_extra: [{ when: { delivery_block: ["01"] }, then: "NO_CHANGE" }] }} />
                </details>
                {mode.kind === "view" && <h4 className="panel__subtitle">Current overrides</h4>}
                {mode.kind === "view" &&
                  (differences.length === 0 ? (
                    <p className="muted">None.</p>
                  ) : (
                    <ul className="mono">
                      {differences.map((d) => (
                        <li key={d}>{d}</li>
                      ))}
                    </ul>
                  ))}
                <JsonEditor
                  key={`override-${mode.kind}-${loadCount}`}
                  label="Overrides (JSON)"
                  hint="Validate to check, then use Dry run to review the effect."
                  initial={draft.override ?? {}}
                  onChange={(override) => update({ override: override as Json })}
                  rows={12}
                />
              </div>

              <div className="panel">
                <Issues issues={issues} />
                {mode.kind === "new" && <Notice text={notice} />}
                <div className="actions">
                  <ActionButton label="Validate" onClick={validate} />
                  {mode.kind === "view" ? (
                    <ActionButton label="Save changes" variant="primary" onClick={() => void save()} />
                  ) : (
                    <>
                      <ActionButton label="Create instance" variant="primary" onClick={create} />
                      <ActionButton label="Cancel" onClick={() => setMode({ kind: "none" })} />
                    </>
                  )}
                </div>
              </div>
              </div>
              <aside className="editor__preview">
                <RequestPreview
                  preview={live.preview}
                  error={live.error}
                  loading={live.loading}
                  highlight={highlight}
                  title="Live request preview"
                  operations={["submit", "fetch_status", "find_existing"]}
                  operation={previewOp}
                  onOperation={setPreviewOp}
                />
              </aside>
              </div>
            </>
          )}
        </section>
      </div>
    </>
  );
}
