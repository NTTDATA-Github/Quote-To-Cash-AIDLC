import { useState } from "react";
import { DryRunPage } from "./DryRunPage";
import { InstancesPage } from "./InstancesPage";
import { ProfilesPage } from "./ProfilesPage";
import { StatusPage } from "./StatusPage";

type Tab = "profiles" | "instances" | "dry-run" | "status";

const TABS: { id: Tab; label: string }[] = [
  { id: "profiles", label: "ERP types" },
  { id: "instances", label: "ERP instances" },
  { id: "dry-run", label: "Dry run" },
  { id: "status", label: "Status rules" },
];

export function App() {
  const [tab, setTab] = useState<Tab>("profiles");
  const [dryRunInstance, setDryRunInstance] = useState<string | null>(null);
  const [theme, setTheme] = useState<"light" | "dark">("light");

  return (
    <div className="app" data-theme={theme}>
      <header className="topbar">
        <div>
          <h1 className="topbar__title">ERP configuration</h1>
          <p className="topbar__sub">Proof of concept: configure ERPs without adapter code. Nothing is sent to any ERP.</p>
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
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </nav>
      <main className="main">
        {tab === "profiles" && <ProfilesPage />}
        {tab === "instances" && (
          <InstancesPage
            onDryRun={(id) => {
              setDryRunInstance(id);
              setTab("dry-run");
            }}
          />
        )}
        {tab === "dry-run" && <DryRunPage key={dryRunInstance ?? "none"} initialInstance={dryRunInstance} />}
        {tab === "status" && <StatusPage />}
      </main>
    </div>
  );
}
