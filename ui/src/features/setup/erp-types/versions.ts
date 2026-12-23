import type { ErpTypeDetail, ErpTypeVersion } from "@/data/types";

export function liveVersion(t: ErpTypeDetail): ErpTypeVersion | undefined {
  return t.versions.find((v) => v.state === "live");
}

/** The open draft (being written or waiting for approval), if any. */
export function openDraft(t: ErpTypeDetail): ErpTypeVersion | undefined {
  return t.versions.find((v) => v.state === "draft" || v.state === "in_review");
}

/** Which version the screen edits: the requested one if it exists, else the draft, else live. */
export function editedVersion(t: ErpTypeDetail, requested?: number): ErpTypeVersion | undefined {
  return t.versions.find((v) => v.version === requested) ?? openDraft(t) ?? liveVersion(t);
}

export function isReadOnly(v: ErpTypeVersion): boolean {
  return v.state === "live" || v.state === "retired";
}
