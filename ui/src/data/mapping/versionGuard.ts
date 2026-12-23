/*
 * Fixture-side version checks shared by the mapping and type document modules, mirroring
 * what the API enforces: only an open draft can be changed.
 */
import { NotFoundError, RejectedError } from "../client";
import { erpTypeDetails } from "../fixtures/erpTypes";
import type { ErpTypeDetail, ErpTypeVersion, Id } from "../types";

export interface VersionRef {
  typeId: Id;
  version: number;
}

export function typeDetail(typeId: Id): ErpTypeDetail {
  const found = erpTypeDetails[typeId];
  if (!found) throw new NotFoundError("ERP type");
  return found;
}

export function findVersion({ typeId, version }: VersionRef): ErpTypeVersion {
  const v = typeDetail(typeId).versions.find((x) => x.version === version);
  if (!v) throw new NotFoundError(`Version ${version}`);
  return v;
}

export function assertEditable(ref: VersionRef): void {
  const v = findVersion(ref);
  if (v.state === "live" || v.state === "retired") {
    throw new RejectedError(`v${ref.version} is ${v.state} and can't be changed. Edit the draft instead.`);
  }
}
