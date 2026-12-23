import { useSuspenseQuery } from "@tanstack/react-query";
import { getRouteApi } from "@tanstack/react-router";
import { queries } from "@/data/queries";
import type { ErpTypeDetail, ErpTypeVersion } from "@/data/types";

const route = getRouteApi("/setup/erp-types/$typeId");

export function liveVersion(t: ErpTypeDetail): ErpTypeVersion | undefined {
  return t.versions.find((v) => v.state === "live");
}

/** The open draft (being written or waiting for approval), if any. */
export function openDraft(t: ErpTypeDetail): ErpTypeVersion | undefined {
  return t.versions.find((v) => v.state === "draft" || v.state === "in_review");
}

/** The requested version if it exists, else the open draft, else the live one. */
export function pickVersion(t: ErpTypeDetail, requested?: number): ErpTypeVersion {
  const picked =
    t.versions.find((v) => v.version === requested) ?? openDraft(t) ?? liveVersion(t) ?? t.versions[0];
  if (!picked) throw new Error(`${t.name} has no versions.`);
  return picked;
}

export function isReadOnly(v: ErpTypeVersion): boolean {
  return v.state === "live" || v.state === "retired";
}

/**
 * The ERP type of the current route and the version being viewed. The route loader has
 * already fetched the type, so this never suspends in practice.
 */
export function useErpType() {
  const { typeId } = route.useParams();
  const { version } = route.useSearch();
  const { data: type } = useSuspenseQuery(queries.erpType(typeId));
  const edited = pickVersion(type, version);
  return { type, edited, readOnly: isReadOnly(edited) };
}
