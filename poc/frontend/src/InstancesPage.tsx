import { useCallback, useEffect, useState } from "react";
import { api, describeError, type Instance, type InstanceSummary, type Json } from "./api";
import { Issues, JsonEditor, Notice, Pre } from "./components";

interface ProfileView {
  auth: { allowed_methods: string[] };
  instance_settings?: Record<string, { label: string; default?: string | number; required?: boolean }>;
}

const LOGIN_WORDS: Record<string, string> = {
  NONE: "None",
  BASIC: "User name and password",
  BEARER_TOKEN: "Bearer token",
  OAUTH2_CLIENT_CREDENTIALS: "OAuth 2 client credentials",
  OAUTH1_HMAC_SHA256: "Request signing (OAuth 1.0a)",
};

const LOGIN_SETTINGS: Record<string, string[]> = {
  BASIC: ["username"],
  OAUTH2_CLIENT_CREDENTIALS: ["token_url", "client_id"],
  OAUTH1_HMAC_SHA256: ["account_id", "consumer_key", "token_id"],
};

export function InstancesPage({ onDryRun }: { onDryRun: (id: string) => void }) {
  const [list, setList] = useState<InstanceSummary[]>([]);
  const [draft, setDraft] = useState<Instance | null>(null);
  const [profile, setProfile] = useState<ProfileView | null>(null);
  const [differences, setDifferences] = useState<string[]>([]);
  const [effective, setEffective] = useState<Json | null>(null);
  const [loadCount, setLoadCount] = useState(0);
  const [issues, setIssues] = useState<string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(() => {
    api.instances().then(setList).catch((e) => setIssues(describeError(e)));
  }, []);
  useEffect(refresh, [refresh]);

  const open = async (id: string) => {
    setIssues([]);
    setNotice(null);
    setEffective(null);
    try {
      const { instance, differences: diff } = await api.instance(id);
      setProfile((await api.profile(instance.erp_type)) as unknown as ProfileView);
      setDraft(instance);
      setDifferences(diff);
      setLoadCount((n) => n + 1);
    } catch (e) {
      setIssues(describeError(e));
    }
  };

  const update = (change: Partial<Instance>) => draft && setDraft({ ...draft, ...change });
  const setSetting = (key: string, value: string) => {
    if (!draft) return;
    const settings = { ...(draft.settings ?? {}) };
    if (value === "") delete settings[key];
    else settings[key] = value;
    update({ settings });
  };

  const validate = () => {
    if (!draft) return;
    setNotice(null);
    api
      .validateInstance(draft)
      .then(() => {
        setIssues([]);
        setNotice("The instance is valid against its ERP profile.");
      })
      .catch((e) => setIssues(describeError(e)));
  };

  const save = async () => {
    if (!draft) return;
    setNotice(null);
    try {
      await api.saveInstance(draft);
      const { differences: diff } = await api.instance(draft.instance_id);
      setDifferences(diff);
      setIssues([]);
      setNotice("Saved.");
      refresh();
    } catch (e) {
      setIssues(describeError(e));
    }
  };

  const showEffective = () => {
    if (!draft) return;
    api
      .effective(draft.instance_id)
      .then(setEffective)
      .catch((e) => setIssues(describeError(e)));
  };

  const declared = profile?.instance_settings ?? {};
  const loginKeys = draft ? (LOGIN_SETTINGS[draft.auth_method] ?? []) : [];
  const settingKeys = Array.from(
    new Set([...loginKeys, ...Object.keys(declared), ...Object.keys(draft?.settings ?? {})]),
  );

  return (
    <div className="split">
      <aside className="panel list">
        <h2 className="panel__title">ERP instances</h2>
        {list.map((i) => (
          <button
            key={i.instance_id}
            className={`list__item ${i.instance_id === draft?.instance_id ? "is-active" : ""}`}
            onClick={() => open(i.instance_id)}
          >
            <span className="list__name">{i.label}</span>
            <span className="mono muted">
              {i.erp_type} · {i.differences} difference{i.differences === 1 ? "" : "s"}
            </span>
          </button>
        ))}
      </aside>

      <section className="stack">
        {!draft && <p className="muted">Choose an instance to see and edit it.</p>}
        {!draft && <Issues issues={issues} title="Something went wrong" />}
        {draft && profile && (
          <>
            <div className="panel">
              <h2 className="panel__title">Connection details</h2>
              <p className="muted">
                Tier 1: set by an operator. The password or token is kept in the secret store and
                is not part of this form.
              </p>
              <div className="grid">
                <label className="field">
                  <span className="field__label">Name</span>
                  <input value={draft.label} onChange={(e) => update({ label: e.target.value })} />
                </label>
                <label className="field">
                  <span className="field__label">ERP type</span>
                  <input className="mono" value={draft.erp_type} readOnly />
                </label>
                <label className="field field--wide">
                  <span className="field__label">Web address</span>
                  <input
                    className="mono"
                    value={draft.base_url}
                    onChange={(e) => update({ base_url: e.target.value })}
                  />
                </label>
                <label className="field">
                  <span className="field__label">Login method</span>
                  <select
                    value={draft.auth_method}
                    onChange={(e) => update({ auth_method: e.target.value })}
                  >
                    {profile.auth.allowed_methods.map((m) => (
                      <option key={m} value={m}>
                        {LOGIN_WORDS[m] ?? m}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <h3 className="panel__subtitle">Settings</h3>
              <table className="table">
                <thead>
                  <tr>
                    <th>Setting</th>
                    <th>Value for this instance</th>
                    <th>Default from the profile</th>
                  </tr>
                </thead>
                <tbody>
                  {settingKeys.map((key) => {
                    const spec = declared[key];
                    return (
                      <tr key={key}>
                        <td>
                          {spec?.label ?? key}
                          {loginKeys.includes(key) && <span className="muted"> (login)</span>}
                          {spec?.required && <span className="muted"> (required)</span>}
                          <div className="mono muted">{key}</div>
                        </td>
                        <td>
                          <input
                            className="mono"
                            aria-label={spec?.label ?? key}
                            value={String(draft.settings?.[key] ?? "")}
                            placeholder={spec?.default !== undefined ? String(spec.default) : ""}
                            onChange={(e) => setSetting(key, e.target.value)}
                          />
                        </td>
                        <td className="mono">{spec?.default ?? "—"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="panel">
              <h2 className="panel__title">Lookup lists</h2>
              <p className="muted">
                Our product code to this ERP&apos;s code. A product that is not listed stops the
                order instead of being guessed.
              </p>
              <JsonEditor
                key={`lookups-${draft.instance_id}-${loadCount}`}
                label="Lookups JSON"
                initial={draft.lookups ?? {}}
                onChange={(lookups) => update({ lookups: lookups as Instance["lookups"] })}
                rows={8}
              />
            </div>

            <div className="panel">
              <h2 className="panel__title">Differences from the standard profile</h2>
              <p className="muted">
                Tier 2: only request bodies, query parameters, extracted values and extra status
                rules. Use <span className="mono">null</span> to stop sending a field.
              </p>
              {differences.length === 0 ? (
                <p>No differences. This instance uses the standard profile.</p>
              ) : (
                <ul className="mono">
                  {differences.map((d) => (
                    <li key={d}>{d}</li>
                  ))}
                </ul>
              )}
              <JsonEditor
                key={`override-${draft.instance_id}-${loadCount}`}
                label="Override JSON"
                initial={draft.override ?? {}}
                onChange={(override) => update({ override: override as Json })}
                rows={14}
              />
            </div>

            <div className="panel">
              <Issues issues={issues} />
              <Notice text={notice} />
              <div className="actions">
                <button className="btn" onClick={validate}>
                  Validate
                </button>
                <button className="btn btn--primary" onClick={save}>
                  Save instance
                </button>
                <button className="btn" onClick={showEffective}>
                  Show what an order uses
                </button>
                <button className="btn" onClick={() => onDryRun(draft.instance_id)}>
                  Dry run an order
                </button>
              </div>
              {effective && (
                <>
                  <h3 className="panel__subtitle">Effective profile (saved version)</h3>
                  <Pre value={effective} />
                </>
              )}
            </div>
          </>
        )}
      </section>
    </div>
  );
}
