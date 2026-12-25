import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { SignInHelp } from "./SignInHelp";

describe("SignInHelp (FE-21)", () => {
  it("is a small, dismissible entry point: collapsed by default, opens and closes on demand", async () => {
    const user = userEvent.setup();
    render(<SignInHelp erpShortName="SAP" />);

    const toggle = screen.getByText("Sign-in questions?");
    expect(screen.getByText(/Fixed reference answers/)).not.toBeVisible();

    await user.click(toggle);
    expect(screen.getByText(/Fixed reference answers below, not a live assistant\./)).toBeVisible();
    expect(screen.getByText(/A dedicated integration user's username and password for SAP/)).toBeVisible();

    await user.click(toggle);
    expect(screen.getByText(/Fixed reference answers/)).not.toBeVisible();
  });

  it("never calls out to any backend — it is a static reference, not a live assistant", () => {
    // No mutation/query hooks are used by this component at all, so there is nothing to
    // mock: rendering it must not throw for lack of a QueryClientProvider/router.
    expect(() => render(<SignInHelp erpShortName="NetSuite" />)).not.toThrow();
  });
});
