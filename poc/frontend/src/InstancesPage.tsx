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

const LOGIN_WORDS: Record<string, string> = {
  NONE: "None",
  BASIC: "User name and password",
  BEARER_TOKEN: "Bearer token",
  OAUTH2_CLIENT_CREDENTIALS: "OAuth 2 client credentials",
  OAUTH1_HMAC_SHA256: "Request signing (OAuth 1.0a)",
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
}: {
  draft: Instance;
  form: InstanceForm;
  isNew: boolean;
  onChange: (change: Partial<Instance>) => void;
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

  const row = (key: string, label: string, note: string | null, fallback?: string | number) => (
    <tr key={key}>
      <td>
        {label}
        {note && <span className="muted"> ({note})</span>}
      </td>
      <td>
        <input
          className="mono"
          aria-label={label}
          value={String(draft.settings?.[key] ?? "")}
          placeholder={fallback !== undefined ? String(fallback) : ""}
          onChange={(e) => setSetting(key, e.target.value)}
        />
      </td>
      <td className="mono">{fallback ?? "—"}</td>
    </tr>
  );

  return (
    <div className="panel">
      <h3 className="panel__title">Connection details</h3>
      <p className="muted">
        This form comes from the ERP type <strong>{form.name}</strong>: it asks for what that ERP
        needs, and offers only the login methods it allows.
      </p>
      <div className="grid">
        <label className="field">
          <span className="field__label">Name</span>
          <Hint>What people see, e.g. the customer and the environment. You can change it later.</Hint>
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
          <span className="field__label">Instance ID (permanent)</span>
          <Hint>
            {isNew
              ? "Filled in from the name. Orders record it, so it cannot be changed after you create the instance."
              : "Cannot be changed: orders record it."}
          </Hint>
          <input
            className="mono"
            value={draft.instance_id}
            readOnly={!isNew}
            placeholder="lower-case letters, digits and dashes"
            onChange={(e) => onChange({ instance_id: e.target.value })}
          />
        </label>
        <label className="field field--wide">
          <span className="field__label">Web address</span>
          <Hint>The start of the ERP&apos;s API address. Request paths from the ERP type are added after it.</Hint>
          <input
            className="mono"
            placeholder="https://..."
            value={draft.base_url}
            onChange={(e) => onChange({ base_url: e.target.value })}
          />
        </label>
        <label className="field">
          <span className="field__label">Login method</span>
          <Hint>How the portal logs in to this system. Changing it changes the settings asked for below.</Hint>
          <select value={draft.auth_method} onChange={(e) => onChange({ auth_method: e.target.value })}>
            {form.allowed_methods.map((m) => (
              <option key={m} value={m}>
                {LOGIN_WORDS[m] ?? m}
                {m === form.default_method ? " (default)" : ""}
              </option>
            ))}
          </select>
        </label>
        <div className="field">
          <span className="field__label">Password or secret</span>
          <span className="field__hint">
            {secret
              ? `${secret}: kept in the secret store, never in this form. This POC does not ask for it.`
              : "This login method needs no secret."}
          </span>
        </div>
      </div>

      <h4 className="panel__subtitle">Settings</h4>
      <p className="field__hint">
        Leave a setting empty to use the default shown on the right. Settings marked required must
        be filled in.
      </p>
      <table className="table">
        <thead>
          <tr>
            <th>Setting</th>
            <th>Value for this instance</th>
            <th>Used when left empty</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(loginSettings).map(([key, label]) => row(key, label, "needed for the login"))}
          {typeKeys.map((key) => {
            const spec = form.settings[key];
            return row(key, spec.label, spec.required ? "required" : null, spec.default);
          })}
          {extraKeys.map((key) => row(key, key, "not used by this login method or ERP type"))}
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
      .then(() => setNotice("The instance is valid against its ERP type."))
      .catch((e) => setIssues(describeError(e)));
  };

  const create = () => {
    if (!draft) return;
    reset();
    api
      .createInstance(draft)
      .then((created) => {
        refresh();
        void open(created.instance_id, "Instance created. Next: dry run an order to see the request it produces.");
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
      setNotice("Saved.");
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
        description="One real ERP system you connect to, for example Northwind's EU SAP. It uses an ERP type and adds its own address, login, settings, product lookup lists and any differences from the standard."
      >
        <span className="inline-form">
          <select
            aria-label="ERP type for the new instance"
            value={pickType}
            disabled={noTypes}
            onChange={(e) => setPickType(e.target.value)}
          >
            <option value="">Choose an ERP type…</option>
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
              noTypes ? "Add an ERP type first." : !pickType ? "Choose its ERP type first." : null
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
                Choose an instance on the left to see and edit it, or choose an ERP type above and
                click Add instance.
              </p>
            </>
          )}

          {draft && form && mode.kind !== "none" && (
            <>
              {mode.kind === "view" ? (
                <div className="panel">
                  <h3 className="panel__title">What you can do with this instance</h3>
                  <Notice text={notice} />
                  <div className="actions">
                    <ActionButton
                      label="Dry run an order"
                      variant="primary"
                      onClick={() => onDryRun(draft.instance_id)}
                    />
                    <ActionButton
                      label={effective ? "Hide the combined configuration" : "Show the combined configuration"}
                      onClick={() => (effective ? setEffective(null) : showEffective())}
                    />
                    <ActionButton label="Delete instance" variant="danger" onClick={remove} />
                  </div>
                  {effective && (
                    <>
                      <h4 className="panel__subtitle">
                        What an order to this instance uses: the ERP type with this
                        instance&apos;s differences applied (as last saved)
                      </h4>
                      <Pre value={effective} />
                    </>
                  )}
                </div>
              ) : (
                <div className="callout callout--info">
                  New instance of <strong>{form.name}</strong>. Fill in the details below, then
                  click Create instance. It starts with no differences from the standard.
                </div>
              )}

              <ConnectionForm draft={draft} form={form} isNew={mode.kind === "new"} onChange={update} />

              <div className="panel">
                <h3 className="panel__title">Products</h3>
                <p className="muted">
                  Our orders use our own product codes; this ERP has its own. List each product
                  with both codes. An order with a product that is not listed is stopped, never
                  guessed.
                </p>
                <LookupEditor
                  value={draft.lookups ?? {}}
                  required={form.lookups}
                  onChange={(lookups) => update({ lookups })}
                />
              </div>

              <div className="panel">
                <h3 className="panel__title">Differences from the standard (optional, advanced)</h3>
                <p className="muted">
                  Most instances need none: leave <span className="mono">{"{}"}</span>. Use this
                  only when this one system needs something the ERP type does not do, for example
                  an extra field. You can add or remove fields that are sent, values that are read,
                  and extra status rules. Request paths, login and error rules cannot be changed
                  here.
                </p>
                <details className="examples">
                  <summary>Show examples</summary>
                  <p className="field__hint">Send one extra field:</p>
                  <Pre value={{ operations: { submit: { body: { YY1_EndCustomer_SDH: { from: "parties.end_customer_name" } } } } }} />
                  <p className="field__hint">Stop sending a field (null removes it):</p>
                  <Pre value={{ operations: { submit: { body: { shipAddress: null } } } }} />
                  <p className="field__hint">Add a status rule that is checked before the standard ones:</p>
                  <Pre value={{ status_rules_extra: [{ when: { delivery_block: ["01"] }, then: "NO_CHANGE" }] }} />
                </details>
                {mode.kind === "view" && <h4 className="panel__subtitle">What this instance changes now</h4>}
                {mode.kind === "view" &&
                  (differences.length === 0 ? (
                    <p>Nothing. This instance uses the ERP type as it is.</p>
                  ) : (
                    <ul className="mono">
                      {differences.map((d) => (
                        <li key={d}>{d}</li>
                      ))}
                    </ul>
                  ))}
                <JsonEditor
                  key={`override-${mode.kind}-${loadCount}`}
                  label="Differences (JSON)"
                  hint="Click Validate to check them, then Dry run to see the effect."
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
            </>
          )}
        </section>
      </div>
    </>
  );
}
