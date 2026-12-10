import { useCallback, useEffect, useState } from "react";
import { api, describeError, type Json, type ProfileSummary } from "./api";
import { ActionButton, Hint, Issues, JsonEditor, Notice, PageHeader } from "./components";
import { ProfileForm } from "./ProfileForm";
import { useLivePreview } from "./RequestPreview";

/** "Acme ERP 2" -> "ACME_ERP_2". Codes must start with a letter. */
const toCode = (text: string) => {
  const code = text
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 40);
  return /^[0-9]/.test(code) ? `ERP_${code}` : code;
};

type Mode = { kind: "none" } | { kind: "view"; code: string } | { kind: "new" };

export function ProfilesPage({ onAddInstance }: { onAddInstance: (erpType: string) => void }) {
  const [list, setList] = useState<ProfileSummary[]>([]);
  const [mode, setMode] = useState<Mode>({ kind: "none" });
  const [saved, setSaved] = useState<Json | null>(null);
  const [draft, setDraft] = useState<unknown>(null);
  const [loadCount, setLoadCount] = useState(0);
  const [issues, setIssues] = useState<string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [view, setView] = useState<"form" | "json">("form");
  const [jsonKey, setJsonKey] = useState(0);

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

  const load = (profile: Json) => {
    setSaved(profile);
    setDraft(profile);
    setView("form");
    setLoadCount((n) => n + 1);
  };

  const open = (code: string, message: string | null = null) => {
    reset();
    api
      .profile(code)
      .then((profile) => {
        setMode({ kind: "view", code });
        load(profile);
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
        load(profile);
        setDraftReady(true);
      })
      .catch((e) => setIssues(describeError(e)));
  };

  const validate = () => {
    reset();
    api
      .validateProfile(draft)
      .then(() => setNotice("Validation passed."))
      .catch((e) => setIssues(describeError(e)));
  };

  const create = () => {
    reset();
    api
      .createProfile(draft)
      .then((profile) => {
        refresh();
        open(String(profile.erp_type), "ERP type created. Add an instance to connect a system.");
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
        setNotice("Changes saved. All instances of this type remain valid.");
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

  const shown = (draft && typeof draft === "object" && !Array.isArray(draft) ? draft : saved) as Json | null;
  const current = mode.kind === "view" ? list.find((p) => p.erp_type === mode.code) : undefined;
  const editing = shown && (mode.kind === "view" || draftReady) ? shown : null;
  const submitPreview = useLivePreview(editing ? () => api.previewProfile(editing, "submit") : null, editing);
  const statusPreview = useLivePreview(editing ? () => api.previewProfile(editing, "fetch_status") : null, editing);
  const duplicatePreview = useLivePreview(editing ? () => api.previewProfile(editing, "find_existing") : null, editing);

  return (
    <>
      <PageHeader
        title="ERP types"
        description="An ERP type defines how the portal integrates with one ERP product, such as SAP S/4HANA: API type, authentication, operations, status mapping and error handling. Instances of the type inherit this definition."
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
              <p className="muted">Select an ERP type to view or edit it.</p>
            </>
          )}

          {mode.kind === "new" && !draftReady && (
            <div className="panel">
              <h3 className="panel__title">Add ERP type</h3>
              <p className="muted">
                Choose a starting point and a name, then select Continue to review the full
                definition. Nothing is saved until you select Create ERP type.
              </p>
              <label className={`choice ${start === "blank" ? "is-active" : ""}`}>
                <input type="radio" checked={start === "blank"} onChange={() => setStart("blank")} />
                <span>
                  <strong>Start from a template</strong>
                  <span className="field__hint">
                    A minimal REST definition with sample values for every section. Replace them
                    with the details of your ERP.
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
                  <span className="field__hint">
                    {list.length === 0
                      ? "No ERP types are available to copy."
                      : "Starts with the full definition of the selected type. Suited to variants, such as another edition of the same ERP."}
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
                  <Hint>Display name. Can be changed later.</Hint>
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
                  <span className="field__label">Code</span>
                  <Hint>
                    Permanent identifier, generated from the name. Cannot be changed after creation.
                    Uppercase letters, digits and underscores.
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
              <Issues issues={issues} />
              <div className="actions">
                <ActionButton
                  label="Continue"
                  variant="primary"
                  onClick={prepareDraft}
                  disabledReason={!newName.trim() ? "Enter a name." : !newCode ? "Enter a code." : null}
                />
                <ActionButton label="Cancel" onClick={() => setMode({ kind: "none" })} />
              </div>
            </div>
          )}

          {shown && (mode.kind === "view" || draftReady) && (
            <>
              {mode.kind === "view" && (
                <div className="panel">
                  <h3 className="panel__title">Actions</h3>
                  <Notice text={notice} />
                  <div className="actions">
                    <ActionButton
                      label="Add instance"
                      variant="primary"
                      onClick={() => onAddInstance(mode.code)}
                    />
                    <ActionButton label="Duplicate" onClick={() => startNew(mode.code)} />
                    <ActionButton
                      label="Delete ERP type"
                      variant="danger"
                      onClick={remove}
                      disabledReason={
                        current && current.instances > 0
                          ? `In use by ${current.instances} instance${current.instances === 1 ? "" : "s"}. Delete ${current.instances === 1 ? "it" : "them"} first.`
                          : null
                      }
                    />
                  </div>
                </div>
              )}
              {mode.kind === "new" && (
                <div className="callout callout--info">
                  Draft: <strong>{newName}</strong> (<span className="mono">{newCode}</span>).{" "}
                  {start === "copy"
                    ? "Values are copied from the selected ERP type."
                    : "Values are template samples and can all be changed."}{" "}
                  Not saved until you select Create ERP type.
                </div>
              )}

              <div className="view-switch" role="group" aria-label="How to edit">
                <button
                  className={`btn ${view === "form" ? "is-active" : ""}`}
                  aria-pressed={view === "form"}
                  onClick={() => setView("form")}
                >
                  Form
                </button>
                <button
                  className={`btn ${view === "json" ? "is-active" : ""}`}
                  aria-pressed={view === "json"}
                  onClick={() => {
                    setJsonKey((n) => n + 1);
                    setView("json");
                  }}
                >
                  JSON (advanced)
                </button>
                <Hint>Both views edit the same definition. Use JSON for rules not shown in the form.</Hint>
              </div>

              {view === "form" ? (
                <ProfileForm
                  profile={shown}
                  onChange={setDraft}
                  revision={loadCount * 1000 + jsonKey}
                  previews={{
                    submit: submitPreview.preview,
                    fetch_status: statusPreview.preview,
                    find_existing: duplicatePreview.preview,
                  }}
                />
              ) : (
                <div className="panel">
                  <JsonEditor
                    key={`json-${loadCount}-${jsonKey}`}
                    label="Definition (JSON)"
                    hint={
                      <>
                        Do not change <span className="mono">erp_type</span>; it is the permanent code.
                      </>
                    }
                    initial={shown}
                    onChange={setDraft}
                    rows={30}
                  />
                </div>
              )}

              <div className="panel">
                <Issues issues={issues} />
                {mode.kind === "new" && <Notice text={notice} />}
                <p className="muted">
                  {mode.kind === "view"
                    ? "Changes that would invalidate an existing instance are rejected on save."
                    : "Validate checks the definition without saving it."}
                </p>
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
