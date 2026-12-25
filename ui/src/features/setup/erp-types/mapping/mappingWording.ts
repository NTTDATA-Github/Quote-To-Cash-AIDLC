import type {
  FieldMapping,
  MappingDirection,
  MissingChoice,
  SourceField,
  Transform,
} from "@/data/mapping/types";

export const TRANSFORM_LABEL: Record<Transform, string> = {
  copy: "Copy",
  lookup: "Look up",
  translate: "Translate",
  calculate: "Calculate",
  condition: "By condition",
  fixed: "Fixed value",
  rules: "Rules",
  format: "Format",
  unset: "Not filled yet",
};

/** The recipes an operator can pick under "How", in design order. */
export const CHOOSABLE_TRANSFORMS = [
  "copy",
  "lookup",
  "translate",
  "calculate",
  "condition",
  "fixed",
  "rules",
] as const satisfies readonly Transform[];

/** Recipes that map straight from one ERP field, so a source picker applies (FE-01). The
 * others (calculate, condition, fixed, rules, format) take their inputs some other way. */
export const SOURCE_TRANSFORMS: readonly Transform[] = ["copy", "lookup", "translate"];

/** Every distinct ERP field used as a source anywhere in this direction's mapping — the
 * pool a source picker offers (FE-01). Target fields often share a source field, so this
 * keeps the first sample seen for each name. */
export function availableSources(fields: FieldMapping[], direction: MappingDirection): SourceField[] {
  const byName = new Map<string, SourceField>();
  for (const f of fields) {
    if (f.direction !== direction) continue;
    for (const s of f.sources) {
      if (!byName.has(s.name)) byName.set(s.name, s);
    }
  }
  return [...byName.values()];
}

/** Recipes shown with the brand tag in the list; "unset" gets the warning tag. */
export function transformTone(t: Transform): "brand" | "warning" | "neutral" {
  if (t === "unset") return "warning";
  return t === "calculate" || t === "rules" || t === "condition" ? "brand" : "neutral";
}

export function missingLabel(choice: MissingChoice, direction: MappingDirection): string {
  switch (choice) {
    case "leave_empty":
      return "Leave it empty";
    case "hold":
      return direction === "send" ? "Hold the order and tell me" : "Hold the update and tell me";
    case "use_connection_setting":
      return "Use the connection setting";
  }
}

export const FILTERS = ["all", "calculated", "connection", "unset"] as const;
export type MappingFilter = (typeof FILTERS)[number];

export function matchesFilter(field: FieldMapping, filter: MappingFilter): boolean {
  switch (filter) {
    case "all":
      return true;
    case "calculated":
      return field.transform === "calculate";
    case "connection":
      return field.connectionId !== null;
    case "unset":
      return field.transform === "unset";
  }
}

/** Case-insensitive match on the field, its technical name and its sources. */
export function matchesSearch(field: FieldMapping, search: string): boolean {
  const needle = search.trim().toLowerCase();
  if (!needle) return true;
  return [field.target, field.technicalName, ...field.from, ...field.sources.map((s) => s.name)].some(
    (text) => text.toLowerCase().includes(needle),
  );
}

export function visibleFields(
  fields: FieldMapping[],
  direction: MappingDirection,
  filter: MappingFilter,
  search: string,
): FieldMapping[] {
  return fields.filter(
    (f) => f.direction === direction && matchesFilter(f, filter) && matchesSearch(f, search),
  );
}

/** The field to select first: the first one with a live test, else the first one. */
export function defaultSelection(
  fields: FieldMapping[],
  direction: MappingDirection,
): FieldMapping | undefined {
  const inDirection = fields.filter((f) => f.direction === direction);
  return inDirection.find((f) => f.test !== null) ?? inDirection[0];
}
