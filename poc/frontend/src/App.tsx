import { useState } from "react";
import { DryRunPage } from "./DryRunPage";
import { InstancesPage } from "./InstancesPage";
import { ProfilesPage } from "./ProfilesPage";
import { StatusPage } from "./StatusPage";

type Tab = "profiles" | "instances" | "dry-run" | "status";

const TABS: { id: Tab; label: string; hint: string }[] = [
  { id: "profiles", label: "1. ERP types", hint: "Add or edit a kind of ERP" },
  { id: "instances", label: "2. ERP instances", hint: "Add or edit one real system" },
  { id: "dry-run", label: "3. Dry run", hint: "See the request an order produces" },
  { id: "status", label: "4. Status rules", hint: "See which status an ERP answer gives" },
];

export function App() {
  const [tab, setTab] = useState<Tab>("profiles");
  const [dryRunInstance, setDryRunInstance] = useState<string | null>(null);
  const [newInstanceFor, setNewInstanceFor] = useState<{ erpType: string; n: number } | null>(null);
  const [theme, setTheme] = useState<"light" | "dark">("light");

  return (
    <div className="app" data-theme={theme}>
      <header className="topbar">
        <div>
          <h1 className="topbar__title">ERP configuration</h1>
          <p className="topbar__sub">
            Proof of concept: connect ERPs by configuration, without adapter code. Nothing is sent to
            any ERP.
          </p>
        </div>
        <button className="btn" onClick={() => setTheme(theme === "light" ? "dark" : "light")}>
          {theme === "light" ? "Dark theme" : "Light theme"}
        </button>
      </header>
      <nav className="tabs" aria-label="Sections">
        {TABS.map((t) => (
          <button
            key={t.id}
            className={`tabs__tab ${tab === t.id ? "is-active" : ""}`}
            aria-current={tab === t.id ? "page" : undefined}
            title={t.hint}
            onClick={() => {
              setNewInstanceFor(null);
              setTab(t.id);
            }}
          >
            <span>{t.label}</span>
            <span className="tabs__hint">{t.hint}</span>
          </button>
        ))}
      </nav>
      <main className="main">
        {tab === "profiles" && (
          <ProfilesPage
            onAddInstance={(erpType) => {
              setNewInstanceFor((prev) => ({ erpType, n: (prev?.n ?? 0) + 1 }));
              setTab("instances");
            }}
          />
        )}
        {tab === "instances" && (
          <InstancesPage
            key={newInstanceFor ? `new-${newInstanceFor.n}` : "list"}
            startNewFor={newInstanceFor?.erpType ?? null}
            onGoToTypes={() => setTab("profiles")}
            onDryRun={(id) => {
              setDryRunInstance(id);
              setTab("dry-run");
            }}
          />
        )}
        {tab === "dry-run" && (
          <DryRunPage
            key={dryRunInstance ?? "none"}
            initialInstance={dryRunInstance}
            onGoToInstances={() => setTab("instances")}
          />
        )}
        {tab === "status" && <StatusPage onGoToInstances={() => setTab("instances")} />}
      </main>
    </div>
  );
}
