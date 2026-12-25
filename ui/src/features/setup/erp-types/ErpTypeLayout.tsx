import { Link, Outlet, useNavigate, useRouterState } from "@tanstack/react-router";
import { Badge, Cluster, Field, Page, Select, Stack, TabLink, TabNav } from "@/components";
import styles from "./ErpTypeLayout.module.css";
import { liveVersion, openDraft, useErpType } from "./useErpType";

const TABS = [
  { to: "/setup/erp-types/$typeId", label: "Overview", exact: true },
  { to: "/setup/erp-types/$typeId/mapping", label: "Field mapping", exact: false },
  { to: "/setup/erp-types/$typeId/status", label: "Status rules", exact: false },
  { to: "/setup/erp-types/$typeId/errors", label: "Errors and retries", exact: false },
  { to: "/setup/erp-types/$typeId/tester", label: "Request tester", exact: false },
  { to: "/setup/erp-types/$typeId/json", label: "JSON (advanced)", exact: false },
] as const;

/** Header, version picker and section tabs shared by every ERP type screen. */
export function ErpTypeLayout() {
  const { type, edited } = useErpType();
  const navigate = useNavigate({ from: "/setup/erp-types/$typeId" });
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const live = liveVersion(type);
  const draft = openDraft(type);

  return (
    <Page>
      <Stack gap="sm">
        <Link to="/setup/erp-types" className={styles.back}>
          ← All ERP types
        </Link>
        <Cluster justify="between" gap="md">
          <Cluster gap="sm">
            <h1>{type.name}</h1>
            {live && <Badge tone="success">v{live.version} live</Badge>}
            {draft && (
              <Badge tone="progress">
                Draft v{draft.version}
                {draft.state === "in_review" && " waiting for approval"}
              </Badge>
            )}
          </Cluster>
          {type.versions.length > 1 && (
            <Field label="You're editing" inline>
              <Select
                aria-label="Version"
                value={edited.version}
                onChange={(e) => {
                  void navigate({ search: { version: Number(e.target.value) } });
                }}
              >
                {type.versions.map((v) => (
                  <option key={v.version} value={v.version}>
                    {v.state === "live" ? `v${v.version} (live, read-only)` : `Draft v${v.version}`}
                  </option>
                ))}
              </Select>
            </Field>
          )}
        </Cluster>
        <TabNav label={`${type.name} sections`}>
          {TABS.map((tab) => (
            <TabLink
              key={tab.to}
              to={tab.to}
              params={{ typeId: type.id }}
              search={(prev) => prev}
              activeOptions={{ exact: tab.exact, includeSearch: false }}
            >
              {tab.label}
            </TabLink>
          ))}
        </TabNav>
      </Stack>
      {/* Keyed on the route so a tab switch replays the panel's enter transition (PL-02). */}
      <div key={pathname} className={styles.panel}>
        <Outlet />
      </div>
    </Page>
  );
}
