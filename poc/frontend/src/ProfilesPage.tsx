import { useCallback, useEffect, useState } from "react";
import { api, describeError, type Json, type ProfileSummary } from "./api";
import { ActionButton, Hint, Issues, JsonEditor, Notice, PageHeader } from "./components";
import { ProfileForm } from "./ProfileForm";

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
      .then(() => setNotice("Everything is filled in correctly."))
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
        setNotice("Saved. Every instance of this ERP type still works with it.");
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

  return (
    <>
      <PageHeader
        title="ERP types"
        description="Set up once per kind of ERP, for example SAP S/4HANA. It says how the ERP talks, how to log in, what to send and read, how its statuses map to ours, and what each instance must fill in."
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

          {mode.kind === "new" && !draftReady && (
            <div className="panel">
              <h3 className="panel__title">Add ERP type</h3>
              <ol className="steps">
                <li>Choose where to start, and give it a name.</li>
                <li>Click Prepare. A form appears with starting values: change anything in it.</li>
                <li>Click Create ERP type. Nothing is saved before that.</li>
              </ol>
              <label className={`choice ${start === "blank" ? "is-active" : ""}`}>
                <input type="radio" checked={start === "blank"} onChange={() => setStart("blank")} />
                <span>
                  <strong>Start from scratch</strong>
                  <br />
                  <span className="muted">
                    The form is pre-filled with simple example values (a REST API, a bearer token, an
                    example create and status request) so you can see how each part works. Replace
                    them with what your ERP needs.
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
                      : "The form is pre-filled with everything from the ERP type you pick. Good for a variant, e.g. another SAP edition."}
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
              <Issues issues={issues} />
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
                  New ERP type <strong>{newName}</strong> (<span className="mono">{newCode}</span>), not
                  saved yet.{" "}
                  {start === "copy"
                    ? "Everything below is copied from the ERP type you chose."
                    : "Everything below is an example starting point, not a fixed choice."}{" "}
                  Change what you need, then click Create ERP type at the bottom.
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
                <Hint>Both edit the same ERP type. Use JSON only for rules the form does not show.</Hint>
              </div>

              {view === "form" ? (
                <ProfileForm profile={shown} onChange={setDraft} revision={loadCount * 1000 + jsonKey} />
              ) : (
                <div className="panel">
                  <JsonEditor
                    key={`json-${loadCount}-${jsonKey}`}
                    label="The whole ERP type as JSON"
                    hint={
                      <>
                        Keep <span className="mono">erp_type</span> as it is: it is the permanent ID.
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
                    ? "Click Validate to check your changes, then Save changes. Saving is refused if a change would break an existing instance of this ERP type."
                    : "Click Validate to check it, then Create ERP type. Nothing is saved before that."}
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
