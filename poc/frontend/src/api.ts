export type Json = Record<string, unknown>;

export interface ProfileSummary {
  erp_type: string;
  name: string;
  api_style: string;
  allowed_login_methods: string[];
  operations: string[];
  instances: number;
}

export interface InstanceSummary {
  instance_id: string;
  label: string;
  erp_type: string;
  auth_method: string;
  differences: number;
}

export interface Instance {
  instance_id: string;
  label: string;
  erp_type: string;
  base_url: string;
  auth_method: string;
  settings?: Record<string, string | number>;
  lookups?: Record<string, Record<string, string>>;
  override?: Json;
}

export interface MappingRow {
  target: string;
  source: string;
  how: string[];
  values: unknown[];
  origin: "Standard" | "Overridden" | "Removed";
}

export interface DryRunResult {
  ok: boolean;
  error?: string;
  differences: string[];
  rows: MappingRow[];
  request?: {
    method: string;
    url: string;
    headers: Record<string, string>;
    body: unknown;
    steps_before: string[];
    erp_order_id_from: unknown;
  };
}

export interface StatusRule {
  when: Record<string, string[]>;
  then: string;
  origin: "standard" | "instance";
}

export interface StatusResult {
  inputs: string[];
  result: { status: string; rule_number: number | null; origin: string | null };
  rules: StatusRule[];
}

/** Thrown when the backend refuses a configuration; `issues` are plain sentences. */
export class ConfigIssues extends Error {
  constructor(public issues: string[]) {
    super(issues.join("; "));
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = response.status === 204 ? {} : await response.json().catch(() => ({}));
  if (!response.ok) {
    const issues: unknown = (data as Json).issues ?? (data as Json).detail;
    if (Array.isArray(issues)) {
      throw new ConfigIssues(
        issues.map((i) => (typeof i === "string" ? i : JSON.stringify((i as Json).msg ?? i))),
      );
    }
    throw new ConfigIssues([String(issues ?? `The server answered ${response.status}`)]);
  }
  return data as T;
}

export interface InstanceForm {
  erp_type: string;
  name: string;
  allowed_methods: string[];
  default_method: string;
  login_settings: Record<string, Record<string, string>>;
  login_secret: Record<string, string | null>;
  settings: Record<string, { label: string; default?: string | number; required?: boolean; query_param?: string }>;
  lookups: string[];
}

export interface UrlPart {
  text: string;
  source: string;
  missing?: string;
}

export interface LivePreview {
  operation: string;
  available: boolean;
  method?: string;
  url?: string;
  url_parts?: UrlPart[];
  headers?: { name: string; value: string; source: string }[];
  body?: unknown;
  body_fields?: { target: string; source: string; lookup: string | null }[];
  reads?: Record<string, unknown>;
  steps_before?: string[];
  settings_usage?: Record<string, string[]>;
  issues: string[];
}

export const api = {
  previewInstance: (instance: Instance, operation: string, order?: unknown) =>
    call<LivePreview>("POST", "/api/preview/instance", { instance, operation, order }),
  previewProfile: (profile: unknown, operation: string) =>
    call<LivePreview>("POST", "/api/preview/profile", { profile, operation }),
  profiles: () => call<ProfileSummary[]>("GET", "/api/profiles"),
  profile: (code: string) => call<Json>("GET", `/api/profiles/${code}`),
  validateProfile: (profile: unknown) => call<Json>("POST", "/api/profiles/validate", profile),
  saveProfile: (code: string, profile: unknown) =>
    call<Json>("PUT", `/api/profiles/${code}`, profile),
  draftProfile: (erp_type: string, name: string, copy_from: string | null) =>
    call<Json>("POST", "/api/profiles/draft", { erp_type, name, copy_from }),
  createProfile: (profile: unknown) => call<Json>("POST", "/api/profiles", profile),
  deleteProfile: (code: string) => call<void>("DELETE", `/api/profiles/${code}`),
  instanceForm: (code: string) => call<InstanceForm>("GET", `/api/profiles/${code}/instance-form`),

  instances: () => call<InstanceSummary[]>("GET", "/api/instances"),
  instance: (id: string) =>
    call<{ instance: Instance; differences: string[] }>("GET", `/api/instances/${id}`),
  validateInstance: (instance: Instance) =>
    call<Json>("POST", "/api/instances/validate", instance),
  saveInstance: (instance: Instance) =>
    call<Instance>("PUT", `/api/instances/${instance.instance_id}`, instance),
  createInstance: (instance: Instance) => call<Instance>("POST", "/api/instances", instance),
  deleteInstance: (id: string) => call<void>("DELETE", `/api/instances/${id}`),
  effective: (id: string) => call<Json>("GET", `/api/instances/${id}/effective`),

  sampleOrder: () => call<Json>("GET", "/api/sample-order"),
  dryRun: (instance: Instance, order: unknown) =>
    call<DryRunResult>("POST", "/api/dry-run", { instance, order }),
  statusTest: (instance: Instance, fields: Record<string, string>) =>
    call<StatusResult>("POST", "/api/status-test", { instance, fields }),
};

export function describeError(error: unknown): string[] {
  if (error instanceof ConfigIssues) return error.issues;
  if (error instanceof TypeError) return ["The backend is not reachable. Start it on port 8077."];
  return [String(error)];
}
