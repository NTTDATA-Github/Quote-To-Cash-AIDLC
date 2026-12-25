import { describe, expect, it } from "vitest";
import { erpTypes } from "@/data/fixtures/erpTypes";
import { wizardErpTypeFixtures } from "./fixtures";

describe("the wizard's ERP type picker (FE-04)", () => {
  it("offers every live ERP type Setup → ERP types has, Odoo included", () => {
    const liveIds = erpTypes.filter((t) => t.live !== null).map((t) => t.id);
    expect(liveIds).toContain("odoo");
    expect(wizardErpTypeFixtures.map((t) => t.id).sort()).toEqual(liveIds.sort());
  });

  it("never offers a type that isn't live yet", () => {
    expect(wizardErpTypeFixtures.find((t) => t.id === "dynamics-365")).toBeUndefined();
  });

  it("gives Odoo real field-mapping extras, not a blank placeholder", () => {
    const odoo = wizardErpTypeFixtures.find((t) => t.id === "odoo");
    expect(odoo?.standardFieldCount).toBeGreaterThan(0);
    expect(odoo?.mappingPreview.length).toBeGreaterThan(0);
  });
});
