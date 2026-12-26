import { describe, expect, it } from "vitest";
import { emptySubsidiaryRow, toSubsidiariesPatch } from "./schemas";

describe("toSubsidiariesPatch", () => {
  it("derives erpCompany.kind from the ERP actually being connected (BE-34)", () => {
    const row = { ...emptySubsidiaryRow(), subsidiaryId: "99999" };

    expect(toSubsidiariesPatch({ rows: [row] }, "odoo").subsidiaries?.[0]?.erpCompany).toEqual({
      kind: "odoo_company",
      companyId: "99999",
    });
    expect(toSubsidiariesPatch({ rows: [row] }, "netsuite").subsidiaries?.[0]?.erpCompany).toEqual({
      kind: "netsuite_subsidiary",
      subsidiaryId: "99999",
    });
  });

  it("still sends sap_sales_area for an SAP S/4 connection, unchanged", () => {
    const row = { ...emptySubsidiaryRow(), salesOrg: "1010", channel: "20", division: "00" };

    expect(toSubsidiariesPatch({ rows: [row] }, "sap-s4").subsidiaries?.[0]?.erpCompany).toEqual({
      kind: "sap_sales_area",
      salesOrg: "1010",
      channel: "20",
      division: "00",
    });
  });
});
