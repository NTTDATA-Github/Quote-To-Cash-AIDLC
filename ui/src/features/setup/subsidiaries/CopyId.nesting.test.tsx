import { screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { renderApp } from "@/test/renderApp";

/** FE-22: `CopyId` renders a `<details>/<summary>` disclosure, which is invalid inside a
 * `<p>` (React's own `validateDOMNesting` warns on it, and browsers auto-close the `<p>`
 * at that point per the HTML parsing spec). Every page that renders `CopyId` is asserted
 * here against a real `console.error` spy, not just a snapshot, so a future regression
 * back to a `<p>` wrapper fails this test the same way it failed live. */

function expectNoDomNestingWarning(spy: ReturnType<typeof vi.spyOn>) {
  const nestingWarnings = spy.mock.calls.filter((args) =>
    String(args[0]).includes("validateDOMNesting"),
  );
  expect(nestingWarnings).toEqual([]);
}

describe("CopyId's wrapping element is never a <p> (FE-22)", () => {
  let errorSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    errorSpy = vi.spyOn(console, "error").mockImplementation(() => undefined);
  });

  afterEach(() => {
    errorSpy.mockRestore();
  });

  it("subsidiary detail page", async () => {
    renderApp("/setup/subsidiaries/sub-netsuite-distribution", ["INTEGRATION"]);
    await screen.findByText(/Subsidiary ID/);
    expectNoDomNestingWarning(errorSpy);
  });

  it("reseller detail page", async () => {
    renderApp("/setup/resellers/tnt_demo", ["INTEGRATION"]);
    await screen.findByText(/Reseller ID/);
    expectNoDomNestingWarning(errorSpy);
  });

  it("order detail page", async () => {
    renderApp("/orders/ord_b6cea829ac44", ["ORDER_OPS"]);
    await screen.findByText(/Our order ID/);
    expectNoDomNestingWarning(errorSpy);
  });
});
